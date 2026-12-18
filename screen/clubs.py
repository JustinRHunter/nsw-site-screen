"""Golf and bowling clubs in the priority councils.

A club brings land and ready-made facilities, and state policy has a route
for seniors housing on registered club land. This finds every named golf or
bowling club in the state's features-of-interest data, takes the property it
sits on, and records its size, zoning, what adjoins it and mapped hazards.

Writes data/clubs.json and data/clubs.csv.

It cannot tell how much of a club's land is spare, whether the club is a
registered club, or whether it wants a partner.
"""
from __future__ import annotations

import csv
import datetime
import json
import pathlib
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from shapely.ops import unary_union
from shapely.strtree import STRtree

from screen import aerials, arcgis, lot_screen, rules

ROOT = pathlib.Path(__file__).resolve().parent.parent
FEATURES = aerials.FEATURES
PROPERTIES = aerials.PROPERTIES
WORDS = ["GOLF", "BOWLING", "BOWLS", "COUNTRY CLUB"]
SKIP_WORDS = ["MINI GOLF", "DRIVING RANGE", "TEN PIN", "TENPIN", "INDOOR"]
HAZARDS = {"bushfire": lot_screen.HAZARD_LAYERS["bushfire"],
           "biodiversity": lot_screen.HAZARD_LAYERS["biodiversity"]}
RESIDENTIAL = {"R1", "R2", "R3", "R4", "RU5"}
MIN_HA, MAX_HA = 0.8, 150.0
WORKERS = 8


