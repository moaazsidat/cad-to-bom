# Assembly guides

Read this when the person wants build instructions: an IKEA- or LEGO-style guide that goes from the CAD to a
kit of parts to steps.

## How it fits together

1. **The drawings come from the CAD.** `assembly_guide` (in cad-to-bom, and proposed to text-to-cad as
   `cad.assembly_guide`) projects each step from the
   assembly's own parts: the parts fitted so far in grey, the parts the step adds in black and pulled back
   along the way they go on, a dashed line to where each lands, and a lettered balloon per kind of part. It
   writes a `guide/` folder: `step-NN.svg`, `item-*.svg` (and a 1:1 side view of each part marked
   `true_size`, for screws), and `guide.json`.
2. **The kit comes from the BOM.** Give each item the BOM id of the part it is (`bom=` in the guide script,
   ids from `cad-to-bom list --json`), so the kit shows what has been ordered and received. Items with no BOM
   id (a printed spacer, a shim) are listed as "other parts". Tools and supplies go in `bom.toml`:

   ```toml
   [[tools]]
   name = "2.5 mm hex key"
   notes = "M3 screws"
   ```
3. **The person builds from the page.** `cad-to-bom serve`, then the Assemble tab (`/assemble`): the kit to
   collect first, then a step at a time. `cad-to-bom guide-pdf` prints the same booklet to PDF.

`guide = "<folder>"` in `bom.toml` points at a guide anywhere else; `guide/` beside `bom.toml` is the default.

For a SolidCraft design, step 1 is `cad-to-bom guide solidcraft design.sc` instead of a script: see
[SolidCraft](solidcraft.md). The rest is the same.

## Writing a guide script

Beside the assembly, `<name>_guide.py`:

```python
try:  # text-to-cad's, where it has it; cad-to-bom carries the same module
    from cad.assembly_guide import Guide, assembly_guide
except ImportError:
    from cad_to_bom.assembly_guide import Guide, assembly_guide
from bracket import base_plate, bracket, screws

@assembly_guide(out="../guide")
def bracket_guide():
    g = Guide("Bracket", base=[base_plate()])
    s = g.step("Fit the bracket to the base plate", note="Screws finger-tight first.")
    s.add(bracket(), item="A", name="bracket", bom="printed-printed-bracket", move=(0, 0, 40))
    s.add(screws(), item="B", name="M4x10 socket head screw", bom="frame-bought-m4x10-shcs",
          move=(0, 0, 25), true_size=True)
    return g

if __name__ == "__main__":
    bracket_guide()
```

Run it where the model runs (it needs build123d). cad-to-bom must be importable there for the fallback:
`uv run --with cad-to-bom python <name>_guide.py`, or `pip install cad-to-bom` in that environment.

- Take the parts from the model, placed where they end up; `move` is where the step draws them, so it is the
  way the part goes on, reversed. Screws move along their own axis.
- One letter per kind of part, reused in later steps; a guide's letters are its parts list.
- A step fits a handful of parts that go on together. Six to ten items is a crowded step: split it.
- `view=` turns the camera (`iso`, `iso-left`, `iso-right`, `iso-back`, or an orthographic view) so the parts
  being fitted face the reader. `base=[...]` starts a sub-assembly on its own.
- Run the script with the CAD's Python, then look at every `step-NN.svg` before showing the person: a balloon
  on the wrong part, a part moved through another, or a step framed on empty space is yours to fix.

## Commands

| Command | Does |
| --- | --- |
| `cad-to-bom assemble` | The kit with what is collected and each bought part's status, the steps, and problems (a BOM id that matches no part). `--json` for the page's data. `--reset` unticks everything (only when the person asks). |
| `cad-to-bom collect A B "2.5 mm hex key"` | Marks kit lines collected, by letter, BOM id or tool name. `--undo`, `--all`. |
| `cad-to-bom step 3` | Marks a step done. `--undo`. |
| `cad-to-bom guide-pdf [-o out.pdf]` | The booklet as a PDF (prints with Chrome, Chromium or Edge). |

Collected and done are the person's, like status: set them only when they say so.
