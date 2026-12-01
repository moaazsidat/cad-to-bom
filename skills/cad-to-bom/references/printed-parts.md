# Printed parts

`[[printed]]` lists the meshes a CAD project exports. The page rescans them on every load, so a fresh export
shows up on reload; nothing needs re-running.

```toml
[[printed]]
section = "frame"
paths = ["STL/*.stl", "3MF/*.3mf"]    # globs, relative to bom.toml
material = "PETG"
qty = { bracket = 4 }                 # by file stem; or name the file bracket_x4.stl
```

- Each file is one part, named from its file name. `_x<n>` at the end of the stem sets the count.
- cad-to-bom measures each mesh: bounding box, volume, and from them an estimated weight
  (volume × density × `printing.fill`) and cost (weight × `printing.price_per_kg`). These are estimates; say so.
- STL (binary or ASCII) and 3MF are read. Other formats aren't; export one of those.

## From text-to-cad

Export the printed parts from the models, one at a time or all through the project's `exports.py`:

```bash
cad model export <model id> STL/bracket.stl
```

Then point `[[printed]]` at the folder. When the model changes, export again; the BOM follows.

## Checking

`cad-to-bom list` shows each printed part with its size and grams. `cad-to-bom doctor -c <dir>` reports
globs that match nothing and meshes that couldn't be measured.
