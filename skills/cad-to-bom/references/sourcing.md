# Sourcing

cad-to-bom does not scrape shops. You find listings in the browser and record them with the CLI.

## The loop

1. `cad-to-bom list --missing` lists bought parts with no listing. `cad-to-bom list --listings --json` gives
   everything: ids, quantities, specs, listings, verdicts and spec diffs.
2. `cad-to-bom search [ids...] --market <market>` prints the shop's search URL for each part. Open it.
3. Pick a listing that matches the part's `specs`. Prefer, in order: an exact match, a pack size close to the
   quantity, a seller the person can actually buy from (their country's store), then price.
4. Record it:

   ```bash
   cad-to-bom link <id> <market> <url> --price 9.99 --pack 10 \
       --title "608-2RS bearings, 10 pcs" --spec bore_mm=8 --spec od_mm=22 --spec width_mm=7 --spec seal=2RS
   ```

## What to record

- `--price`: the listing's price for the whole listing, in the market's currency (or pass `--currency`).
  If the page shows a range for variants, record the cheapest and pass `--from-price`.
- `--pack`: units in the listing. Cost works in whole packs: 4 screws from a 100-pack costs the pack.
- `--spec key=value`: only what the listing states, with the part's keys. Leave out what it doesn't say.
- `--alt`: anything that isn't exactly the specified part, even if you think it fits. Each market holds one
  original and any number of alternatives.
- `--note`: anything the person should know (shipping time, a minimum order, a variant to pick).
- `--listing-id l3`: replace that listing instead of adding a new one, for a price change or a better URL.

Changing a listing's URL or specs resets its verdict to unverified, so the person sees it again.

## Many parts

Work section by section, and report as you go. If a part has no sensible listing in a market, skip it there
and say so. Don't fill gaps with poor matches; an empty slot is more useful than a wrong one.
