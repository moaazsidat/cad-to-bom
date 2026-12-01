---
name: cad-to-bom
description: Build and maintain a bill of materials, build checklist and cost tracker for a hardware project with the cad-to-bom CLI. Use when the user asks for a BOM or parts list, wants parts found on Amazon, AliExpress or another shop, wants listings or substitutes checked against specs, wants 3D printed parts (STL/3MF exports) costed, or asks what is left to buy and what it costs.
---

# cad-to-bom

cad-to-bom turns a CAD project into a parts list: off-the-shelf parts from `bom.toml`, printed parts from the STL/3MF files the CAD exports, shop listings with spec checks, and costs in any currency. The person reviews it in a local page (`cad-to-bom serve`).

## Setup

Check that `cad-to-bom --help` runs. If it doesn't, ask the person to install it: `curl -fsSL https://cadtobom.dev/install.sh | sh` (Windows: `irm https://cadtobom.dev/install.ps1 | iex`), or `uv tool install cad-to-bom`.

## Files

- `bom.toml`: what the design needs. You may write and edit it. Its format is in the project README (https://github.com/moaazsidat/cad-to-bom#bomtoml).
- `bom-state.json`: status, notes, listings and verdicts. Never edit it by hand; use the CLI.
- `.cad-to-bom/`: cache. Ignore it.

## Starting a project

- No `bom.toml` yet: `cad-to-bom init <dir>`, then fill in `[[sections]]`, `[[parts]]` and `[[printed]]`.
- A markdown BOM exists: `cad-to-bom import-md BOM.md >> bom.toml` appends its tables as `[[parts]]` (it prints TOML to stdout).
- Give every part with a size or rating a `specs` table (for example `{ bore_mm = 8, od_mm = 22, seal = "2RS" }`). Spec checks only work where specs exist.
- Point `[[printed]]` at the CAD's export folders with globs. Name a file `part_x4.stl` to print four.

## Finding listings

1. `cad-to-bom list --listings --json` gives every item: id, status, listings, verdicts and spec diffs. `cad-to-bom list --missing` lists parts with no listing.
2. `cad-to-bom search --market <market>` prints a search link for each part with no listing. Open it in the browser.
3. Record each listing you choose:

   ```bash
   cad-to-bom link <id> <market> <url> --price <p> --pack <n> --spec key=value ...
   ```

   - Pass `--alt` for anything that isn't exactly the specified part.
   - Only record specs the listing states. Leave out what it doesn't say; the gap is flagged for the person.
   - The price is in the market's currency unless you pass `--currency`.

## Rules

- Never approve your own alternatives. Leave `cad-to-bom verify <id> <listing> approved` to the person unless they ask you to.
- Reject clear mismatches with a reason: `cad-to-bom verify <id> <listing> rejected --reason "..."`.
- Set status only when the person says so: `cad-to-bom status ordered|have <ids...>`.
- cad-to-bom does not scrape shops. Don't invent prices; read them off the listing.

## Reporting

`cad-to-bom summary --currency <CUR>` gives totals per section. Tell the person what is left to buy, what needs their review, and which parts still have no price. Suggest `cad-to-bom serve -c <dir> --open` to review in the page.
