# Data sources

What the screen can and cannot reach, tested from GitHub's servers on
18 December 2026 with `probe/probe.py`. Saved responses are in `data/probe/`.

## Reachable

| Source | What it gives | Notes |
| --- | --- | --- |
| Planning layers, `mapprod3.environment.nsw.gov.au` | Land zoning for every council, heritage, lot size, flood planning, bushfire prone land, drinking water catchment, riparian land, biodiversity | Zoning layer carries council, plan name and the plan's legislation number. 131 councils, 160 planning instruments. Area statistics are not offered, so shapes are downloaded and measured. |
| State title boundaries, `portal.spatial.nsw.gov.au` | Every lot with its plan reference, area and an urban/rural flag; property addresses; council boundaries | 3,359,693 lots. 672,593 are about 1 ha or larger, of which 29,416 are flagged urban. 2,000 records per request. |
| Planning API, `api.apps1.nsw.gov.au` | Address and lot search, lot boundaries, the planning layers that touch a lot | Used for single-lot checks. No endpoint for permitted land uses. |

## Blocked to scripts

| Source | What it would give | Status |
| --- | --- | --- |
| NSW legislation site | Each council's land use table: which uses are permitted in which zone | Bot protection returns 403 to GitHub's servers. The original ("as made") PDF of each plan can be read one at a time by hand. It does not include later amendments. |
| Valuer General bulk land values | Land value per property | Bot protection returns 403. Files can be downloaded in a browser and added to the repository. |
| Planning Portal open data catalogue | Bulk downloads | Returns an empty holding response to scripts. |

## Checked against known answers

- Lot 28 Section 2 DP977031 (Moss Vale Golf Club): 2.29 ha by hand, 2.29 ha
  from the title service after correcting its map-projection area.
- The title service's `Shape__Area` is in projected square metres. Multiply
  by cos² of the latitude to get true area (0.678 at Moss Vale).
