# Land use rules

`land_use_asmade.tsv` records, for each priority council's local plan, whether
caravan parks and seniors housing are permitted in each candidate zone.

## How it was read

Each plan's original ("as made") PDF on the NSW legislation site was read once
on 18 December 2026, and the land use table was reduced to five flags per
zone. The reading was done by an AI model, one pass per plan.

## Limits

- **Original text only.** Amendments made after the plan commenced are not
  included. A zone marked permitted may since have been closed, and the
  reverse. Check the current plan before relying on any row.
- **One pass, partly double-checked.** Eight plans were read a second time
  with a differently worded question about their residential, village or
  rural zones: Wingecarribee, Shoalhaven, Port Macquarie-Hastings, Coffs
  Harbour, Central Coast, Hawkesbury, Great Lakes and Lithgow. Every checked
  zone agreed with the first reading. The other 38 plans have one reading.
- **Not read.** Cessnock (2011-702) and Shellharbour (2013-141) could not be
  opened. Five very small plans were skipped: Manly 2013, Tweed City Centre
  2012, Shoalhaven (Jerberra Estate) 2014, Sutherland Shire 2006 and Yass
  Valley (Parkwood) 2020.
- **State policy is separate.** The table reflects the council plan only.
  State policy can permit seniors housing where the council plan does not, and
  it excludes some land from manufactured home estates even where caravan
  parks are permitted (flood land, some water catchment land, rural land not
  next to urban land).
