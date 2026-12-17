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

Early build. The first step is `probe/`, which checks from GitHub's servers
which NSW government data services respond and what they return. Results are
saved in `data/probe/`.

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
| `probe/` | Connectivity and data-shape checks against the live services |
| `data/probe/` | Saved probe responses (written by the workflow) |
| `.github/workflows/` | Jobs that run on GitHub's servers |
