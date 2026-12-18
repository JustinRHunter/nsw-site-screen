"""Assemble the app's data files from the screen's outputs.

Reads data/ and writes app/data/, which is published beside app/index.html.
Run from the repository root: python app/build.py
"""
from __future__ import annotations

import csv
import datetime
import json
import pathlib
import shutil
import zoneinfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "data", ROOT / "app" / "data"


def in_use(info: dict) -> str:
    """Why a lot is plainly in use already, from its address count and named buildings."""
    n = info.get("addresses") or 0
    named = [f.split(" / ")[-1].title() for f in info.get("features", [])
             if f.startswith("BuildingComplexPoint") and " / " in f]
    if n > 2:
        return f"{n} street addresses" + (f", {named[0]}" if named else "")
    return named[0] if named else ""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    reviews = json.loads((ROOT / "config" / "reviews.json").read_text())
    info_path = DATA / "aerials" / "info.json"
    info = json.loads(info_path.read_text()) if info_path.exists() else {}
    shutil.rmtree(OUT / "aerials", ignore_errors=True)
    (OUT / "aerials").mkdir()
    index = []
    for path in sorted((DATA / "sites").glob("*.json")):
        d = json.loads(path.read_text())
        picks = 0
        for s in d["sites"]:
            i, r = info.get(str(s["cadid"]), {}), reviews.get(s["id"], {})
            if i.get("suburb"):
                s["suburb"] = i["suburb"]
            if i.get("address"):
                s["address"] = i["address"]
            use = r.get("unsuitable") or in_use(i)
            if use:
                s["use"] = use
            if r.get("rank"):
                s["pick"] = r["rank"]
                picks += 1
            if r.get("possible"):
                s["possible"] = True
            if r.get("note"):
                s["review"] = r["note"]
            photo = DATA / "aerials" / f"{s['cadid']}.jpg"
            if photo.exists() and not use:  # photos of lots in use are not shipped
                shutil.copyfile(photo, OUT / "aerials" / photo.name)
                s["photo"] = True
        (OUT / path.name).write_text(json.dumps(d, separators=(",", ":")))
        when = datetime.datetime.strptime(d["generated"], "%Y-%m-%d %H:%M UTC").replace(
            tzinfo=datetime.timezone.utc).astimezone(zoneinfo.ZoneInfo("Australia/Sydney"))
        index.append({"council": d["council"], "file": f"data/{path.name}",
                      "sites": len(d["sites"]), "picks": picks, "generated": f"{when.day} {when:%b %Y}",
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
