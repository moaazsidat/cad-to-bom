"""Assembly: the kit to collect and the steps to follow, from a guide the CAD wrote.

A guide is a folder with a `guide.json` and its drawings, written by text-to-cad's
`cad.assembly_guide` (or anything that writes the same file):

    {"title": ..., "steps": [{"n", "title", "note", "image", "items": [{"id", "qty"}]}],
     "items": [{"id", "name", "bom", "qty", "icon", "true_size"?, "length_mm"?}]}

`bom.toml` points at it with `guide = "guide"` (the default when that folder has a
guide.json) and can list `[[tools]]`: hex keys, glue, grease, anything the build needs
that is not a part. Ordering is the BOM's status (todo, ordered, have); assembly adds
two things of its own, kept in bom-state.json under "_assembly": which kit lines are
collected, and which steps are done.
"""
import json
import pathlib
import re

from .project import slug

FILE_RE = re.compile(r"^[A-Za-z0-9_.-]+\.(svg|json)$")
KEY = "_assembly"


def guide_dir(project, c=None):
    c = c or project.cfg()
    rel = c.get("guide")
    d = project.root / (rel or "guide")
    if (d / "guide.json").is_file():
        return d
    if rel:
        raise ValueError(f"guide = {rel!r}: no guide.json in {d}")
    return None


def load_guide(project, c=None):
    d = guide_dir(project, c)
    if d is None:
        return None
    try:
        g = json.loads((d / "guide.json").read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"{d / 'guide.json'}: {e}") from e
    for key in ("steps", "items"):
        if not isinstance(g.get(key), list):
            raise ValueError(f"{d / 'guide.json'}: needs a list of {key}")
    return g


def _state(project):
    a = project.state().get(KEY) or {}
    return {"collected": dict(a.get("collected") or {}), "done": sorted(set(a.get("done") or []))}


def report(project, report=None):
    """The kit and the steps, with what the BOM knows about each kit line. None without a guide."""
    c = project.cfg()
    g = load_guide(project, c)
    if g is None and not c.get("tools"):
        return None
    r = report or project.report()
    bom = {i["id"]: i for i in r["items"]}
    st = _state(project)
    kit, problems = [], []
    steps_of = {}
    for s in (g or {}).get("steps", []):
        for it in s.get("items", []):
            steps_of.setdefault(it["id"], []).append(s["n"])
    # One BOM part can supply different things (a spring assortment: the pinch spring and the dancer
    # spring). Then each is its own kit line, named for what to pick, with the part it comes from.
    names = {}
    for it in (g or {}).get("items", []):
        if it.get("bom"):
            names.setdefault(it["bom"], set()).add(it["name"].strip().lower())
    for it in (g or {}).get("items", []):
        b = bom.get(it.get("bom") or "")
        if it.get("bom") and not b:
            problems.append(f"item {it['id']} ({it['name']}): no BOM part {it['bom']!r}")
        split = b is not None and len(names.get(it["bom"], ())) > 1
        key = f"{it['bom']}#{it['id']}" if split else it.get("bom") or f"item:{it['id']}"
        name = (it["name"][:1].upper() + it["name"][1:]) if split or not b else b["name"]
        kit.append({
            "key": key, "item": it["id"], "name": name, "from": b["name"] if split else ((b.get("kit") or {}).get("name") if b and (b.get("kit") or {}).get("order") == "kit" else None), "qty": it.get("qty", 0),
            "kind": b["kind"] if b else "other", "bom": it.get("bom"), "status": b["status"] if b else None,
            "icon": it.get("icon"), "true_size": it.get("true_size"), "length_mm": it.get("length_mm"),
            "steps": steps_of.get(it["id"], []), "collected": bool(st["collected"].get(key))})
    for i, t in enumerate(c.get("tools", [])):
        key = "tool:" + (t.get("id") or slug(t["name"]))
        kit.append({"key": key, "item": None, "name": t["name"], "qty": t.get("qty", 1), "kind": "tool",
                    "notes": t.get("notes", ""), "bom": None, "status": None, "steps": [],
                    "collected": bool(st["collected"].get(key))})
    # A BOM part listed twice under one id would be collected twice; the kit keeps one line per key.
    seen = {}
    for k in kit:
        if k["key"] in seen:
            seen[k["key"]]["qty"] = (seen[k["key"]]["qty"] or 0) + (k["qty"] or 0)
            seen[k["key"]]["steps"] = sorted(set(seen[k["key"]]["steps"] + k["steps"]))
            k["dup"] = True
        else:
            seen[k["key"]] = k
    kit = [k for k in kit if not k.get("dup")]
    order = {"bought": 0, "printed": 1, "other": 2, "tool": 3}
    kit.sort(key=lambda k: (order[k["kind"]], len(k["item"] or "zzz"), k["item"] or "", k["name"]))
    steps = [{**s, "done": s["n"] in st["done"]} for s in (g or {}).get("steps", [])]
    return {
        "title": (g or {}).get("title") or c["title"], "project": c["title"], "steps": steps, "kit": kit,
        "items": {it["id"]: it for it in (g or {}).get("items", [])}, "problems": problems,
        "progress": {"collected": sum(k["collected"] for k in kit), "kit": len(kit),
                     "done": sum(s["done"] for s in steps), "steps": len(steps),
                     "missing": sum(1 for k in kit if k["kind"] == "bought" and k["status"] != "have")}}


def update(project, patch):
    """{"collect": key or [keys], "value": bool}, {"done": step n or [n], "value": bool} or {"reset": true}."""
    value = bool(patch.get("value", True))
    with project.lock:
        st = project.state()
        a = st.get(KEY) or {}
        col, done = dict(a.get("collected") or {}), set(a.get("done") or [])
        if patch.get("reset"):
            col, done = {}, set()
        elif "collect" in patch:
            keys = patch["collect"] if isinstance(patch["collect"], list) else [patch["collect"]]
            for k in keys:
                if value:
                    col[str(k)] = True
                else:
                    col.pop(str(k), None)
        elif "done" in patch:
            ns = patch["done"] if isinstance(patch["done"], list) else [patch["done"]]
            for n in ns:
                (done.add if value else done.discard)(int(n))
        else:
            raise ValueError("give collect, done or reset")
        st[KEY] = {"collected": col, "done": sorted(done)}
        tmp = project.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1, sort_keys=True, ensure_ascii=False))
        tmp.replace(project.state_file)
    return _state(project)


def resolve_keys(rep, names):
    """Kit keys from what a person types: an item letter, a BOM id or a tool's name."""
    out = []
    for n in names:
        hit = [k["key"] for k in rep["kit"] if n in (k["key"], k["item"], k["bom"]) or k["key"] == "tool:" + slug(n)]
        if not hit:
            raise ValueError(f"nothing in the kit called {n!r}; use an item letter, a BOM id or a tool name")
        out += hit
    return out


def guide_file(project, name):
    d = guide_dir(project)
    if d is None or not FILE_RE.match(name):
        return None
    p = d / name
    return p if p.is_file() else None
