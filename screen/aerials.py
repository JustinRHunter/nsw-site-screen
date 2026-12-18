"""Aerial photo, address count and nearby named features for a list of lots.

The lot screen cannot see what is on a lot. This fetches the state's aerial
imagery for each requested lot, draws the lot boundary on it, and counts the
street addresses inside, so a person (or a model) can judge current use.

Reads config/aerial_requests.json. Writes data/aerials/<cadid>.jpg and
data/aerials/info.json.
"""
from __future__ import annotations

import io
import json
import math
import pathlib
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw

from screen import arcgis

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "aerials"
# Imagery sources in order of preference: the state's own, then Esri's world
# imagery if the state server does not answer from where this runs.
SOURCES = [
    ("NSW Spatial Services", "https://maps.six.nsw.gov.au/arcgis/rest/services/public/NSW_Imagery/MapServer/tile/{z}/{y}/{x}"),
    ("Esri World Imagery", "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"),
]
ADDRESSES = f"{arcgis.SPATIAL}/NSW_Geocoded_Addressing_Theme/FeatureServer"
FEATURES = f"{arcgis.SPATIAL}/NSW_Features_of_Interest_Category/FeatureServer"


def tile_xy(lon: float, lat: float, z: int) -> tuple[float, float]:
    """Fractional tile coordinates in the standard web map scheme."""
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def fetch(url: str, tries: int = 2, timeout: int = 12) -> bytes | None:
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": arcgis.UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None


def get_json(url: str) -> dict:
    raw = fetch(url)
    return json.loads(raw) if raw else {}


def pick_source() -> tuple[str, str] | None:
    """The first imagery source that returns a real tile for central Sydney."""
    x, y = tile_xy(151.2093, -33.8688, 17)
    for name, template in SOURCES:
        raw = fetch(template.format(z=17, x=int(x), y=int(y)), tries=1, timeout=10)
        if raw and len(raw) > 1500:
            return name, template
    return None


def photo(rings, get=fetch, template: str = SOURCES[0][1]) -> tuple[Image.Image | None, int]:
    """Aerial image around the lot with its boundary drawn, and the zoom used."""
    lons = [p[0] for r in rings for p in r]
    lats = [p[1] for r in rings for p in r]
    lat0 = sum(lats) / len(lats)
    pad_lon = max((max(lons) - min(lons)) * 0.35, 60 / (111320 * math.cos(math.radians(lat0))))
    pad_lat = max((max(lats) - min(lats)) * 0.35, 60 / 110574)
    west, east = min(lons) - pad_lon, max(lons) + pad_lon
    south, north = min(lats) - pad_lat, max(lats) + pad_lat
    for z in range(19, 13, -1):
        x0, y0 = tile_xy(west, north, z)
        x1, y1 = tile_xy(east, south, z)
        tx0, ty0, tx1, ty1 = int(x0), int(y0), int(x1), int(y1)
        if (tx1 - tx0 + 1) * (ty1 - ty0 + 1) > 16:
            continue
        jobs = [(tx, ty) for tx in range(tx0, tx1 + 1) for ty in range(ty0, ty1 + 1)]
        with ThreadPoolExecutor(8) as pool:
            got = list(pool.map(lambda t: get(template.format(z=z, x=t[0], y=t[1])), jobs))
        if sum(1 for g in got if g) < max(1, len(jobs) // 2):
            continue  # this zoom is not served here: try one level out
        canvas = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), (120, 120, 120))
        for (tx, ty), raw in zip(jobs, got):
            if not raw:
                continue
            try:
                canvas.paste(Image.open(io.BytesIO(raw)).convert("RGB"),
                             ((tx - tx0) * 256, (ty - ty0) * 256))
            except Exception:
                pass
        draw = ImageDraw.Draw(canvas)
        for ring in rings:
            pts = [((tile_xy(lon, lat, z)[0] - tx0) * 256, (tile_xy(lon, lat, z)[1] - ty0) * 256)
                   for lon, lat in ring]
            draw.line(pts + pts[:1], fill=(255, 40, 40), width=4)
        box = (int((x0 - tx0) * 256), int((y0 - ty0) * 256),
               int((x1 - tx0) * 256), int((y1 - ty0) * 256))
        img = canvas.crop(box)
        img.thumbnail((512, 512))
        return img, z
    return None, 0


