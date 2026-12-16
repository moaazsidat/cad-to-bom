# Spec: SolidCraft as a CAD source

Status: draft, 2026-12-16. Nothing here is built yet.

[SolidCraft](https://github.com/tangency-labs/solidcraft) is open-source parametric CAD (Rust, MIT or Apache-2.0)
with a desktop app, a web app, a headless CLI, a Python client and an MCP server. It is the first CAD tool besides
build123d/text-to-cad that cad-to-bom should read. This spec covers what it gives us, what we build, and what we
leave to a later step. A last section sketches the general "CAD source" shape so FreeCAD and others can follow.

## What SolidCraft already has

Checked against `solidcraft` 0.66.0 from PyPI on Linux. `solidcraft-cli` (a 157 MB binary, downloaded once into
`~/.cache/solidcraft/cli/<version>/` by the `solidcraft` wheel) runs any of its 1,172 commands on a saved design
with no window:

```sh
echo '{"commands":[{"command":"assembly.bom","params":{}}]}' > bom.json
solidcraft-cli run bom.json --in design.sc --results --json-out out.json --quiet
```

| Need | SolidCraft | Verified |
| --- | --- | --- |
| Bill of materials | `assembly.bom`: rows with `item`, `part_number`, `description`, `revision`, `count`, `material`, `finish`, `bom_type`, `definition`, free `properties`. `levels` flat/top/all, grouping by part number. | Yes, from a saved `.sc` |
| Bought vs made | `bom_type`: `normal`, `purchased`, `phantom` (a group), `reference` (not counted), `inseparable` (welded, glued) | Yes |
| Standard hardware | `parts.insert` (ISO/DIN/GOST/inch screws, nuts, washers, pins, bearings) names parts `ISO 4762 M3x8`, `608`, with a description | Yes, but they come out `normal`, not `purchased` |
| Part metadata | `component.metadata.set`: part number, description, revision, material, finish, `bom_type`, free text properties, and other tools' data under a reverse-DNS key | Read: yes. Write: not tried |
| Printed parts | `file.export_stl` / `file.export_3mf` take `bodies` and `lay_on_print_faces`; `component.properties` lists each component's bodies | Bodies: yes. Export per part: not tried |
| Assembly steps | `explode.create` saves named exploded views; `explode.list` gives each view's name and `[[occurrence, [x, y, z]]]` moves | Yes, round-trips through a saved `.sc` |
| Drawings | `drawing.view.base` takes `exploded` (a named exploded view), `source.occurrences` (a subset), `hide`, `reference_style`; `drawing.export` writes SVG, PNG, PDF or DXF. Balloons exist; auto balloons are planned upstream | Not tried |

The `.sc` file is a zip with `document.json` in it; a design can also be saved as plain `.json`. We never parse
either: the CLI is the stable interface.

## What we build

### 1. `cad-to-bom import solidcraft <design.sc>`

Reads the design's BOM through `solidcraft-cli` and writes it into `bom.toml`. cad-to-bom stays free of
dependencies: it finds `solidcraft-cli` (on `PATH`, in `~/.cache/solidcraft/cli/*/`, or `CAD_TO_BOM_SOLIDCRAFT`),
or runs `uvx solidcraft` to fetch it, and says which when it can't.

Mapping, one `assembly.bom {levels: "flat"}` row to one part:

| SolidCraft | bom.toml |
| --- | --- |
| `part_number`, else `definition` | `id` (slugged); also kept as `source = "solidcraft:<part number or definition>"` |
| `description`, else `definition` | `name` |
| `count` | `qty` |
| `material`, `finish` | `specs` (material, finish) |
| `bom_type = purchased`, a standard part (part number from `parts.insert`: `ISO`, `DIN`, `GOST`, `ASME`, a bearing designation), or a virtual component | a bought part, in a section by kind (fasteners, bearings, electronics, other) |
| `bom_type = normal` with bodies and a plastic material (PLA, PETG, ABS, ASA, TPU, PA, PC) | a `[[printed]]` part |
| any other `normal` part | a bought part in a "Made" section, flagged for review (machined, sheet metal, cut) |
| `phantom`, `reference` | nothing (SolidCraft already counts through them or leaves them out) |

Re-running the import updates names and quantities in place, keyed by `source`. It never touches listings,
prices or status. A part gone from the design is flagged as removed, not deleted, so the person decides.
`--dry-run` prints the diff.

### 2. Printed parts from the same design

For each printed part, `file.export_stl {path, bodies, lay_on_print_faces: true}` into `STL/<id>.stl`, then the
existing mesh measurement takes over (volume, grams, cost). One CLI run exports all of them.

### 3. Assembly guides from exploded views

The person (or an agent over SolidCraft's MCP) authors the steps in SolidCraft itself: one exploded view per step,
named `Step N: <title>`, moving only the parts that step adds, along the way they go on. `explode.list` gives us
exactly what `cad_to_bom.assembly_guide` needs: each step's parts and their `move` vectors. Item letters come from
BOM order; `bom` ids come from step 1.

Two ways to draw them, to decide with a spike:

- **A. SolidCraft draws.** One sheet per step: `drawing.view.base {exploded: "Step N…", source: {occurrences:
  [everything up to step N]}}`, then `drawing.export` to SVG. Native, matches what the person sees in SolidCraft.
  Missing: our dashed insertion lines, grey for parts already fitted (maybe `reference_style`), our balloons.
- **B. We draw.** Export a STEP assembly (`file.export_step {structure: "products"}`), load it with build123d,
  and run `cad_to_bom.assembly_guide` with the moves from `explode.list`. Identical look to today's guides, but it
  needs build123d where it runs, and STEP product names must map back to occurrences.

Either way the output is the same `guide/` folder, so the Assemble tab, `collect`, `step` and `guide-pdf` work
unchanged.

### 4. Skill

A `references/solidcraft.md`: when a project has a `.sc` design, import from it rather than reading STLs, set
`bom_type` and part numbers in SolidCraft (`component.metadata.set`) instead of overriding in `bom.toml`, and the
exploded-view convention for steps.

## Order

1. Import (1) and printed parts (2): small, testable against a fixture `.sc`, no drawing questions. Tests skip
   when `solidcraft-cli` isn't available.
2. Spike A vs B on a three-step fixture, then build (3).
3. Optional: write listings back. Store cad-to-bom's chosen listing and price on the component under a
   `dev.cadtobom.*` property, so the design file carries its sourcing. Only if the person wants it.

## Open questions

- Standard parts come out `normal`. Is a part-number prefix rule good enough, or should we ask SolidCraft upstream
  to mark `parts.insert` parts `purchased`?
- Steps as exploded views is our convention, not SolidCraft's. Worth proposing upstream (an "assembly steps"
  feature), the way `cad.assembly_guide` went to text-to-cad?
- `solidcraft-cli` is 157 MB per version. Fine to fetch on first import, or require it installed?
- The CLI's JSON shapes may change between versions; pin a tested range and say so when outside it.

## Other CAD tools, the same shape

Each source answers the same three questions, so `import <tool>` stays one command:

| Source | BOM rows | Printed meshes | Steps |
| --- | --- | --- | --- |
| build123d / text-to-cad (today) | written by hand or by the agent | STL exports | `cad_to_bom.assembly_guide` in Python |
| SolidCraft | `assembly.bom` | `file.export_stl` per body | named exploded views |
| FreeCAD | Assembly workbench BOM (spreadsheet/CSV), via `freecadcmd` | Mesh export per body | its exploded views |
| OpenSCAD | none: modules tagged with `echo` lines, by convention | `openscad -o` per part | none |
| KiCad (electronics) | `kicad-cli sch export bom` | none | none |

The code shape: `src/cad_to_bom/sources/<tool>.py`, each with `available()`, `bom_rows(path)`,
`export_printed(path, ids, out)` and optionally `steps(path)`, all standard library and subprocess.
