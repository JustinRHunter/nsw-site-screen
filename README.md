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
- **Open:** each council's land use table (which zones permit caravan parks
  and seniors housing). The legislation site blocks scripts, so these have to
  be read one plan at a time.
- **Not started:** the lot screen.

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
| `tests/` | Checks on the arithmetic |
| `docs/` | Notes on data sources |
| `probe/` | Connectivity and data-shape checks against the live services |
| `data/` | Outputs written by the jobs |
| `.github/workflows/` | Jobs that run on GitHub's servers |
