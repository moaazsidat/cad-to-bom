"""SolidCraft as a CAD source: its bill of materials into bom.toml, its printed parts as STLs, and an assembly
guide drawn from its exploded views.

Everything goes through ``solidcraft-cli`` (SolidCraft's headless command line): a JSON command script run on a
saved design, the replies read back as JSON. Nothing here parses a ``.sc`` file. Standard library only.

Steps are exploded views named ``Step N: title``, optionally ``| note`` and ``[view]``: each moves the parts that
step adds, back along the way they go on. SolidCraft draws each step (hidden lines removed, the parts fitted
earlier marked as reference so they come out in thin lines); cad-to-bom crops it, greys the earlier parts and
adds the dashed lines and lettered balloons from the view's own projection.
"""

from __future__ import annotations

import glob
import hashlib
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from .project import slug

TESTED = "0.66"
STEP_RE = re.compile(r"^\s*step\s*(\d+)\s*[:.\-]\s*(.*)$", re.I)
PLASTIC = re.compile(r"\b(PLA\+?|PETG|PET|ABS|ASA|TPU|TPE|PA\d*|PA-?CF|nylon|PC|PP|PEEK|HIPS|PVA|resin|CPE)\b", re.I)
STANDARD = re.compile(r"^(ISO|DIN|EN|GOST|ASME|ANSI|SAE|JIS|BS|USS)\b", re.I)
FASTENER = re.compile(r"screw|bolt|nut|washer|pin|rivet|insert|stud", re.I)
SIZE = re.compile(r"\bM(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+(?:\.\d+)?)")
S3 = 1 / math.sqrt(3)
VIEWS = {"iso", "iso_front_right", "iso_front_left", "iso_back_right", "iso_back_left",
         "front", "back", "top", "bottom", "left", "right"}
INK, GREY = "#111", "#a3a3a3"


class SolidCraftError(RuntimeError):
    pass


# ---- the command line ------------------------------------------------------------------------------------

def find_cli():
    """The command that runs solidcraft-cli, as a list, or None."""
    env = os.environ.get("CAD_TO_BOM_SOLIDCRAFT")
    if env:
        return [env]
    for name in ("solidcraft-cli",):
        p = shutil.which(name)
        if p:
            return [p]
    cache = sorted(glob.glob(os.path.expanduser("~/.cache/solidcraft/cli/*/solidcraft-cli")),
                   key=lambda p: [int(x) if x.isdigit() else 0 for x in pathlib.Path(p).parent.name.split(".")])
    if cache:
        return [cache[-1]]
    p = shutil.which("solidcraft")  # the PyPI client: downloads the CLI on first use and passes arguments on
    if p:
        return [p]
    return None


def need_cli():
    cmd = find_cli()
    if not cmd:
        raise SolidCraftError("solidcraft-cli not found: install SolidCraft's client (pip install solidcraft, or "
                              "uv tool install solidcraft), put solidcraft-cli on PATH, or set CAD_TO_BOM_SOLIDCRAFT")
    return cmd


def run(commands, design=None, save=None, cli=None):
    """Run a command script on a design; the replies, one per command."""
    cli = cli or need_cli()
    with tempfile.TemporaryDirectory(prefix="cad-to-bom-sc-") as tmp:
        script, out = pathlib.Path(tmp) / "script.json", pathlib.Path(tmp) / "out.json"
        script.write_text(json.dumps({"commands": commands}), encoding="utf-8")
        args = cli + ["run", str(script), "--results", "--json-out", str(out), "--quiet"]
        if design:
            args += ["--in", str(design)]
        if save:
            args += ["--save", str(save)]
        p = subprocess.run(args, capture_output=True, text=True)
        res = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else None
        if isinstance(res, dict) and res.get("error"):
            e = res["error"]
            raise SolidCraftError(f"solidcraft-cli: step {e.get('step')} ({e.get('command')}): {e.get('error')}")
        if p.returncode != 0 or res is None:
            raise SolidCraftError(f"solidcraft-cli failed: {(p.stderr or p.stdout).strip()[-600:]}")
        return res


# ---- reading a design ------------------------------------------------------------------------------------

