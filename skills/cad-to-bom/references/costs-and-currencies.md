# Costs and currencies

## Bought parts

Cost = packs needed × pack price. A quantity with a unit (`"2 m"`) counts as one listing unless the part sets
`buy = n`. The listing marked "use for cost" on the page is used; otherwise the cheapest usable listing.
Listings that need review are left out until approved.

## Printed parts

Cost = mesh volume × density × `printing.fill` × `printing.price_per_kg`. An estimate; say so.

## Currencies

Prices are stored in the currency they were listed in and converted when shown, marked `≈`. Rates are the
ECB's daily reference rates (frankfurter.app), cached for 12 hours in `.cad-to-bom/`. Pin rates, or work
offline, with `[fx] rates = { CAD = 1.40 }` (per USD), or pass `--offline`.

## Reporting

```bash
cad-to-bom summary --currency CAD
```

prints totals per section: everything, spent (*ordered* plus *have*), still to buy, and how many parts have no
price. Report those numbers, and name the unpriced parts, since the total leaves them out.