def named_features() -> list[dict]:
    """Every feature of interest whose name mentions golf or bowls."""
    found = []
    for lid, lname in aerials.find_layers(FEATURES):
        meta = aerials.get_json(f"{FEATURES}/{lid}?f=json")
        fields = [f["name"] for f in meta.get("fields", [])]
        name_field = next((f for f in fields if f.lower() == "generalname"), None)
        if not name_field:
            continue
        where = " OR ".join(f"UPPER({name_field}) LIKE '%{w}%'" for w in WORDS)
        offset = 0
        while True:
            try:
                out = arcgis.query(f"{FEATURES}/{lid}", {
                    "where": where, "outFields": name_field, "returnGeometry": "true",
                    "outSR": 4326, "maxAllowableOffset": 0.0002,
                    "orderByFields": fields[0], "resultOffset": offset,
                    "resultRecordCount": 1000}, tries=3, timeout=90)
            except Exception as e:
                print(f"  layer {lname}: {str(e)[:100]}", flush=True)
                break
            got = out.get("features", [])
            for f in got:
                g, name = f.get("geometry") or {}, (f["attributes"].get(name_field) or "").strip()
                if "x" in g:
                    lon, lat = g["x"], g["y"]
                elif g.get("rings"):
                    ring = max(g["rings"], key=len)
                    lon = sum(p[0] for p in ring) / len(ring)
                    lat = sum(p[1] for p in ring) / len(ring)
                elif g.get("paths"):
                    path = g["paths"][0]
                    lon, lat = path[len(path) // 2]
                else:
                    continue
                if name and not any(w in name.upper() for w in SKIP_WORDS):
                    found.append({"name": name.title(), "lon": lon, "lat": lat})
            if len(got) < 1000:
                break
            offset += len(got)
        print(f"  {lname}: {len(found)} so far", flush=True)
    return found


_cache: dict[tuple, object] = {}
_lock = threading.Lock()


def hazard_geoms(name: str, env: str, proj) -> list:
    """Hazard shapes touching an envelope. Each shape is downloaded once."""
    layer = HAZARDS[name]
    ids = arcgis.query(layer, {**lot_screen.spatial(env), "where": "1=1",
                               "returnIdsOnly": "true"}, tries=2, timeout=60).get("objectIds") or []
    with _lock:
        need = [i for i in ids if (name, i) not in _cache]
    if need:
        feats = lot_screen.fetch_by_ids(layer, need, "*", 0.00005, 25)
        with _lock:
            for i in need:
                _cache.setdefault((name, i), None)
            for f in feats:
                a = f.get("attributes") or {}
                oid = a.get("OBJECTID") or a.get("objectid")
                _cache[(name, oid)] = (f.get("geometry") or {}).get("rings"), str(a.get("d_Category") or "")
    out = []
    for i in ids:
        hit = _cache.get((name, i))
        if hit and hit[0]:
            g = lot_screen.rings_to_geom(hit[0], proj)
            if g is not None:
                out.append((g, hit[1]))
    return out


def assess(prop: dict, readings: dict, priority: set[str]) -> dict | None:
    rings = (prop.get("geometry") or {}).get("rings")
    if not rings:
        return None
    lats = [p[1] for r in rings for p in r]
    lons = [p[0] for r in rings for p in r]
    proj = lot_screen.Projection(sum(lats) / len(lats))
    geom = lot_screen.rings_to_geom(rings, proj)
    if geom is None or not (MIN_HA * 1e4 <= geom.area <= MAX_HA * 1e4):
        return None
    pad_lon, pad_lat = 80 / proj.kx, 80 / proj.ky
    env = f"{min(lons) - pad_lon:.6f},{min(lats) - pad_lat:.6f},{max(lons) + pad_lon:.6f},{max(lats) + pad_lat:.6f}"
    zf = arcgis.query(arcgis.LAND_ZONING, {
        **lot_screen.spatial(env), "where": "EPI_TYPE='LEP'",
        "outFields": "SYM_CODE,PCO_REF_KEY,LGA_NAME", "returnGeometry": "true",
        "outSR": 4326, "maxAllowableOffset": 0.00003, "geometryPrecision": 6},
        tries=3, timeout=120).get("features", [])
    by_zone, adjoining, best = {}, set(), (0.0, None)
    for f in zf:
        g = lot_screen.rings_to_geom((f.get("geometry") or {}).get("rings"), proj)
        if g is None:
            continue
        a = f["attributes"]
        inside = geom.intersection(g).area
        if inside > 100:
            by_zone[a["SYM_CODE"]] = by_zone.get(a["SYM_CODE"], 0.0) + inside
            if inside > best[0]:
                best = (inside, a)
        if inside < 0.5 * g.area and geom.distance(g) <= 40:
            adjoining.add(a["SYM_CODE"])
    if best[1] is None or best[1]["LGA_NAME"] not in priority:
        return None
    council, ref = best[1]["LGA_NAME"], best[1]["PCO_REF_KEY"]
    main = max(by_zone, key=by_zone.get)
    flags = readings.get(ref, {}).get(main)
    land_lease = rules.caravan_parks(flags) if flags else rules.UNREAD
    seniors = rules.seniors_housing(flags) if flags else rules.UNREAD
    blocked, pct = [], {}
    for name in HAZARDS:
        try:
            shapes = hazard_geoms(name, env, proj)
        except Exception:
            pct[name] = None
            continue
        parts = [geom.intersection(g) for g, cat in shapes
                 if not (name == "bushfire" and "buffer" in cat.lower())]
        parts = [x for x in parts if not x.is_empty]
        u = unary_union(parts) if parts else None
        pct[name] = lot_screen.pct(u.area, geom.area) if u is not None else 0
        if u is not None:
            blocked.append(u)
    clear = geom.difference(unary_union(blocked)) if blocked else geom
    lon, lat = proj.inv(*geom.representative_point().coords[0])
    return {
        "propid": prop["attributes"].get("propid"),
        "address": prop["attributes"].get("address") or "",
        "council": council, "plan": ref,
        "ha": round(geom.area / 1e4, 2), "clear_ha": round(clear.area / 1e4, 2),
        "main_zone": main,
        "zones": {z: round(v / 1e4, 2) for z, v in sorted(by_zone.items())},
        "adjoining_zones": sorted(adjoining - {main}),
        "adjoins_residential": bool((adjoining | set(by_zone)) & RESIDENTIAL),
        "land_lease": land_lease, "seniors_plan": seniors,
        "bush_veg_pct": pct.get("bushfire"), "bio_pct": pct.get("biodiversity"),
        "lon": round(lon, 6), "lat": round(lat, 6),
        "outline": lot_screen.outline(geom, proj),
    }


def main() -> int:
    t0 = time.time()
    readings = rules.load_readings()
    priority = {l.strip() for l in (ROOT / "config" / "priority_councils.txt").read_text().splitlines()
                if l.strip() and not l.startswith("#")}
    feats = named_features()
    print(f"{len(feats)} named golf and bowling features in NSW", flush=True)

    def prop_at(f):
        try:
            out = arcgis.query(PROPERTIES, {
                "geometry": f"{f['lon']},{f['lat']}", "geometryType": "esriGeometryPoint",
                "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
                "outFields": "propid,address", "returnGeometry": "true", "outSR": 4326,
                "maxAllowableOffset": 0.00003, "geometryPrecision": 6,
                "resultRecordCount": 1}, tries=2, timeout=60).get("features") or []
            return f, (out[0] if out else None)
        except Exception:
            return f, None

    with ThreadPoolExecutor(WORKERS) as pool:
        pairs = list(pool.map(prop_at, feats))
    props: dict = {}
    for f, p in pairs:
        if p is None:
            continue
        pid = p["attributes"].get("propid")
        entry = props.setdefault(pid, {"prop": p, "names": []})
        if f["name"] not in entry["names"]:
            entry["names"].append(f["name"])
    print(f"{len(props)} distinct properties", flush=True)

    def one(entry):
        try:
            rec = assess(entry["prop"], readings, priority)
        except Exception as e:
            print("  failed:", entry["names"][:1], str(e)[:100], flush=True)
            return None
        if rec:
            rec["name"] = " / ".join(sorted(entry["names"], key=len)[:2])
            up = rec["name"].upper()
            rec["kind"] = "golf" if "GOLF" in up or "COUNTRY CLUB" in up else "bowling"
        return rec

    with ThreadPoolExecutor(WORKERS) as pool:
        clubs = [r for r in pool.map(one, props.values()) if r]
    with ThreadPoolExecutor(WORKERS) as pool:
        for rec, where in zip(clubs, pool.map(lambda r: aerials.locate(r["lon"], r["lat"]), clubs)):
            rec["suburb"] = (where.get("suburb") or "").title()
    clubs.sort(key=lambda r: (r["council"], r["name"]))
    out = {"generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "seconds": round(time.time() - t0), "clubs": clubs}
    (ROOT / "data" / "clubs.json").write_text(json.dumps(out, separators=(",", ":")))
    cols = ["name", "kind", "suburb", "council", "address", "ha", "clear_ha", "main_zone",
            "adjoining_zones", "adjoins_residential", "land_lease", "seniors_plan",
            "bush_veg_pct", "bio_pct", "lat", "lon", "propid"]
    with (ROOT / "data" / "clubs.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in clubs:
            w.writerow([" ".join(r[c]) if c == "adjoining_zones" else r[c] for c in cols])
    print(f"wrote data/clubs.json and .csv: {len(clubs)} clubs in {out['seconds']}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
