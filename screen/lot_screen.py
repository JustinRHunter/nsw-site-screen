"""Lot screen for one council.

Finds every lot with at least one hectare inside a zone where the council
plan permits caravan parks (the land lease route) or seniors housing, then
measures how much of that land is mapped as flood, bushfire vegetation or
high biodiversity value.

Writes data/sites/<council>.json (for the app) and .csv (for reading).

What it does not do: ownership, current use, sewer capacity, price.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
import pathlib
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

from screen import arcgis, rules

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "sites"

P = arcgis.PLANNING
HAZARD_LAYERS = {
    "flood": f"{P}/ePlanning/Planning_Portal_Hazard/MapServer/230",
    "bushfire": f"{P}/ePlanning/Planning_Portal_Hazard/MapServer/229",
    "heritage": f"{P}/Planning/EPI_Primary_Planning_Layers/MapServer/0",
    "biodiversity": f"{P}/ePlanning/BiodiversityValuesMap/MapServer/1",
}
# Town and private zones only. Public recreation land cannot be bought, and
# rural zones are mostly shut to land lease by state policy.
CANDIDATE_ZONES = ["R1", "R2", "R3", "R5", "RU5", "SP3", "RE2"]
CELL_M = 4000            # the council is searched in 4 km squares
MIN_ELIGIBLE_M2 = 9500   # one hectare, less a margin for simplified shapes
LOT_FILTER = "Shape__Area > 13000"  # projected m2: at least ~0.9 ha anywhere in NSW
MAX_SITES_IN_APP = 500
WORKERS = 6


class Projection:
    """Longitude/latitude to local metres, good to a fraction of a percent."""

    def __init__(self, lat0: float):
        self.kx = 111320.0 * math.cos(math.radians(lat0))
        self.ky = 110574.0

    def fwd(self, lon: float, lat: float) -> tuple[float, float]:
        return lon * self.kx, lat * self.ky

    def inv(self, x: float, y: float) -> tuple[float, float]:
        return x / self.kx, y / self.ky


def _signed_area(pts) -> float:
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:])) / 2


def rings_to_geom(rings, proj: Projection):
    """ArcGIS rings (lon/lat) to a shapely geometry in metres, or None."""
    polys = []
    for ring in rings or []:
        if len(ring) < 4:
            continue
        pts = [proj.fwd(x, y) for x, y in ring]
        p = Polygon(pts)
        if not p.is_valid:
            p = p.buffer(0)
        if p.is_empty or p.area <= 0:
            continue
        polys.append((p, _signed_area(pts)))
    if not polys:
        return None
    # Esri convention: outer rings run clockwise (negative area), holes the
    # other way.
    outers = [p for p, a in polys if a <= 0]
    holes = [p for p, a in polys if a > 0]
    biggest = max(p.area for p, _ in polys)
    geom = None
    if outers:
        geom = unary_union(outers)
        if holes:
            geom = geom.difference(unary_union(holes))
    if geom is None or geom.is_empty or geom.area < 0.5 * biggest:
        # Orientation was not as expected: fall back to even-odd nesting.
        geom = None
        for p, _ in sorted(polys, key=lambda t: -t[0].area):
            if geom is None:
                geom = p
            elif geom.contains(p.representative_point()):
                geom = geom.difference(p)
            else:
                geom = geom.union(p)
    if geom is None or geom.is_empty:
        return None
    return geom if geom.is_valid else geom.buffer(0)


def envelope_param(env_m, proj: Projection) -> str:
    x0, y0, x1, y1 = env_m
    lon0, lat0 = proj.inv(x0, y0)
    lon1, lat1 = proj.inv(x1, y1)
    return f"{lon0:.6f},{lat0:.6f},{lon1:.6f},{lat1:.6f}"


def spatial(env: str) -> dict:
    return {"geometry": env, "geometryType": "esriGeometryEnvelope",
            "inSR": 4326, "spatialRel": "esriSpatialRelIntersects"}


def fetch_by_ids(layer: str, ids: list[int], fields: str, tol: float, size: int):
    feats = []
    for batch in arcgis.chunks(ids, size):
        out = arcgis.query(layer, {
            "objectIds": ",".join(map(str, batch)), "outFields": fields,
            "returnGeometry": "true", "outSR": 4326,
            "maxAllowableOffset": tol, "geometryPrecision": 6})
        feats.extend(out.get("features", []))
    return feats


def fetch_lots(env: str) -> list[dict]:
    feats, offset, page = [], 0, 1000
    while True:
        out = arcgis.query(arcgis.LOTS, {
            **spatial(env), "where": LOT_FILTER,
            "outFields": "objectid,cadid,lotidstring,urbanity,classsubtype",
            "returnGeometry": "true", "outSR": 4326,
            "maxAllowableOffset": 0.00002, "geometryPrecision": 6,
            "orderByFields": "objectid", "resultOffset": offset,
            "resultRecordCount": page})
        got = out.get("features", [])
        feats.extend(got)
        if len(got) < page and not out.get("exceededTransferLimit"):
            return feats
        if not got:
            return feats
        offset += len(got)


def cells_for(geoms, tree: STRtree, bounds) -> list[tuple]:
    """4 km squares covering the bounds that touch any of the geometries."""
    x0, y0, x1, y1 = bounds
    out = []
    nx = int(math.ceil((x1 - x0) / CELL_M)) or 1
    ny = int(math.ceil((y1 - y0) / CELL_M)) or 1
    for i in range(nx):
        for j in range(ny):
            env = (x0 + i * CELL_M, y0 + j * CELL_M,
                   x0 + (i + 1) * CELL_M, y0 + (j + 1) * CELL_M)
            b = box(*env)
            if any(geoms[k].intersects(b) for k in tree.query(b)):
                out.append(env)
    return out


def pct(part: float, whole: float) -> int:
    return int(round(100 * part / whole)) if whole > 0 else 0


def outline(geom, proj: Projection) -> list[list[list[float]]]:
    """Simplified outer rings in lon/lat for drawing."""
    g = geom.simplify(4)
    parts = list(g.geoms) if hasattr(g, "geoms") else [g]
    rings = []
    for p in sorted(parts, key=lambda q: -q.area)[:4]:
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        rings.append([[round(v, 5) for v in proj.inv(x, y)]
                      for x, y in p.exterior.coords])
    return rings


def screen(council: str) -> dict:
    t0 = time.time()
    readings = rules.load_readings()
    zones_sql = ",".join(f"'{z}'" for z in CANDIDATE_ZONES)
    where = (f"LGA_NAME='{council}' AND EPI_TYPE='LEP' "
             f"AND SYM_CODE IN ({zones_sql})")
    ids = arcgis.object_ids(arcgis.LAND_ZONING, where)
    print(f"{council}: {len(ids)} zone areas in candidate zones", flush=True)
    raw = fetch_by_ids(arcgis.LAND_ZONING, ids,
                       "SYM_CODE,PCO_REF_KEY", 0.00002, 100)

    lats = [pt[1] for f in raw for r in (f.get("geometry") or {}).get("rings", [])[:1]
            for pt in r[:1]]
    if not lats:
        raise SystemExit(f"no zoning found for {council}")
    proj = Projection(sum(lats) / len(lats))

    zgeoms, zmeta, unread = [], [], 0
    for f in raw:
        a = f["attributes"]
        flags = readings.get(a["PCO_REF_KEY"], {}).get(a["SYM_CODE"])
        if not flags:
            unread += 1
            continue
        cp = rules.caravan_parks(flags) == rules.YES
        sh = rules.seniors_housing(flags) == rules.YES
        if not (cp or sh):
            continue
        g = rings_to_geom((f.get("geometry") or {}).get("rings"), proj)
        if g is None:
            continue
        zgeoms.append(g)
        zmeta.append((a["SYM_CODE"], a["PCO_REF_KEY"], cp, sh))
    if not zgeoms:
        raise SystemExit(f"no permitted zones found for {council}")
    ztree = STRtree(zgeoms)
    bounds = unary_union([g.envelope for g in zgeoms]).bounds
    cells = cells_for(zgeoms, ztree, bounds)
    print(f"{len(zgeoms)} permitted zone areas, {unread} unread, "
          f"{len(cells)} search squares", flush=True)

    with ThreadPoolExecutor(WORKERS) as pool:
        pages = list(pool.map(lambda c: fetch_lots(envelope_param(c, proj)), cells))
    lots = {}
    for page in pages:
        for f in page:
            lots[f["attributes"]["objectid"]] = f
    print(f"{len(lots)} lots of about 1 ha or more in those squares", flush=True)

    kept = []
    for f in lots.values():
        g = rings_to_geom((f.get("geometry") or {}).get("rings"), proj)
        if g is None:
            continue
        by_zone, ll_parts, sh_parts, plans = {}, [], [], set()
        for k in ztree.query(g):
            inter = g.intersection(zgeoms[k])
            if inter.is_empty or inter.area < 50:
                continue
            zone, ref, cp, sh = zmeta[k]
            by_zone[zone] = by_zone.get(zone, 0.0) + inter.area
            plans.add(ref)
            if cp:
                ll_parts.append(inter)
            if sh:
                sh_parts.append(inter)
        ll = unary_union(ll_parts) if ll_parts else None
        shg = unary_union(sh_parts) if sh_parts else None
        ll_area = ll.area if ll is not None else 0.0
        sh_area = shg.area if shg is not None else 0.0
        if max(ll_area, sh_area) < MIN_ELIGIBLE_M2:
            continue
        elig = unary_union([x for x in (ll, shg) if x is not None])
        kept.append({"f": f, "geom": g, "elig": elig, "ll": ll_area,
                     "sh": sh_area, "zones": by_zone, "plans": plans})
    print(f"{len(kept)} lots have 1 ha or more in a permitted zone", flush=True)

    # Hazard layers, fetched once for the squares that hold kept lots.
    hazard_cells = set()
    for k in kept:
        cx, cy = k["elig"].representative_point().coords[0]
        hazard_cells.add((math.floor(cx / CELL_M) * CELL_M,
                          math.floor(cy / CELL_M) * CELL_M,
                          math.floor(cx / CELL_M) * CELL_M + CELL_M,
                          math.floor(cy / CELL_M) * CELL_M + CELL_M))
        bx0, by0, bx1, by1 = k["geom"].bounds
        if bx1 - bx0 > CELL_M or by1 - by0 > CELL_M:
            hazard_cells.add((bx0, by0, bx1, by1))
    hazards, status = {}, {}
    for name, layer in HAZARD_LAYERS.items():
        try:
            def cell_ids(c, layer=layer):
                out = arcgis.query(layer, {**spatial(envelope_param(c, proj)),
                                           "where": "1=1", "returnIdsOnly": "true"})
                return out.get("objectIds") or []
            with ThreadPoolExecutor(WORKERS) as pool:
                hid = sorted({i for got in pool.map(cell_ids, hazard_cells) for i in got})
            feats = fetch_by_ids(layer, hid, "*", 0.00004, 25)
            geoms, cats = [], []
            for f in feats:
                g = rings_to_geom((f.get("geometry") or {}).get("rings"), proj)
                if g is None:
                    continue
                a = f.get("attributes") or {}
                geoms.append(g)
                cats.append(str(a.get("d_Category") or a.get("LAY_CLASS") or ""))
            hazards[name] = (geoms, cats, STRtree(geoms) if geoms else None)
            status[name] = f"assessed ({len(geoms)} mapped areas nearby)"
        except Exception as e:  # a layer that will not download is reported, not fatal
            hazards[name] = ([], [], None)
            status[name] = f"not assessed: {str(e)[:120]}"
        print(f"  {name}: {status[name]}", flush=True)

    def overlap(elig, name, want=None):
        geoms, cats, tree = hazards[name]
        if tree is None:
            return None
        parts = []
        for k in tree.query(elig):
            if want is not None and not want(cats[k]):
                continue
            inter = elig.intersection(geoms[k])
            if not inter.is_empty:
                parts.append(inter)
        return unary_union(parts) if parts else None

    sites = []
    for k in kept:
        elig, a = k["elig"], k["f"]["attributes"]
        flood = overlap(elig, "flood")
        veg = overlap(elig, "bushfire", lambda c: "buffer" not in c.lower())
        buf = overlap(elig, "bushfire", lambda c: "buffer" in c.lower())
        bio = overlap(elig, "biodiversity")
        her = overlap(elig, "heritage")
        blocked = [x for x in (flood, veg, bio) if x is not None]
        clear = elig.difference(unary_union(blocked)) if blocked else elig
        lon, lat = proj.inv(*elig.representative_point().coords[0])
        ea = elig.area
        sites.append({
            "id": a.get("lotidstring"), "cadid": a.get("cadid"),
            "council": council, "plans": sorted(k["plans"]),
            "lot_ha": round(k["geom"].area / 1e4, 2),
            "ll_ha": round(k["ll"] / 1e4, 2), "sh_ha": round(k["sh"] / 1e4, 2),
            "clear_ha": round(clear.area / 1e4, 2),
            "zones": {z: round(v / 1e4, 2) for z, v in sorted(k["zones"].items())},
            "flood_pct": pct(flood.area, ea) if flood is not None else 0,
            "bush_veg_pct": pct(veg.area, ea) if veg is not None else 0,
            "bush_buf_pct": pct(buf.area, ea) if buf is not None else 0,
            "bio_pct": pct(bio.area, ea) if bio is not None else 0,
            "heritage": bool(her is not None and her.area > 0.01 * ea),
            "urbanity": a.get("urbanity"),
            "lon": round(lon, 6), "lat": round(lat, 6),
            "outline": outline(k["geom"], proj),
        })
    sites.sort(key=lambda s: (-s["clear_ha"], s["id"] or ""))
    return {
        "council": council,
        "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "counts": {"zone_areas": len(zgeoms), "zone_areas_unread": unread,
                   "search_squares": len(cells), "lots_checked": len(lots),
                   "sites": len(sites)},
        "layers": status,
        "seconds": round(time.time() - t0),
        "sites": sites,
    }


def slug(council: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in council.lower()).strip("_")


def write(result: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    name = slug(result["council"])
    cols = ["id", "cadid", "council", "lot_ha", "ll_ha", "sh_ha", "clear_ha",
            "zones", "flood_pct", "bush_veg_pct", "bush_buf_pct", "bio_pct",
            "heritage", "urbanity", "lat", "lon"]
    with (OUT_DIR / f"{name}.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for s in result["sites"]:
            w.writerow([" ".join(f"{z}:{h}" for z, h in s["zones"].items())
                        if c == "zones" else s[c] for c in cols])
    app = dict(result, sites=result["sites"][:MAX_SITES_IN_APP])
    (OUT_DIR / f"{name}.json").write_text(json.dumps(app, separators=(",", ":")))
    print(f"wrote data/sites/{name}.json and .csv: {len(result['sites'])} sites "
          f"in {result['seconds']}s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("council", help="council name as spelled in the zoning data")
    args = ap.parse_args()
    write(screen(args.council.upper()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
