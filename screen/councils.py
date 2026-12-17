"""Council boundaries, heavily simplified, for the app's map.

Writes data/councils.json: a list of {name, rings} in longitude/latitude.
"""
from __future__ import annotations

import json
import pathlib
import sys

from screen import arcgis

ROOT = pathlib.Path(__file__).resolve().parent.parent
LGA = f"{arcgis.SPATIAL}/NSW_Administrative_Boundaries_Theme/FeatureServer/8"


def main() -> int:
    feats, offset = [], 0
    while True:
        out = arcgis.query(LGA, {
            "where": "1=1", "outFields": "lganame,councilname",
            "returnGeometry": "true", "outSR": 4326,
            "maxAllowableOffset": 0.004, "geometryPrecision": 3,
            "orderByFields": "rid", "resultOffset": offset,
            "resultRecordCount": 200})
        got = out.get("features", [])
        feats.extend(got)
        if len(got) < 200:
            break
        offset += len(got)
    councils = []
    for f in feats:
        rings = [r for r in (f.get("geometry") or {}).get("rings", [])
                 if len(r) >= 4 and abs(arcgis.ring_area_m2(r)) > 2e7]
        if rings:
            councils.append({"name": f["attributes"]["lganame"], "rings": rings})
    out = ROOT / "data" / "councils.json"
    out.write_text(json.dumps(councils, separators=(",", ":")))
    print(f"wrote {out.relative_to(ROOT)}: {len(councils)} councils, "
          f"{out.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
