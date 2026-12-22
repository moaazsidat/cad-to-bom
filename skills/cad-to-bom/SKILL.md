---
name: cad-to-bom
description: Builds and keeps a bill of materials, build checklist and cost tracker for a hardware project with the cad-to-bom CLI - bought parts with shop listings (Amazon, AliExpress, McMaster-Carr, DigiKey, Mouser, any shop), 3D printed parts from STL/3MF exports, spec checks on substitutes, costs in any currency. Use when the person wants a BOM or parts list, wants parts found or priced, wants a listing or substitute checked against specs, or asks what is left to buy and what it costs. Designing the part itself is text-to-cad's cad skill.
license: MIT
metadata:
  repository: moaazsidat/cad-to-bom
---

# cad-to-bom

Turn a CAD project into a parts list the person can buy from: off-the-shelf parts from `bom.toml`, printed
parts from the meshes the CAD exports, listings found in shops and checked against each part's specs, and
costs. The person reviews it all in a local page. You propose; they approve.

## Start with the task

| Task | Start with | Reference |
| --- | --- | --- |
| Start a BOM for a project | `cad-to-bom init <dir>`, or `cad-to-bom import-md BOM.md` | [bom.toml](references/bom-toml.md) |
| Add printed parts | `[[printed]]` globs over the CAD's STL/3MF exports | [Printed parts](references/printed-parts.md) |
| Find and record listings | `cad-to-bom search`, then `cad-to-bom link` | [Sourcing](references/sourcing.md) |
| Several parts from one kit or assortment | `kit = "<id>"` on each part, a `[[kits]]` entry; `cad-to-bom kit` | [bom.toml](references/bom-toml.md) |
| Check a substitute or a listing's specs | `cad-to-bom list --listings --json` | [Specs and review](references/specs-and-review.md) |
| What's left to buy, and the cost | `cad-to-bom summary --currency <CUR>` | [Costs and currencies](references/costs-and-currencies.md) |
| A SolidCraft design (`.sc`): BOM, printed parts, steps | `cad-to-bom import solidcraft`, `cad-to-bom guide solidcraft` | [SolidCraft](references/solidcraft.md) |
| Assembly guide: kit, steps, PDF | `cad_to_bom.assembly_guide` (build123d) or a SolidCraft design, then `cad-to-bom assemble` | [Assembly](references/assembly.md) |
| Show the person | `cad-to-bom serve -c <dir> --open` | |
| Something is broken | `cad-to-bom doctor -c <dir>` | |

## Setup

Written for `cad-to-bom==0.5.0`. Before first use in a chat, run `cad-to-bom --version`. If it fails, or is
older than 0.2.0, ask the person to run the installer (`curl -fsSL https://cadtobom.dev/install.sh | sh`, on
Windows `irm https://cadtobom.dev/install.ps1 | iex`) or run `uv tool install --upgrade cad-to-bom`. If it is
older than the release this skill was written for, run `cad-to-bom update`.

If cad-to-bom is a major or minor version newer than this skill, tell the person to update the skill:
`cad-to-bom update --skill-only`, or update the cad-to-bom plugin in their agent app
(https://github.com/moaazsidat/cad-to-bom).

## Files

- `bom.toml`: what the design needs. Write and edit it freely.
- `bom-state.json`: status, notes, listings and verdicts. Never edit it by hand; every change goes through
  the CLI (or the page), which keeps ids, verdicts and history consistent.
- `.cad-to-bom/`: cached exchange rates and mesh measurements. Ignore it.

Each part's id comes from its section and name (`drive-bought-608-2rs-bearing`); `list --json` gives them.

## Rules

- **Never approve your own alternatives.** `verify ... approved` is the person's call unless they ask you to
  make it. Reject clear mismatches yourself, always with `--reason`.
- **Only record what a listing states.** Don't infer specs, and never invent a price: read it off the page.
  A gap is flagged for the person, which is the point.
- **Mark substitutes.** Anything that isn't exactly the specified part is `--alt`.
- **Status is the person's.** Set `ordered` or `have`, a kit line collected or a step done, only when they
  say so.
- cad-to-bom does not scrape shops. Finding listings is browser work: yours, or the person's.

## Reporting

End with what changed and what's next: parts still without a listing, listings waiting for the person's
review (with what differs), parts with no price, and the totals from `summary`. Suggest
`cad-to-bom serve -c <dir> --open` for the review.
