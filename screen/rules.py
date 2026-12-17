"""Rules map: where caravan parks and seniors housing are permitted.

Joins the zone inventory (hectares of each zone in each council) to the land
use readings in rules/land_use_asmade.tsv and writes:

    data/rules_map.csv      one row per council, plan and zone
    data/rules_summary.csv  one row per council

A caravan park approval is the route to a land lease community, so
"caravan parks permitted" is the test for land lease.
"""
from __future__ import annotations

import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
READINGS = ROOT / "rules" / "land_use_asmade.tsv"
INVENTORY = ROOT / "data" / "zone_inventory.csv"
PRIORITY = ROOT / "config" / "priority_councils.txt"

YES, NO, UNREAD = "yes", "no", "not read"

# Zone groups used in the council summary.
TOWN = ["R1", "R2", "R3", "R5", "RU5"]      # residential and village
PRIVATE = ["SP3", "RE2"]                     # tourist and private recreation
RURAL = ["RU1", "RU2", "RU4", "RU6", "C3", "C4"]


def caravan_parks(flags: str) -> str:
    """Are caravan parks permitted, from the five flags for one zone?"""
    named, _, _, open3, closed4 = flags
    if named in "23":
        return YES
    if named == "4":
        return NO
    if open3 == "Y":      # not named, and unnamed uses are permitted
        return YES
    if closed4 == "Y":    # not named, and unnamed uses are prohibited
        return NO
    return UNREAD


def seniors_housing(flags: str) -> str:
    """Is seniors housing permitted under the council plan?

    Seniors housing is a kind of residential accommodation, so where it is
    not named the group term decides before the catch-all does.
    """
    _, named, group, open3, closed4 = flags
    if named in "23":
        return YES
    if named == "4":
        return NO
    if group in "23":
        return YES
    if group == "4":
        return NO
    if open3 == "Y":
        return YES
    if closed4 == "Y":
        return NO
    return UNREAD


def load_readings(path: pathlib.Path = READINGS) -> dict[str, dict[str, str]]:
    """Plan reference -> {zone: flags}."""
    out: dict[str, dict[str, str]] = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        ref, _council, _plan, zones = line.split("\t")
        table = {}
        for item in zones.split():
            zone, flags = item.split("=")
            if len(flags) != 5:
                raise ValueError(f"bad flags for {ref} {zone}: {flags}")
            table[zone] = flags
        out[ref] = table
    return out


def main() -> int:
    readings = load_readings()
    priority = {l.strip() for l in PRIORITY.read_text().splitlines()
                if l.strip() and not l.startswith("#")}
    rows = []
    for r in csv.DictReader(INVENTORY.open()):
        if r["council"] not in priority or r["instrument_type"] != "LEP":
            continue
        flags = readings.get(r["instrument_ref"], {}).get(r["zone"])
        rows.append({
            "council": r["council"],
            "plan": r["instrument"],
            "plan_ref": r["instrument_ref"],
            "zone": r["zone"],
            "zone_name": r["zone_name"],
            "hectares": float(r["hectares"]),
            "areas": int(r["polygons"]),
            "caravan_parks": caravan_parks(flags) if flags else UNREAD,
            "seniors_housing": seniors_housing(flags) if flags else UNREAD,
            "basis": "plan as made" if flags else "",
        })
    out = ROOT / "data" / "rules_map.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    summary: dict[str, dict] = {}
    for r in rows:
        s = summary.setdefault(r["council"], {
            "council": r["council"],
            "land_lease_town_zones": set(), "land_lease_town_ha": 0.0,
            "land_lease_private_ha": 0.0, "land_lease_rural_zones": set(),
            "seniors_zones": set(), "seniors_town_ha": 0.0, "zones_not_read": 0})
        z, ha = r["zone"], r["hectares"]
        if r["caravan_parks"] == UNREAD:
            s["zones_not_read"] += 1
        if r["caravan_parks"] == YES:
            if z in TOWN:
                s["land_lease_town_zones"].add(z)
                s["land_lease_town_ha"] += ha
            elif z in PRIVATE:
                s["land_lease_private_ha"] += ha
            elif z in RURAL:
                s["land_lease_rural_zones"].add(z)
        if r["seniors_housing"] == YES and z in TOWN:
            s["seniors_zones"].add(z)
            s["seniors_town_ha"] += ha
    out2 = ROOT / "data" / "rules_summary.csv"
    cols = ["council", "land_lease_town_zones", "land_lease_town_ha",
            "land_lease_private_ha", "land_lease_rural_zones",
            "seniors_zones", "seniors_town_ha", "zones_not_read"]
    with out2.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for s in sorted(summary.values(), key=lambda s: -s["land_lease_town_ha"]):
            w.writerow([s["council"],
                        " ".join(sorted(s["land_lease_town_zones"])),
                        round(s["land_lease_town_ha"]),
                        round(s["land_lease_private_ha"]),
                        " ".join(sorted(s["land_lease_rural_zones"])),
                        " ".join(sorted(s["seniors_zones"])),
                        round(s["seniors_town_ha"]),
                        s["zones_not_read"]])
    print(f"wrote {out.relative_to(ROOT)} ({len(rows)} rows) and "
          f"{out2.relative_to(ROOT)} ({len(summary)} councils)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
