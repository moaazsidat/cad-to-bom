# SolidCraft

Read this when the design is a [SolidCraft](https://github.com/tangency-labs/solidcraft) file (`.sc`). Its bill of
materials, printed parts and assembly steps come straight from the design, so don't write `[[parts]]` for it by
hand.

## Needs

`solidcraft-cli`, SolidCraft's headless command line. cad-to-bom looks for it on `PATH`, then in
`~/.cache/solidcraft/cli/`, then for the `solidcraft` client. If it isn't found, tell the person to run
`uv tool install solidcraft` (it downloads the CLI, about 160 MB, on first use). Tested with SolidCraft 0.66.

## The BOM

```bash
cad-to-bom import solidcraft design.sc -c <dir>      # --dry-run prints what it would write
```

This writes a block marked `# >>> solidcraft` into `bom.toml` and an STL for each printed part into
`STL/solidcraft/`. Run it again whenever the design changes. Listings and status are kept, because they live
in `bom-state.json` by id. Don't edit inside the block: change the part in SolidCraft and import again.

How each row of SolidCraft's bill of materials lands:

| In SolidCraft | In cad-to-bom |
| --- | --- |
| A catalogue part (`ISO 4762 M4x16`, a `608` bearing) or `bom_type` purchased | A bought part, in fasteners, bearings or parts. Thread and length go into its specs |
| A part whose material is a plastic (PLA, PETG, ABS, ASA, TPU, nylon...) | A printed part, with its STL laid on its print face |
| Anything else | A bought part in "made", which the command names: ask the person how it gets made |

To change how a part is counted, change it in SolidCraft (`component.metadata.set {component, part_number,
description, material, bom_type}`), not in `bom.toml`. Then find listings as usual
([Sourcing](sourcing.md)).

## The assembly guide

Steps are exploded views in the design, one per step:

- **Name:** `Step N: <title>`, optionally `| <note>` and a view in brackets: `[iso_back_left]`, `[top]`, or
  `[below]` / `[below_left]` for the underside.
- **Moves:** the parts that step adds, each moved back along the way it goes on.
- **Start:** parts no step moves are where the build starts. Step 1 shows them.

An agent can add the steps over SolidCraft's MCP with `explode.create {name, moves: [{occurrence, translate}]}`,
or the person adds them in the window (Solid › Assemble › Exploded View). Then:

```bash
cad-to-bom guide solidcraft design.sc -c <dir>
```

That writes `guide/`. The Assemble tab, `assemble`, `collect`, `step` and `guide-pdf` work as with any guide
([Assembly](assembly.md)). Parts get letters in the order the steps add them, and each links to the BOM part the
import made. Catalogue screws also get an actual-size drawing.