def read(design, cli=None):
    """The design's components, occurrences, bill of materials and exploded views."""
    comps, explode, bom = run([
        {"command": "component.list", "params": {"compact": True, "bodies": True}},
        {"command": "explode.list", "params": {}},
        {"command": "assembly.bom", "params": {}},
    ], design, cli=cli)
    by_id = {c["id"]: c for c in comps["components"]}
    occ = {}
    for c in comps["components"]:
        for o in c.get("occurrences", []):
            occ[o["id"]] = {"id": o["id"], "name": o["name"], "component": c["id"], "parent": o["parent"]}

    def paths(cid):
        if cid == 0 or cid not in by_id:
            return [[]]
        return [p + [o["id"]] for o in by_id[cid].get("occurrences", []) for p in paths(o["parent"])]

    for o in occ.values():
        o["path"] = paths(o["parent"])[0] + [o["id"]]
    row_of = {}
    for r in bom["rows"]:
        for cid in r.get("components", []):
            row_of[cid] = r
    for o in occ.values():
        o["row"] = row_of.get(o["component"])
        o["bodies"] = by_id[o["component"]].get("bodies") or []
    root = by_id.get(0, {}).get("name") or pathlib.Path(design).stem
    return {"title": root, "components": by_id, "occurrences": occ, "rows": bom["rows"],
            "views": explode.get("views", [])}


# ---- parts ------------------------------------------------------------------------------------------------

def classify(row):
    """bought or printed, the section, and a note."""
    pn, desc = row.get("part_number") or "", row.get("description") or row.get("definition") or ""
    mat = row.get("material") or ""
    kind = row.get("bom_type") or "normal"
    standard = bool(STANDARD.match(pn)) or "bearing" in desc.lower()
    if kind == "purchased" or standard or row.get("virtual"):
        if FASTENER.search(desc) or FASTENER.search(pn):
            return "bought", "fasteners", ""
        if "bearing" in desc.lower():
            return "bought", "bearings", ""
        return "bought", "parts", ""
    if PLASTIC.search(mat) or PLASTIC.search(row.get("finish") or ""):
        return "printed", "printed", ""
    return "bought", "made", f"Made part ({mat or 'no material set'}): machine, cut or order it."


def part_name(row):
    return row.get("description") or row.get("definition") or row.get("part_number") or "part"


def part_id(row):
    return slug(row.get("part_number") or row.get("definition") or part_name(row))


def stl_stem(row):
    return re.sub(r"[^A-Za-z0-9]+", "_", part_name(row)).strip("_") or part_id(row)


def bom_id(row):
    """The id cad-to-bom gives the part this row became: what guide.json's ``bom`` points at."""
    kind, sec, _ = classify(row)
    if kind == "printed":
        return f"{sec}-printed-{slug(stl_stem(row).replace('_', ' '))}"
    return part_id(row)


def specs(row):
    s = {}
    m = SIZE.search(row.get("part_number") or "") or SIZE.search(part_name(row))
    if m:
        s["thread"] = f"M{m.group(1)}"
        s["length_mm"] = float(m.group(2)) if "." in m.group(2) else int(m.group(2))
    if row.get("material") and row.get("material") != "Default":
        s["material"] = row["material"]
    if row.get("finish"):
        s["finish"] = row["finish"]
    if row.get("part_number"):
        s["part_number"] = row["part_number"]
    return s


BEGIN, END = "# >>> solidcraft", "# <<< solidcraft"


def _toml(v):
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_toml(x)}" for k, x in v.items()) + " }"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    return json.dumps(str(v), ensure_ascii=False)


