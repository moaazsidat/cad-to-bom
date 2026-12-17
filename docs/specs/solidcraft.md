# Spec: SolidCraft as a CAD source

Status: built (unreleased): `import solidcraft` and `guide solidcraft`, with `examples/solidcraft/spool-holder`. Written
2026-12-16; where the build differs from this draft, the code and the skill's `references/solidcraft.md` win.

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

The output is the same `guide/` folder `cad_to_bom.assembly_guide` writes (`step-NN.svg`, `item-*.svg`,
`item-*-1to1.svg`, `guide.json`), so the Assemble tab, `collect`, `step` and `guide-pdf` don't change. Only how
the folder gets written is new: `cad-to-bom guide solidcraft design.sc`.

Tried on a three-part fixture with `solidcraft-cli` 0.66.0; what is marked *tried* below ran.

![A step drawn by SolidCraft and finished by cad-to-bom](solidcraft-step-mock.png)

*The mock: SolidCraft drew the exploded view with hidden lines removed; cad-to-bom cropped it, greyed the screw
fitted in step 1, and added the dashed line and the letter from SolidCraft's own projection.*

#### Authoring: one exploded view per step

The person (or an agent over SolidCraft's MCP) builds the assembly as usual, then adds one exploded view per
step in SolidCraft (Solid › Assemble › Exploded View, or `explode.create`):

- **Name** `Step N: <title>`, optionally `Step N: <title> | <note>`. Views not named `Step …` are ignored, so
  the person's other exploded views stay theirs.
- **Moves** are the parts this step adds, each moved back along the way it goes on: `translate` is from where
  it ends up to where the drawing shows it, the same as `move` in `cad_to_bom.assembly_guide`. A part added in
  place gets a zero move.
- **Context** is implied. Step N shows every part added in steps 1 to N, plus the **base**: the parts no step
  adds (the frame the build starts from). Parts added after step N are hidden.
- **View direction** defaults to isometric. `Step 3: Fit the motor [iso_back_left]` picks another, from
  SolidCraft's named directions.

`explode.list` (*tried*) returns each view's name and `[[occurrence, [x, y, z]]]` moves, and the views save
with the `.sc` file. That gives each step's parts and moves. `component.list` (*tried*) gives the tree, so we
can work out the base.

#### Items, letters and the kit

- Parts are grouped into items by `part_number`, as `assembly.bom` groups them. So the four `ISO 4762 M3x8`
  screws in a step are one item, "4×".
- Letters are given in order of first appearance: A, B, …, Z, AA. They are ours, not SolidCraft's balloon
  numbers (see below).
- Each item's `bom` id is the part id `import solidcraft` gave it, so the kit shows what has been ordered and
  received, exactly as now.

#### Drawing a step

One headless run per guide builds a throwaway drawing; nothing is saved to the person's file. For each step:

1. **Grey context** (*tried*): `occurrence.bom_type {occurrence, bom_type: "reference"}` on every part fitted in
   an earlier step. SolidCraft draws reference parts in 0.25 mm lines and everything else at 0.35 mm or more,
   so the earlier parts are the 0.25 mm paths. Because the run never saves, the design's real BOM types are
   untouched.
2. **The view** (*tried*): a sheet with `drawing.view.base {view, exploded: "Step N: …", source: {occurrences:
   [base + steps 1..N]}, reference_style: "visible", reference_shown_percent: 100}`. SolidCraft does the
   hidden-line removal through the exploded positions: new parts hide what's behind them, as in the mock.
3. **Export** (*tried*): `drawing.export {sheet, format: "svg"}`, one SVG per step.
4. **Projection** (*tried*): `drawing.view.inspect` gives the view's axes (`direction.x`, `direction.y`,
   `origin`), scale, centre on the sheet (`place.at`) and model extents. A model point `p` lands on the sheet
   at `at + scale × (p·x − u₀, −(p·y − v₀))`, where `(u₀, v₀)` is the middle of the extents. This was checked
   against a balloon SolidCraft placed itself. It needs the view's id, and a run can't pass one step's reply
   to the next. So a first run builds and saves a scratch copy, and a second run inspects it and exports.
5. **Finishing, in cad-to-bom, standard library only:**
   - Crop to the view's `boundary_mm` plus a margin, dropping the sheet frame.
   - Recolour the 0.25 mm paths grey.
   - For each moved part, draw a dashed line from its drawn position to where it lands. Both points come from
     the projection: the part's centre (`occurrence.properties`' centre of mass) with and without its move.
   - Add one lettered balloon per item, placed by the same free-spot search `cad_to_bom.assembly_guide` uses.

This route needs no build123d, so guides from SolidCraft work wherever its CLI does.

#### Item icons and 1:1 fasteners

- **Icon:** one more sheet per item, `drawing.view.base {view: "iso", source: {occurrences: [[one of them]]}}`,
  cropped.
- **1:1 side view:** for items marked true size, a `front` view at `scale: "1:1"`. The SVG is in sheet
  millimetres, so cropping it keeps it at true size. Screws, bolts and pins from SolidCraft's catalogue are
  marked true size automatically: their part number carries the length (`ISO 4762 M3x8`), and `length_mm`
  comes from that.

#### Why not SolidCraft's own balloons

`drawing.balloon.add` works on exploded views (*tried*), but its numbers come from the sheet's parts list. A
part marked reference for the grey drops out of that list, so its numbers change from step to step, and a
balloon on it goes blank. Our letters stay the same across the whole guide and match the kit. SolidCraft's
balloons are the better choice for a parts-list drawing, not for a build guide.

#### Fallback: we draw

`file.export_step {structure: "products"}`, then build123d and `cad_to_bom.assembly_guide` with the same
steps, letters and moves. That's the same look as build123d guides, but it needs build123d and a mapping from
STEP products back to occurrences. Keep it for when SolidCraft's drawing falls short (very large assemblies,
or a view it can't draw).

#### Cost

A drawing run evaluates the design once and draws each sheet. On the fixture, two runs took a few seconds.
For the winder tensioner, about 40 parts and 11 steps, expect well under a minute. The output only changes
when the design does, so `guide solidcraft` can skip a run when the `.sc` file's hash matches the one stored
in `guide.json`.

#### What can go wrong

- **Reference-line width:** it's SolidCraft's choice, not a promise. If a version changes it, the grey breaks
  but the drawing is still right. Pin a tested version range, and check the width on a fixture in the tests.
- **Parts that never move,** such as a part added in place under another one, are only told apart by being
  black. A zero move gets no dashed line, the same as now.
- **Subassemblies built on their own** (`base=` in `cad_to_bom.assembly_guide`) have no equivalent yet.
  Possible later: a `Step N: … [new base]` marker that starts the context again from that step's parts.
- **The 157 MB CLI:** downloaded on first use.

### 4. Skill

A `references/solidcraft.md`: when a project has a `.sc` design, import from it rather than reading STLs, set
`bom_type` and part numbers in SolidCraft (`component.metadata.set`) instead of overriding in `bom.toml`, and the
exploded-view convention for steps.

## Order

1. Import (1) and printed parts (2): small, testable against a fixture `.sc`, no drawing questions. Tests skip
   when `solidcraft-cli` isn't available.
2. Guides (3): two headless runs per guide, SolidCraft drawing, cad-to-bom finishing. Fixture tests for the
   projection, the grey and the steps' contents.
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