def find_layers(service: str) -> list[tuple[int, str]]:
    meta = get_json(service + "?f=json")
    return [(l["id"], l["name"]) for l in meta.get("layers", [])]


SUBURBS = f"{arcgis.SPATIAL}/NSW_Administrative_Boundaries_Theme/FeatureServer/2"
PROPERTIES = f"{arcgis.SPATIAL}/NSW_Land_Parcel_Property_Theme/FeatureServer/12"


def locate(lon: float, lat: float) -> dict:
    """Suburb and street address at a point inside the lot."""
    at = {"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
          "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
          "outFields": "*", "returnGeometry": "false", "resultRecordCount": 1}
    out = {}
    try:
        f = arcgis.query(SUBURBS, at, tries=1, timeout=25).get("features") or []
        if f:
            a = f[0]["attributes"]
            out["suburb"] = next((str(v) for k, v in a.items() if "suburbname" in k.lower() and v), "")
    except Exception:
        pass
    try:
        f = arcgis.query(PROPERTIES, at, tries=1, timeout=25).get("features") or []
        if f:
            out["address"] = f[0]["attributes"].get("address") or ""
    except Exception:
        pass
    return out


def lot_info(rings, address_layers, feature_layers) -> dict:
    info = {"addresses": None, "features": []}
    geom = json.dumps({"rings": rings, "spatialReference": {"wkid": 4326}})
    inside = {"geometry": geom, "geometryType": "esriGeometryPolygon", "inSR": 4326,
              "spatialRel": "esriSpatialRelIntersects", "where": "1=1"}
    for lid, name in address_layers:
        if "addresspoint" not in name.lower().replace(" ", ""):
            continue
        try:
            out = arcgis.query(f"{ADDRESSES}/{lid}", {**inside, "returnCountOnly": "true"}, tries=1, timeout=25)
            info["addresses"] = out.get("count")
            break
        except Exception:
            pass
    for lid, name in feature_layers:
        try:
            out = arcgis.query(f"{FEATURES}/{lid}", {**inside, "outFields": "*",
                               "returnGeometry": "false", "resultRecordCount": 4}, tries=1, timeout=20)
        except Exception:
            continue
        for f in out.get("features", []):
            a = f.get("attributes") or {}
            label = " / ".join(str(v) for k, v in a.items()
                               if v not in (None, "") and any(w in k.lower() for w in ("generalname", "name", "classsubtype", "foitype")))
            info["features"].append(f"{name}: {label}"[:140])
    return info


def main() -> int:
    requests = json.loads((ROOT / "config" / "aerial_requests.json").read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    address_layers, feature_layers = find_layers(ADDRESSES), find_layers(FEATURES)
    print("address layers:", address_layers)
    print("feature layers:", feature_layers, flush=True)
    source = pick_source()
    print("imagery source:", source[0] if source else "none reachable", flush=True)

    def one(req):
        rings = req["outline"]
        entry = {"id": req["id"], "council": req["council"], "photo": False, "zoom": 0,
                 "imagery": source[0] if source else ""}
        try:
            entry.update(lot_info(rings, address_layers, feature_layers))
            entry.update(locate(req["lon"], req["lat"]))
        except Exception as e:
            entry["info_error"] = str(e)[:120]
        target = OUT / f"{req['cadid']}.jpg"
        # A photo is only worth fetching where the lot is not plainly in use:
        # few street addresses and no named building complex on it.
        busy = (entry.get("addresses") or 0) > 2 or any(
            f.startswith("BuildingComplexPoint") for f in entry.get("features", []))
        if target.exists():
            entry.update(photo=True)
        elif source and (req.get("force") or not busy):
            try:
                img, z = photo(rings, template=source[1])
                if img is not None:
                    img.save(target, "JPEG", quality=72)
                    entry.update(photo=True, zoom=z)
            except Exception as e:
                entry["photo_error"] = str(e)[:120]
        print(req["id"], entry.get("photo"), entry.get("addresses"), entry.get("suburb"),
              entry.get("address"), flush=True)
        return str(req["cadid"]), entry

    with ThreadPoolExecutor(6) as pool:
        result = dict(pool.map(one, requests))
    info_path = OUT / "info.json"
    merged = json.loads(info_path.read_text()) if info_path.exists() else {}
    merged.update(result)  # keep earlier lots, refresh the ones just requested
    info_path.write_text(json.dumps(merged, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
