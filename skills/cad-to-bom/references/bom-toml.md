# bom.toml

What the design needs. Paths in it are relative to the file. `cad-to-bom init <dir>` writes a starter.

```toml
title = "My robot"
currency = "USD"                                  # the currency costs are shown in
markets = ["amazon.com", "amazon.ca", "aliexpress"]

[[sections]]
id = "drive"
title = "Drive"

[[parts]]
section = "drive"
qty = 2                                           # a number, or text: "1 m", "~60", "4 + 2", "375 g"
# buy = 1                                         # how many listings to buy, when qty doesn't say
name = "608-2RS bearing"
search = "608 2RS bearing"                        # optional; the default is name
notes = "lead screw ends"
specs = { bore_mm = 8, od_mm = 22, width_mm = 7, seal = "2RS" }
# id = "drive-bearing"                            # pin the id, so a rename keeps the part's history

# One purchase that supplies several parts (an assortment, a kit): list each part, and point it at the kit.
[[parts]]
id = "pinch-spring"
name = "Pinch spring"
kit = "springs"
specs = { wire_mm = 0.6, od_mm = 5.5 }

[[kits]]
id = "springs"
name = "Extension spring assortment"
search = "extension spring assortment"            # optional; the default is name
order = "kit"                                     # or "each": buy every part on its own

[[printed]]
section = "drive"
paths = ["STL/*.stl", "3MF/*.3mf"]                # globs, relative to bom.toml
material = "PETG"
qty = { motor_mount = 2 }                         # or name a file part_x2.stl

[printing]
price_per_kg = { PLA = 20, PETG = 22 }            # or a single number
currency = "USD"                                  # defaults to the project currency
fill = 0.6                                        # printed mass as a fraction of a solid part
density = { PETG = 1.27 }                         # g/cm³; common materials are built in

[fx]
rates = { CAD = 1.40, GBP = 0.79 }                # optional: pin rates per USD, or work offline
```

## Writing it well

- One `[[sections]]` per subassembly the person would build or order together.
- **Give every part with a size or rating `specs`.** Spec checks only exist where specs do. Use the units in
  the key (`length_mm`, `voltage_v`, `power_w`) and plain values (`8`, not `"8 mm"`). Use the same keys a
  listing would state, so they compare.
- A quantity with a unit (`"2 m"`, `"375 g"`) counts as one listing. Set `buy = n` when that's wrong.
- **One thing bought for several parts** (a spring assortment, a screw kit): keep a `[[parts]]` entry for each
  part the build uses, with its own specs, and add `kit = "<id>"` pointing at one `[[kits]]` entry. The kit is
  bought once: record listings on the kit (`cad-to-bom link <kit id> ...`, or on any of its parts, which go to the
  kit). Its price counts once and its status is the status of all its parts. Spec checks compare the kit's
  listings with the kit's own `specs`, not the parts'. `cad-to-bom kit <id> --order each` buys the parts one by
  one instead (each gets its own listings and status); `--order kit` goes back. `cad-to-bom kit` lists them.
- From a markdown BOM: `cad-to-bom import-md BOM.md` prints `[[parts]]` TOML for every table with Qty and
  Part columns. Append it (`>> bom.toml`), then add sections and specs.
- Renaming a part changes its id. Set `id = "..."` to the old id (from `list --json`) to keep its listings.

## Markets

Built in: `amazon.com`, `.ca`, `.co.uk`, `.de`, `.fr`, `.it`, `.es`, `.nl`, `.se`, `.pl`, `.co.jp`, `.com.au`, `.in`,
`.com.mx`, `.com.br`, `.sg`, `.ae`, `aliexpress`, `mcmaster` (McMaster-Carr), `digikey` and `mouser` (all three USD). Add or
override any; shops you add share one "Other" column on the page:

```toml
markets = [
  "amazon.co.uk",
  { id = "aliexpress", currency = "EUR" },        # the currency the person's AliExpress shows
  { id = "lcsc", name = "LCSC", currency = "USD", search = "https://www.lcsc.com/search?q={q}" },
]
```

Pick the markets the person actually buys from: their country's Amazon, plus AliExpress for cheap parts and `mcmaster` for
hardware with exact specs (bearings, fasteners, shafting, springs), `digikey` or `mouser` for electronics. `search` takes `{q}` (form-encoded) or `{q_path}`
(for a URL path).
