# NSW site screen

A systematic screen for land that could take a small seniors community
(30 to 60 homes) in New South Wales, as either a land lease community or
seniors housing.

It works in two layers.

1. **Rules map (statewide).** For every council: which zones allow caravan
   parks (the land lease route) and which allow seniors housing, and how many
   hectares of each exist. This says where the product is legal at all.
2. **Lot screen (one region at a time).** Every lot in a region is tested
   against the site criteria: permitted use, size, mapped flood, bushfire and
   environmental constraints, town services, and land value against the land
   budget per home. Survivors are scored and ranked.

## Status

Early build.

- **Working:** the connection to the state planning layers and title
  boundaries, tested from GitHub's servers. See `docs/data-sources.md`.
- **Working:** `screen/zone_inventory.py` measures the hectares of each
  candidate zone in every council and writes `data/zone_inventory.csv`.
- **Working, first tranche:** `screen/rules.py` joins the inventory to the
  land use readings in `rules/` and writes `data/rules_map.csv` (by zone) and
  `data/rules_summary.csv` (by council) for 45 priority councils. The readings
  come from each plan's original text, so see `rules/README.md` for limits.
- **Working, four councils:** `screen/lot_screen.py` finds lots with a hectare
  or more in a permitted zone and measures mapped bushfire, biodiversity and
  heritage land on each. Results are in `data/sites/` for Central Coast,
  Mid-Coast, Port Macquarie-Hastings and Coffs Harbour.
- **Working:** the app in `app/`, a web page with a Sites view (filter,
  shortlist, satellite links) and a Councils view (map and table of the rules).
  `python app/build.py` assembles its data from `data/`.
- **Working:** `screen/aerials.py` fetches the state aerial photo of each
  candidate lot with its boundary drawn on, counts the street addresses inside
  and looks up named buildings, so lots already in use can be set aside.
  Verdicts from viewing the photos are in `config/reviews.json`, and the top
  ten are shown first in the app.
- **Known gap:** the state flood layer holds nothing for these four councils,
  so flood is not assessed. Each council's own flood map is needed.

## Running it

Everything runs on GitHub's servers through the jobs in
`.github/workflows/`. Each job saves its output back to this repository.
To run one by hand, open the Actions tab, pick the job and press
"Run workflow".

## What the screen cannot do

- **Ownership.** It cannot say who owns a lot or whether they would sell.
  That takes a title search on each shortlisted lot.
- **Current use.** It cannot see that a lot is a golf fairway or has a house
  on it. Each shortlisted lot needs a look at a satellite photo.
- **Sewer capacity.** Whether a town's sewage plant has room is researched by
  hand and confirmed with the council.

## Layout

| Path | What it holds |
| --- | --- |
| `screen/` | The screen itself |
| `rules/` | Land use readings for each council plan |
| `config/` | Settings, including the priority council list |
| `tests/` | Checks on the arithmetic |
| `docs/` | Notes on data sources |
| `app/` | The web app and the script that assembles its data |
| `probe/` | Connectivity and data-shape checks against the live services |
| `data/` | Outputs written by the jobs |
| `.github/workflows/` | Jobs that run on GitHub's servers |