def block(design_rel, rows, stl_dir):
    """The generated bom.toml text for a design's rows."""
    out = [f"{BEGIN}: {design_rel}",
           f"# Written by `cad-to-bom import solidcraft {design_rel}`. Change these parts in SolidCraft and run it",
           "# again; listings and status are kept (they live in bom-state.json, by id).", ""]
    printed = {}
    for r in rows:
        kind, sec, note = classify(r)
        if kind == "printed":
            printed[stl_stem(r)] = (r, sec)
            continue
        out += ["[[parts]]", f"id = {_toml(part_id(r))}", f"section = {_toml(sec)}", f"name = {_toml(part_name(r))}",
                f"qty = {r.get('count', 1)}", f"search = {_toml(part_name(r))}"]
        if specs(r):
            out.append(f"specs = {_toml(specs(r))}")
        if note:
            out.append(f"notes = {_toml(note)}")
        out.append("")
    groups = {}
    for stem, (r, sec) in printed.items():
        m = PLASTIC.search(r.get("material") or "") or PLASTIC.search(r.get("finish") or "")
        groups.setdefault(m.group(0).upper() if m else None, {})[stem] = r
    for mat, rs in groups.items():
        pats = [_toml(stl_dir.rstrip("/") + f"/{stem}.stl") for stem in rs]
        out += ["[[printed]]", "section = \"printed\"", f"paths = [{', '.join(pats)}]",
                f"qty = {_toml({stem: r.get('count', 1) for stem, r in rs.items()})}"]
        if mat:
            out.append(f"material = {_toml(mat)}")
        out.append("")
    out.append(END)
    return "\n".join(out) + "\n"


