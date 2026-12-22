# Changelog

All notable changes to cad-to-bom. Versions follow [semver](https://semver.org); see
[docs/contributing/releases.md](docs/contributing/releases.md).

## Unreleased

## 0.6.0 - 2026-12-21

### Added
- Kits: one purchase that supplies several parts, such as a spring assortment. Each part keeps its own line and
  specs and points at a `[[kits]]` entry with `kit = "<id>"`; the kit's listings, price and status are shared,
  so it's bought once and its price counts once. The Parts page tags each part with its kit and switches it
  between One kit and Each part; `cad-to-bom kit [id] [--order kit|each]` does the same. Assemble names the kit
  each part comes from.

### Changed
- `examples/solidcraft/spool-holder` comes with Amazon and AliExpress listings for its bought parts, so the
  Parts page shows prices and links.

### Fixed
- Assemble: when one bought part supplies different things (a spring assortment for two different springs),
  the kit lists each one by its own name, with the part it comes from, instead of one merged line.

## 0.5.0 - 2026-12-17

### Added
- SolidCraft designs: `cad-to-bom import solidcraft design.sc` reads the design's bill of materials into
  `bom.toml` (catalogue and purchased parts to buy, plastic parts printed, with an STL each), and keeps listings
  when run again. `cad-to-bom guide solidcraft design.sc` draws the assembly guide from exploded views named
  `Step N: title`. Needs `solidcraft-cli`.
- `examples/solidcraft/spool-holder`: a spool holder designed in SolidCraft, with the BOM it imports and a four-step guide.

## 0.4.0 - 2026-12-16

### Added
- Assembly guides: an Assemble tab (`/assemble`) built from a `guide/` folder drawn from the CAD. The kit to
  collect comes first (bought, printed, other parts and `[[tools]]`, each showing whether it has arrived), then
  one step at a time, with each step's parts, letters and 1:1 fasteners. Back and Next move between steps;
  Mark done sits beside Next. Reset progress (on the kit page, or `assemble --reset`) unticks everything. It
  works on phones.
- `cad-to-bom assemble`, `collect`, `step` and `guide-pdf` (the booklet printed to PDF with Chrome, Chromium
  or Edge). `bom.toml` takes `guide = "<folder>"` and `[[tools]]`.
- `cad_to_bom.assembly_guide`: draws the guide's steps from build123d parts, the same module proposed to
  text-to-cad as `cad.assembly_guide`, so a guide doesn't wait on it. Needs build123d where the model runs.

### Fixed
- Parts page: no sideways scroll with many shops. Find buttons in the Other column are badges (the shop's name
  on hover), the section menu is capped in width, and below 1400 px the part panel opens as a sheet.
- Phones: no sideways scrolling when a listing, a long part name or a URL in its notes is wider than the screen;
  listing chips wrap instead.

## 0.3.1 - 2026-12-04

### Added
- DigiKey (`digikey`) and Mouser (`mouser`) as built-in markets, in USD.

### Changed
- Built-in markets get a column each on the page; shops added in `bom.toml` share one "Other" column, where
  each listing and Find button names its shop.
- On phones every listing and Find button shows its shop's badge and name.

## 0.3.0 - 2026-12-02

### Changed
- `bom.toml` with an unknown top-level key (say `[[part]]` for `[[parts]]`) is an error naming the key and its
  likely fix, instead of being silently ignored; so is
  an unknown key in a section, part, listing, `[[printed]]`, `[printing]` or `[fx]`, and a part with no name. Config errors print one line, not a traceback.

## 0.2.1 - 2026-12-02

### Added
- McMaster-Carr as a built-in market: `markets = [..., "mcmaster"]` (USD).
- Market `search` URLs can use `{q_path}`, the query percent-encoded for a URL path, as well as `{q}`.

### Changed
- Page on phones: the title and totals sit on one row, with the filters scrolling on their own row below.
- Find buttons are the same height as listing chips; space above the note on phones; dropdown carets no longer
  overlap their text.

## 0.2.0 - 2026-12-01

### Added
- `cad-to-bom doctor` checks the install, the skill in agent folders and a project; `cad-to-bom update` upgrades
  with uv and refreshes the skill (`--skill-only`).
- Plugin manifests for Claude Code, Codex, Cursor and Gemini; the skill gets `references/`, an OpenAI agent file
  and a versioned Setup block.
- One-line installers at cadtobom.dev (`install.sh`, `install.ps1`).

### Changed
- The page: system font stacks and a four-step type scale, square status checkboxes, a phone layout (part cards,
  bottom-sheet panel), a section dropdown and a one-row header.

## 0.1.2 - 2026-12-01

### Changed
- The note column is back in the table, inline, and autosaves without losing focus.

## 0.1.1 - 2026-12-01

### Fixed
- A quantity with a unit ("375 g", "2 m") is one listing, not that many; `buy = n` sets the listing count.

## 0.1.0 - 2026-12-01

First release: BOM checklist, listings with alternatives and spec checks, currencies, costs, 3D previews.
