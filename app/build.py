"""Assemble the app's data files from the screen's outputs.

Reads data/ and writes app/data/, which is published beside app/index.html.
Run from the repository root: python app/build.py
"""
from __future__ import annotations

import csv
import datetime
import json
import pathlib
import zoneinfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "data", ROOT / "app" / "data"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for path in sorted((DATA / "sites").glob("*.json")):
        d = json.loads(path.read_text())
        (OUT / path.name).write_text(json.dumps(d, separators=(",", ":")))
        when = datetime.datetime.strptime(d["generated"], "%Y-%m-%d %H:%M UTC").replace(
            tzinfo=datetime.timezone.utc).astimezone(zoneinfo.ZoneInfo("Australia/Sydney"))
        index.append({"council": d["council"], "file": f"data/{path.name}",
                      "sites": len(d["sites"]), "generated": f"{when.day} {when:%b %Y}",
                      "layers": d["layers"], "counts": d["counts"]})
    # Nearest to Sydney first.
    order = ["CENTRAL COAST", "MID-COAST", "PORT MACQUARIE-HASTINGS", "COFFS HARBOUR"]
    index.sort(key=lambda i: (order.index(i["council"]) if i["council"] in order else 99,
                              -i["sites"]))
    (OUT / "index.json").write_text(json.dumps(index, indent=1))

    rules = list(csv.DictReader((DATA / "rules_map.csv").open()))
    for r in rules:
        r["hectares"] = float(r["hectares"])
        r["areas"] = int(r["areas"])
    (OUT / "rules_map.json").write_text(json.dumps(rules, separators=(",", ":")))

    summary = []
    for r in csv.DictReader((DATA / "rules_summary.csv").open()):
        mine = [x for x in rules if x["council"] == r["council"]]
        summary.append({
            "council": r["council"],
            "ll_zones": r["land_lease_town_zones"],
            "ll_ha": int(r["land_lease_town_ha"]),
            "private_ha": int(r["land_lease_private_ha"]),
            "ll_rural_zones": r["land_lease_rural_zones"],
            "sh_zones": r["seniors_zones"],
            "sh_ha": int(r["seniors_town_ha"]),
            "unread_all": bool(mine) and all(x["caravan_parks"] == "not read" for x in mine),
        })
    (OUT / "rules_summary.json").write_text(json.dumps(summary, separators=(",", ":")))

    councils = json.loads((DATA / "councils.json").read_text())
    (OUT / "councils.json").write_text(json.dumps(councils, separators=(",", ":")))
    print(f"app/data: {len(index)} councils screened, {len(rules)} rule rows, "
          f"{len(councils)} council outlines")


if __name__ == "__main__":
    main()