def write_block(config, text):
    """Put the generated block into bom.toml, replacing the one there."""
    config = pathlib.Path(config)
    old = config.read_text(encoding="utf-8") if config.is_file() else ""
    m = re.search(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", old, re.S)
    if m:
        new = old[:m.start()] + text + old[m.end():]
    else:
        new = old.rstrip("\n") + ("\n\n" if old.strip() else "") + text
    config.write_text(new, encoding="utf-8")
    return old != new


def export_stls(design, rows, info, out_dir, cli=None):
    """One STL per printed part, laid on its print face."""
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cmds, files = [], []
    for r in rows:
        if classify(r)[0] != "printed":
            continue
        cid = (r.get("components") or [None])[0]
        bodies = info["components"].get(cid, {}).get("bodies") or []
        if not isinstance(bodies, list) or not bodies:
            continue
        f = out_dir / f"{stl_stem(r)}.stl"
        cmds.append({"command": "file.export_stl", "params": {"path": str(f.resolve()), "bodies": bodies,
                                                               "lay_on_print_faces": True}})
        files.append(f)
    if cmds:
        run(cmds, design, cli=cli)
    keep = {f.name for f in files}
    for stale in out_dir.glob("*.stl"):
        if stale.name not in keep:
            stale.unlink()
    return files


def import_design(project_config, design, stl_dir="STL/solidcraft", stl=True, dry_run=False, cli=None):
    """Read a design's bill of materials into bom.toml (and its printed parts into STLs)."""
    config = pathlib.Path(project_config)
    design = pathlib.Path(design).resolve()
    root = config.parent.resolve()
    rel = os.path.relpath(design, root)
    info = read(design, cli=cli)
    rows = [r for r in info["rows"] if (r.get("bom_type") or "normal") not in ("phantom", "reference")]
    text = block(rel, rows, stl_dir)
    if dry_run:
        return {"text": text, "rows": rows, "info": info}
    if not config.is_file():
        config.write_text(f"title = {_toml(info['title'].replace('-', ' ').title())}\n\n", encoding="utf-8")
    write_block(config, text)
    files = export_stls(design, rows, info, root / stl_dir, cli=cli) if stl else []
    return {"text": text, "rows": rows, "info": info, "stls": files}


# ---- the assembly guide -----------------------------------------------------------------------------------

def parse_step(name):
    m = STEP_RE.match(name or "")
    if not m:
        return None
    rest = m.group(2)
    view = "iso"
    v = re.search(r"\[([a-z_ ]+)\]", rest, re.I)
    if v:
        view = v.group(1).strip().lower().replace(" ", "_")
        rest = rest[:v.start()] + rest[v.end():]
    title, _, note = rest.partition("|")
    return int(m.group(1)), " ".join(title.split()), " ".join(note.split()), view


def _view(name):
    """A SolidCraft view: a named one, or an isometric one from below (``below``, ``below_left``...)."""
    if name in VIEWS:
        return name
    if name.startswith("below"):
        sx = -1 if "left" in name else 1
        sy = -1 if "back" in name else 1
        d = [-sx * S3, sy * S3, S3]  # looking up at the underside
        up = [0.0, 0.0, -1.0]
        dot = sum(a * b for a, b in zip(up, d))
        up = [u - dot * x for u, x in zip(up, d)]
        n = math.sqrt(sum(u * u for u in up))
        return {"direction": d, "up": [u / n for u in up]}
    raise SolidCraftError(f"unknown view [{name}]: use one of {', '.join(sorted(VIEWS))}, or below, below_left")


def plan(info):
    """Steps, items and letters from the design's exploded views."""
    occ = info["occurrences"]
    by_name = {o["name"]: o["id"] for o in occ.values()}
    steps = []
    for v in info["views"]:
        p = parse_step(v.get("name"))
        if not p:
            continue
        n, title, note, view = p
        moves = {}
        for o, t in v.get("moves", []):
            oid = o if isinstance(o, int) else by_name.get(o)
            if oid in occ:
                moves[oid] = [float(x) for x in t]
        steps.append({"n": n, "title": title, "note": note, "view": view, "name": v["name"], "moves": moves})
    steps.sort(key=lambda s: s["n"])
    if not steps:
        raise SolidCraftError("no exploded views named 'Step N: title' in the design: add one per step, moving the "
                              "parts that step adds (Solid > Assemble > Exploded View, or explode.create)")
    drawable = [o for o in occ.values() if o["bodies"] and o["row"] is not None]
    added = {oid for s in steps for oid in s["moves"]}
    # the parts no step adds are what the build starts from: step 1 brings them in, drawn where they are
    start = {o["id"]: [0.0, 0.0, 0.0] for o in drawable if o["id"] not in added}
    steps[0]["moves"] = {**start, **steps[0]["moves"]}
    base = []
    letters, items, k = {}, {}, 0
    for s in steps:
        for oid in s["moves"]:
            r = occ[oid]["row"]
            if r is None:
                continue
            key = r.get("part_number") or r.get("definition")
            if key not in letters:
                letters[key] = _letter(k)
                k += 1
                items[letters[key]] = {"row": r, "occurrence": oid, "qty": 0}
            items[letters[key]]["qty"] += 1
        s["items"] = {}
        for oid in s["moves"]:
            r = occ[oid]["row"]
            if r is not None:
                L = letters[r.get("part_number") or r.get("definition")]
                s["items"][L] = s["items"].get(L, 0) + 1
    return {"steps": steps, "base": base, "items": items, "letters": letters}


def _letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _project(view, p):
    d = view["direction"]
    X, Y, O = d["x"], d["y"], d.get("origin", [0, 0, 0])
    e, at, s = view["extents"], view["place"]["at"], view["settings"]["scale"]["value"]
    s = _scale(s)
    uc, vc = (e["min"][0] + e["max"][0]) / 2, (e["min"][1] + e["max"][1]) / 2
    q = [p[i] - O[i] for i in range(3)]
    u = sum(q[i] * X[i] for i in range(3))
    v = sum(q[i] * Y[i] for i in range(3))
    return at[0] + s * (u - uc), at[1] - s * (v - vc)


def _scale(v):
    if isinstance(v, dict):
        v = v.get("factor") or v.get("text")
    if isinstance(v, (int, float)):
        return float(v)
    a, _, b = str(v).partition(":")
    return float(a) / float(b or 1)


def _svg_root(path):
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    tree = ET.parse(path)
    root = tree.getroot()
    for g in list(root):
        if g.get("data-kind") and g.get("data-kind") != "view":
            root.remove(g)
    return root


PATH_TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
ARGS = {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "Q": 4, "S": 4, "C": 6, "A": 7, "Z": 0}


def _points(d):
    """The points an SVG path passes through or is pulled towards (absolute commands, which SolidCraft writes)."""
    out, cmd, nums, x, y = [], None, [], 0.0, 0.0

    def flush():
        nonlocal x, y
        n = ARGS.get(cmd.upper(), 0) if cmd else 0
        if not n:
            return
        for i in range(0, len(nums) - n + 1, n):
            g = nums[i:i + n]
            c = cmd.upper()
            if c == "H":
                x = g[0]
            elif c == "V":
                y = g[0]
            elif c == "A":
                x, y = g[5], g[6]
            else:
                for j in range(0, n - 1, 2):
                    out.append((g[j], g[j + 1]))
                x, y = g[-2], g[-1]
                continue
            out.append((x, y))

    for t in PATH_TOKEN.findall(d or ""):
        if t.isalpha():
            if cmd:
                flush()
            cmd, nums = t, []
        else:
            nums.append(float(t))
    if cmd:
        flush()
    return out


def _calibrate(root, view, step, bbox):
    """How far SolidCraft's drawing sits from the view's reported placement, in sheet mm.

    The parts a step adds are the only lines not in the reference (0.25 mm) weight, so the middle of their lines
    is where the middle of their (moved) bounding boxes was drawn."""
    pts = [p for el in root.iter() if el.get("d") and el.get("stroke-width") not in (None, "0.25")
           and el.get("stroke") != "none" for p in _points(el.get("d"))]
    corners = []
    for oid, mv in step["moves"].items():
        b = bbox.get(oid)
        if not b:
            continue
        for x in (b["min"][0], b["max"][0]):
            for y in (b["min"][1], b["max"][1]):
                for z in (b["min"][2], b["max"][2]):
                    corners.append(_project(view, [x + mv[0], y + mv[1], z + mv[2]]))
    if not pts or not corners:
        return 0.0, 0.0
    mid = lambda ps, i: (min(p[i] for p in ps) + max(p[i] for p in ps)) / 2  # noqa: E731
    return mid(pts, 0) - mid(corners, 0), mid(pts, 1) - mid(corners, 1)


def _drawn(root):
    """The corners of what a view actually drew, from its paths."""
    pts = [p for el in root.iter() if el.get("d") for p in _points(el.get("d"))]
    if not pts:
        return None
    return (min(p[0] for p in pts), min(p[1] for p in pts)), (max(p[0] for p in pts), max(p[1] for p in pts))


def _finish_step(svg_in, svg_out, box, view, step, occ, props, bbox=None, cal=None):
    """Crop to the view, grey the earlier parts, add the dashed lines and the balloons."""
    root = _svg_root(svg_in)
    dx0, dy0 = _calibrate(_svg_root(cal) if cal else root, view, step, bbox or {})
    proj = lambda p: (lambda q: (q[0] + dx0, q[1] + dy0))(_project(view, p))  # noqa: E731
    for el in root.iter():
        if el.get("stroke-width") == "0.25":
            el.set("stroke", GREY)
            el.set("stroke-width", "0.3")
    (x0, y0), (x1, y1) = _drawn(root) or ((box["min"][0] + dx0, box["min"][1] + dy0),
                                           (box["max"][0] + dx0, box["max"][1] + dy0))
    size = max(x1 - x0, y1 - y0)
    r = max(size * 0.035, 3.0)
    ns = "{http://www.w3.org/2000/svg}"
    dash = ET.SubElement(root, ns + "g", {"stroke": INK, "stroke-width": f"{r * 0.07:.3f}",
                                           "stroke-dasharray": f"{r * 0.45:.2f} {r * 0.35:.2f}"})
    anchors, letters, halves, seen = [], [], [], set()
    for oid, mv in step["moves"].items():
        c = props.get(oid)
        if c is None:
            continue
        drawn = [c[i] + mv[i] for i in range(3)]
        a, b = proj(drawn), proj(c)
        if any(abs(x) > 1e-6 for x in mv):
            ET.SubElement(dash, ns + "line", {"x1": f"{a[0]:.2f}", "y1": f"{a[1]:.2f}",
                                              "x2": f"{b[0]:.2f}", "y2": f"{b[1]:.2f}"})
        row = occ[oid]["row"]
        L = step["letter_of"].get(row.get("part_number") or row.get("definition")) if row else None
        if L and L not in seen:
            seen.add(L)
            anchors.append(a)
            letters.append(L)
            b = (bbox or {}).get(oid)
            if b:
                cs = [proj([x + mv[0], y + mv[1], z + mv[2]]) for x in (b["min"][0], b["max"][0])
                      for y in (b["min"][1], b["max"][1]) for z in (b["min"][2], b["max"][2])]
                halves.append(max(max(c[0] for c in cs) - min(c[0] for c in cs),
                                  max(c[1] for c in cs) - min(c[1] for c in cs)) / 2)
            else:
                halves.append(0.0)
    pad = r * 3.2
    bx0, by0, bx1, by1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    cx = sum(a[0] for a in anchors) / max(len(anchors), 1) if anchors else (x0 + x1) / 2
    cy = sum(a[1] for a in anchors) / max(len(anchors), 1) if anchors else (y0 + y1) / 2
    spots = []
    for (ax, ay), half in zip(anchors, halves):
        dx, dy = ax - cx, ay - cy
        n = math.hypot(dx, dy)
        dx, dy = (dx / n, dy / n) if n > 1e-6 else (-0.7071, -0.7071)
        dist = half * 0.9 + r * 1.8
        for _ in range(60):
            px = min(max(ax + dx * dist, bx0 + r * 1.2), bx1 - r * 1.2)
            py = min(max(ay + dy * dist, by0 + r * 1.2), by1 - r * 1.2)
            if all(math.hypot(px - sx, py - sy) > 2.5 * r for sx, sy in spots):
                break
            dist += r
        spots.append((px, py))
    for (ax, ay), (px, py), L in zip(anchors, spots, letters):
        n = math.hypot(px - ax, py - ay) or 1.0
        ex, ey = px - (px - ax) / n * r, py - (py - ay) / n * r
        g = ET.SubElement(root, ns + "g")
        ET.SubElement(g, ns + "line", {"x1": f"{ax:.2f}", "y1": f"{ay:.2f}", "x2": f"{ex:.2f}", "y2": f"{ey:.2f}",
                                       "stroke": INK, "stroke-width": f"{r * 0.06:.3f}"})
        ET.SubElement(g, ns + "circle", {"cx": f"{ax:.2f}", "cy": f"{ay:.2f}", "r": f"{r * 0.14:.2f}",
                                         "fill": INK, "stroke": "none"})
        ET.SubElement(g, ns + "circle", {"cx": f"{px:.2f}", "cy": f"{py:.2f}", "r": f"{r:.2f}", "fill": "#fff",
                                         "stroke": INK, "stroke-width": f"{r * 0.1:.3f}"})
        t = ET.SubElement(g, ns + "text", {"x": f"{px:.2f}", "y": f"{py + r * 0.38:.2f}", "text-anchor": "middle",
                                           "font-family": "Helvetica, Arial, sans-serif", "font-size": f"{r * 1.1:.2f}",
                                           "font-weight": "700", "fill": INK, "stroke": "none"})
        t.text = L
    xs = [bx0, bx1] + [p[0] - r * 1.3 for p in spots] + [p[0] + r * 1.3 for p in spots]
    ys = [by0, by1] + [p[1] - r * 1.3 for p in spots] + [p[1] + r * 1.3 for p in spots]
    vx0, vy0, vx1, vy1 = min(xs), min(ys), max(xs), max(ys)
    _set_box(root, vx0, vy0, vx1 - vx0, vy1 - vy0, white=True)
    ET.ElementTree(root).write(svg_out, encoding="unicode" if False else "utf-8", xml_declaration=True)


def _set_box(root, x, y, w, h, white=False, mm=False):
    root.set("viewBox", f"{x:.2f} {y:.2f} {w:.2f} {h:.2f}")
    if mm:
        root.set("width", f"{w:.2f}mm")
        root.set("height", f"{h:.2f}mm")
    else:
        root.set("width", f"{w * 4:.0f}")
        root.set("height", f"{h * 4:.0f}")
    if white:
        ns = "{http://www.w3.org/2000/svg}"
        bg = ET.Element(ns + "rect", {"x": f"{x:.2f}", "y": f"{y:.2f}", "width": f"{w:.2f}", "height": f"{h:.2f}",
                                      "fill": "#fff", "stroke": "none"})
        root.insert(0, bg)


def _crop(svg_in, svg_out, box, pad, mm=False, width=None):
    root = _svg_root(svg_in)
    (x0, y0), (x1, y1) = _drawn(root) or (box["min"], box["max"])
    if width is None:  # an icon: lines in proportion to the picture, outlines heavier
        width = max(x1 - x0, y1 - y0) / 70
        pad = max(x1 - x0, y1 - y0) * 0.08
    for el in root.iter():
        if el.get("stroke-width"):
            w = float(width) * (1.4 if mm is False and el.get("stroke-width") in ("0.5", "0.7") else 1.0)
            el.set("stroke-width", f"{w:.3f}")
    _set_box(root, x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad, mm=mm)
    ET.ElementTree(root).write(svg_out, encoding="utf-8", xml_declaration=True)


def write_guide(design, out, bom_title=None, cli=None):
    """Draw the guide's steps, icons and 1:1 fasteners into ``out`` and write guide.json."""
    cli = cli or need_cli()
    design = pathlib.Path(design).resolve()
    out = pathlib.Path(out)
    info = read(design, cli=cli)
    pl = plan(info)
    occ, steps, items = info["occurrences"], pl["steps"], pl["items"]
    for s in steps:
        s["letter_of"] = pl["letters"]
    drawable = [o["id"] for o in occ.values() if o["bodies"] and o["row"] is not None]
    true_size = {L for L, it in items.items() if SIZE.search(it["row"].get("part_number") or "")
                 and FASTENER.search(part_name(it["row"]))}
    with tempfile.TemporaryDirectory(prefix="cad-to-bom-guide-") as tmp:
        tmp = pathlib.Path(tmp)
        cmds = [{"command": "occurrence.properties", "params": {"occurrence": oid, "path": occ[oid]["path"],
                                                                "descendants": False}} for oid in drawable]
        props_r = run(cmds, design, cli=cli)
        props = {oid: (r.get("total") or {}).get("center_of_mass") for oid, r in zip(drawable, props_r)}
        bbox = {oid: (r.get("total") or {}).get("bbox") for oid, r in zip(drawable, props_r)}
        # one drawing: a sheet per step, then a sheet per item icon and per 1:1 view
        cmds, sheets = [], []
        shown = list(pl["base"])
        first = True
        for s in steps:
            earlier = set(shown)
            shown += [o for o in s["moves"] if o not in earlier]
            for oid in drawable:
                bt = "reference" if oid in earlier else "same_as_component"
                cmds.append({"command": "occurrence.bom_type", "params": {"occurrence": oid, "path": occ[oid]["path"],
                                                                          "bom_type": bt}})
            sheet = f"step-{s['n']:02d}"
            cmds.append(_sheet(sheet, first))
            first = False
            cmds.append({"command": "drawing.view.base", "params": {
                "sheet": sheet, "view": _view(s["view"]), "exploded": s["name"], "scale": "1:1",
                "source": {"occurrences": [occ[o]["path"] for o in shown]},
                "reference_style": "visible", "reference_shown_percent": 100}})
            cmds.append({"command": "drawing.export", "params": {"sheet": sheet, "format": "svg",
                                                                 "path": str(tmp / f"{sheet}.svg")}})
            sheets.append((sheet, len(cmds) - 2))
            # the same view with hidden lines drawn: the new parts whole, to find where the drawing sits
            cal = f"cal-{s['n']:02d}"
            cmds += [_sheet(cal, False),
                     {"command": "drawing.view.base", "params": {
                         "sheet": cal, "view": _view(s["view"]), "exploded": s["name"], "scale": "1:1",
                         "visual_style": "visible_hidden",
                         "source": {"occurrences": [occ[o]["path"] for o in shown]},
                         "reference_style": "visible", "reference_shown_percent": 100}},
                     {"command": "drawing.export", "params": {"sheet": cal, "format": "svg",
                                                              "path": str(tmp / f"{cal}.svg")}}]
        for oid in drawable:
            cmds.append({"command": "occurrence.bom_type", "params": {"occurrence": oid, "path": occ[oid]["path"],
                                                                      "bom_type": "same_as_component"}})
        for L, it in items.items():
            o = it["occurrence"]
            sheet = f"item-{L}"
            cmds += [_sheet(sheet, False),
                     {"command": "drawing.view.base", "params": {"sheet": sheet, "view": "iso", "scale": "1:1",
                                                                 "source": {"occurrences": [occ[o]["path"]]}}},
                     {"command": "drawing.export", "params": {"sheet": sheet, "format": "svg",
                                                              "path": str(tmp / f"{sheet}.svg")}}]
            sheets.append((sheet, len(cmds) - 2))
            if L in true_size:
                b = bbox.get(o) or {"min": [0, 0, 0], "max": [0, 0, 1]}
                dims = [b["max"][i] - b["min"][i] for i in range(3)]
                look = "right" if max(range(3), key=lambda i: dims[i]) == 1 else "front"
                sheet = f"item-{L}-1to1"
                cmds += [_sheet(sheet, False),
                         {"command": "drawing.view.base", "params": {"sheet": sheet, "view": look, "scale": "1:1",
                                                                     "source": {"occurrences": [occ[o]["path"]]}}},
                         {"command": "drawing.export", "params": {"sheet": sheet, "format": "svg",
                                                                  "path": str(tmp / f"{sheet}.svg")}}]
                sheets.append((sheet, len(cmds) - 2))
        scratch = tmp / "scratch.sc"
        res = run(cmds, design, save=scratch, cli=cli)
        boxes = {sheet: res[i]["boundary_mm"] for sheet, i in sheets}
        ids = run([{"command": "drawing.open", "params": {"drawing": "cad-to-bom guide"}}], scratch, cli=cli)[0]
        view_of = {sh["name"]: sh["views"][0]["id"] for sh in ids["sheets"] if sh.get("views")}
        step_sheets = [f"step-{s['n']:02d}" for s in steps]
        insp = run([{"command": "drawing.open", "params": {"drawing": "cad-to-bom guide", "reply": "short"}}] +
                   [{"command": "drawing.view.inspect", "params": {"view": view_of[sh]}} for sh in step_sheets],
                   scratch, cli=cli)[1:]
        out.mkdir(parents=True, exist_ok=True)
        for stale in list(out.glob("step-*.svg")) + list(out.glob("item-*.svg")):
            stale.unlink()
        steps_json = []
        for s, sheet, view in zip(steps, step_sheets, insp):
            _finish_step(tmp / f"{sheet}.svg", out / f"{sheet}.svg", boxes[sheet], view, s, occ, props, bbox,
                         cal=tmp / f"cal-{s['n']:02d}.svg")
            steps_json.append({"n": s["n"], "title": s["title"], "note": s["note"], "image": f"{sheet}.svg",
                               "items": [{"id": L, "qty": q} for L, q in s["items"].items()]})
        items_json = []
        for L in sorted(items, key=lambda x: (len(x), x)):
            it, row = items[L], items[L]["row"]
            _crop(tmp / f"item-{L}.svg", out / f"item-{L}.svg", boxes[f"item-{L}"], 4, width=None)
            e = {"id": L, "name": part_name(row), "bom": bom_id(row), "qty": it["qty"], "icon": f"item-{L}.svg"}
            if L in true_size:
                _crop(tmp / f"item-{L}-1to1.svg", out / f"item-{L}-1to1.svg", boxes[f"item-{L}-1to1"], 1.0,
                      mm=True, width="0.25")
                m = SIZE.search(row.get("part_number") or "")
                e.update(true_size=f"item-{L}-1to1.svg", length_mm=float(m.group(2)))
            items_json.append(e)
    digest = hashlib.sha256(design.read_bytes()).hexdigest()[:16]
    doc = {"title": bom_title or info["title"], "steps": steps_json, "items": items_json,
           "source": {"tool": "solidcraft", "design": design.name, "sha256": digest}}
    (out / "guide.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return doc


def _sheet(name, first):
    """A sheet far bigger than any view, so nothing is clipped at its edge; the drawings are cropped anyway."""
    paper = {"size": {"custom": {"sides_mm": [2000, 2000]}}, "orientation": "landscape"}
    if first:
        return {"command": "drawing.create", "params": {"name": "cad-to-bom guide", "template": "iso-a3-part",
                                                        "omit_first_sheet_title_block": True,
                                                        "first_sheet_name": name, "first_sheet_paper": paper}}
    return {"command": "drawing.sheet.add", "params": {"name": name, "title_block": None, **paper}}
