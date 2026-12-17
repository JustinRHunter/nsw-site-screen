"""Zone inventory: hectares of each candidate zone in every council.

This is the geographic half of the statewide rules map. It says how much
land each council has in the zones that could take a seniors community.
Which of those zones actually permit the use is decided separately, from
each council's land use table.

Writes data/zone_inventory.csv with one row per council, planning
instrument and zone.
"""
from __future__ import annotations

import csv
import pathlib
import sys
import time

from screen import arcgis

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "zone_inventory.csv"

# Zones worth measuring: where caravan parks or seniors housing are commonly
# permitted, plus the rural and large-lot zones on town edges.
ZONES = ["SP3", "RE2", "RE1", "RU5", "R1", "R2", "R3", "R5",
         "RU1", "RU2", "RU4", "RU6", "C3", "C4"]
FIELDS = "LGA_NAME,EPI_NAME,PCO_REF_KEY,EPI_TYPE,SYM_CODE,LAY_CLASS"
CHUNK = 150
TOLERANCE_DEG = 0.0002  # about 20 m: shapes are simplified before download


def main() -> int:
    totals: dict[tuple, list[float]] = {}
    started = time.time()
    for zone in ZONES:
        ids = arcgis.object_ids(arcgis.LAND_ZONING, f"SYM_CODE='{zone}'")
        print(f"{zone}: {len(ids)} polygons", flush=True)
        for batch in arcgis.chunks(ids, CHUNK):
            out = arcgis.query(arcgis.LAND_ZONING, {
                "objectIds": ",".join(map(str, batch)),
                "outFields": FIELDS,
                "returnGeometry": "true",
                "outSR": 4326,
                "maxAllowableOffset": TOLERANCE_DEG,
                "geometryPrecision": 5,
            })
            for f in out.get("features", []):
                a = f["attributes"]
                key = (a["LGA_NAME"], a["EPI_NAME"], a["PCO_REF_KEY"],
                       a["EPI_TYPE"], a["SYM_CODE"], a["LAY_CLASS"])
                rings = (f.get("geometry") or {}).get("rings") or []
                row = totals.setdefault(key, [0, 0.0])
                row[0] += 1
                row[1] += arcgis.polygon_area_ha(rings)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["council", "instrument", "instrument_ref", "instrument_type",
                    "zone", "zone_name", "polygons", "hectares"])
        for key in sorted(totals, key=lambda k: tuple("" if v is None else str(v) for v in k)):
            n, ha = totals[key]
            w.writerow([*key, int(n), round(ha, 1)])
    print(f"wrote {OUT.relative_to(ROOT)}: {len(totals)} rows "
          f"in {round(time.time() - started)}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
