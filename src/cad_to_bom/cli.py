"""cad-to-bom command line."""
import argparse
import json
import pathlib
import re
import sys
import tomllib
import webbrowser

from . import __version__
from .project import STATUSES, Project, slug

TEMPLATE = '''# cad-to-bom project. Paths are relative to this file.
title = "My project"
currency = "USD"                          # the currency costs are shown in (switchable on the page)
markets = ["amazon.com", "aliexpress"]    # amazon.ca, amazon.co.uk, amazon.de, ... or a table, see the README

[[sections]]
id = "frame"
title = "Frame"

# Off-the-shelf parts
[[parts]]
section = "frame"
qty = 8
name = "M3 x 10 socket head screw"
notes = "A2 stainless"
specs = { thread = "M3", length_mm = 10, head = "socket" }   # optional: listings are checked against these

# 3D printed parts: mesh files exported from your CAD (e.g. text-to-cad: cadgen export <id> STL/part.stl).
# A file named part_x4.stl counts as 4 copies.
[[printed]]
section = "frame"
paths = ["STL/*.stl", "3MF/*.3mf"]
material = "PETG"

[printing]
price_per_kg = 25                         # in `currency` unless printing.currency is set
fill = 0.6                                # printed mass as a fraction of solid (walls + infill), for estimates
'''


def _project(a):
    p = pathlib.Path(a.config)
    if p.is_dir():
        p = p / "bom.toml"
    if not p.is_file():
        sys.exit(f"cad-to-bom: no {p} (run `cad-to-bom init` to make one)")
    return Project(p, offline=getattr(a, "offline", False))


def _money(v, cur):
    return "-" if v is None else f"{v:,.2f} {cur}"


def cmd_init(a):
    p = pathlib.Path(a.dir) / "bom.toml"
    if p.exists():
        sys.exit(f"cad-to-bom: {p} exists")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(TEMPLATE)
    print(f"wrote {p}; edit it, then: cad-to-bom serve {p}")


def cmd_serve(a):
    from .server import serve
    pr = _project(a)
    if a.open:
        webbrowser.open(f"http://{a.host}:{a.port}/")
    serve(pr, a.host, a.port)


def cmd_list(a):
    r = _project(a).report(a.currency)
    if a.json:
        return print(json.dumps(r, indent=1, ensure_ascii=False))
    cur = r["currency"]
    for d in r["items"]:
        if a.missing and (d["kind"] != "bought" or d["listings"]):
            continue
        c = (d["cost"] or {}).get("line")
        flag = " !review" if d.get("flags", {}).get("review") else ""
        k = d.get("kit")
        kit = f" [kit {k['id']}" + (", bought each]" if k["order"] == "each" else "]") if k else ""
        money = "shared" if (d["cost"] or {}).get("shared") else _money(c, cur)
        print(f"{d['status']:8} {str(d['qty']):>6}  {d['name'][:60]:60} {money:>14}  {d['id']}{kit}{flag}")
        if a.listings:
            for l in d.get("listings", []):
                diffs = ", ".join(f"{x['key']}: want {x['want']}, got {x['got'] if x['got'] is not None else '?'}" for x in l["diffs"])
                print(f"{'':17}{l['id']:6} {l['market']:14} {l['role']:8} {l['verdict']:10} {_money(l['unit'], cur):>12}/ea  "
                      f"{l.get('url', '')}" + (f"\n{'':24}diff: {diffs}" if diffs else ""))


def cmd_summary(a):
    r = _project(a).report(a.currency)
    cur, t = r["currency"], r["totals"]
    titles = {s["id"]: s["title"] for s in r["sections"]}
    n = len(r["items"])
    have = sum(d["status"] == "have" for d in r["items"])
    print(f"{r['title']}: {have} / {n} parts in hand")
    for sid, s in t["sections"].items():
        print(f"  {titles.get(sid, sid)[:40]:40} {_money(s['all'], cur):>14}   have {_money(s['have'], cur)}")
    print(f"  {'Total':40} {_money(t['all'], cur):>14}   have {_money(t['have'], cur)}, ordered {_money(t['ordered'], cur)}, "
          f"to buy {_money(t['todo'], cur)}")
    if t["unpriced"]:
        print(f"  {t['unpriced']} parts have no price yet (cad-to-bom list --missing)")
    print(f"  rates: {r['fx']['source']} {r['fx']['date'] or ''}")


def cmd_search(a):
    r = _project(a).report()
    # a part bought as a kit is searched for as the kit
    kitted = {d["id"]: d["kit"]["id"] for d in r["items"] if d.get("kit") and d["kit"]["order"] == "kit"}
    ids = {kitted.get(i, i) for i in a.ids}
    rows = [d for d in r["items"] if d["id"] not in kitted] + [k for k in r["kits"] if k["order"] == "kit"]
    for d in rows:
        if d["kind"] not in ("bought", "kit") or (ids and d["id"] not in ids) or (not ids and d["listings"]):
            continue
        for m, u in d["search_urls"].items():
            if u and (not a.market or m == a.market):
                print(f"{d['id']}\t{m}\t{u}")
                if a.open:
                    webbrowser.open(u)


def _specs(pairs):
    out = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        out[k.strip()] = float(v) if re.fullmatch(r"-?\d+(\.\d+)?", v.strip()) else v.strip()
    return out


def cmd_link(a):
    pr = _project(a)
    listing = {"id": a.listing_id, "market": a.market, "url": a.url, "price": a.price, "currency": a.currency, "pack": a.pack,
               "title": a.title, "note": a.note, "from": a.from_price or None, "role": "alt" if a.alt else "original",
               "specs": _specs(a.spec) or None}
    print(json.dumps(pr.update(a.id, {"listing": listing}), indent=1, ensure_ascii=False))


def cmd_verify(a):
    pr = _project(a)
    pr.update(a.id, {"verdict": {"id": a.listing, "verdict": a.verdict, "reason": a.reason or ""}})
    print(f"{a.id} {a.listing}: {a.verdict}")


def cmd_status(a):
    pr = _project(a)
    for i in a.ids:
        pr.update(i, {"status": a.status})
    print(f"{len(a.ids)} set to {a.status}")


def cmd_kit(a):
    pr = _project(a)
    if a.order:
        if not a.id:
            sys.exit("cad-to-bom: kit --order needs a kit id")
        pr.update(a.id, {"order": a.order})
    r = pr.report(a.currency)
    for k in r["kits"]:
        if a.id and a.id != k["id"] and a.id not in k["parts"]:
            continue
        names = {d["id"]: d["name"] for d in r["items"]}
        how = "bought as the kit" if k["order"] == "kit" else "parts bought each"
        print(f"{k['id']}: {k['name']} ({how}) {k['status']:8} {_money((k['cost'] or {}).get('line'), r['currency'])}")
        for i in k["parts"]:
            print(f"  {i}  {names[i]}")


def cmd_import_md(a):
    """Markdown pipe tables with a quantity column and a part/name/item column -> [[parts]] TOML."""
    def s(v):
        return json.dumps(v, ensure_ascii=False)
    heading, hdr, out = "parts", None, []
    for line in pathlib.Path(a.file).read_text().splitlines():
        if line.startswith("#"):
            heading, hdr = line.lstrip("#").strip(), None
            continue
        if not line.startswith("|"):
            hdr = None
            continue
        cells = [re.sub(r"\*\*|`", "", c).strip() for c in line.strip().strip("|").split("|")]
        if hdr is None:
            low = [c.lower() for c in cells]
            qi = next((i for i, c in enumerate(low) if c in ("qty", "quantity", "count", "#")), None)
            ni = next((i for i, c in enumerate(low) if c in ("part", "name", "item", "description", "component")), None)
            hdr = (qi, ni, next((i for i, c in enumerate(low) if c in ("notes", "note", "comment", "use")), None)) \
                if qi is not None and ni is not None else False
            continue
        if not hdr or set(line) <= set("|-: "):
            continue
        qi, ni, oi = hdr
        if max(qi, ni) >= len(cells) or not cells[ni]:
            continue
        name = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cells[ni])
        q = cells[qi]
        qv = q if q.isdigit() else s(q)
        out.append(f"[[parts]]\nsection = {s(slug(heading))}\nqty = {qv}\n"
                   f"name = {s(name)}\n" + (f"notes = {s(cells[oi])}\n" if oi is not None and oi < len(cells) and cells[oi] else ""))
    print("\n".join(out))


def _assembly(a):
    from . import assembly
    pr = _project(a)
    rep = assembly.report(pr)
    if rep is None:
        sys.exit("cad-to-bom: no guide/guide.json beside bom.toml (and no [[tools]]); write one with text-to-cad's "
                 "cad.assembly_guide, or set guide = \"<folder>\" in bom.toml")
    return pr, rep


def cmd_assemble(a):
    pr, rep = _assembly(a)
    if a.reset:
        assembly.update(pr, {"reset": True})
        rep = assembly.report(pr)
    if a.json:
        return print(json.dumps(rep, indent=1, ensure_ascii=False))
    p = rep["progress"]
    print(f"{rep['title']}: {p['collected']}/{p['kit']} collected, {p['done']}/{p['steps']} steps done"
          + (f", {p['missing']} bought parts not received" if p["missing"] else ""))
    for k in rep["kit"]:
        warn = f"  ({k['status']})" if k["kind"] == "bought" and k["status"] != "have" else ""
        print(f"  [{'x' if k['collected'] else ' '}] {k['item'] or '-':>3}  {str(k['qty']):>5}  {k['kind']:<8} "
              f"{k['name']}{warn}    {k['key']}")
    for s in rep["steps"]:
        items = ", ".join(f"{x['qty']}x {x['id']}" for x in s["items"])
        print(f"  {'done' if s['done'] else '    '} {s['n']:>2}. {s['title']}  [{items}]")
    for prob in rep["problems"]:
        print("  ! " + prob)


def cmd_collect(a):
    from . import assembly
    pr, rep = _assembly(a)
    keys = [k["key"] for k in rep["kit"]] if a.all else assembly.resolve_keys(rep, a.items)
    assembly.update(pr, {"collect": keys, "value": not a.undo})
    print(f"{'un' if a.undo else ''}collected: " + ", ".join(keys))


def cmd_step(a):
    from . import assembly
    pr, rep = _assembly(a)
    known = {s["n"] for s in rep["steps"]}
    bad = [n for n in a.steps if n not in known]
    if bad:
        sys.exit(f"cad-to-bom: no step {bad[0]}; steps are 1-{len(known)}")
    assembly.update(pr, {"done": a.steps, "value": not a.undo})
    print(f"step{'s' if len(a.steps) > 1 else ''} {', '.join(map(str, a.steps))} {'not ' if a.undo else ''}done")


def cmd_guide_pdf(a):
    from . import assembly, pdf
    pr, rep = _assembly(a)
    if not rep["steps"]:
        sys.exit("cad-to-bom: the guide has no steps")
    out = pathlib.Path(a.out) if a.out else assembly.guide_dir(pr) / "assembly-guide.pdf"
    pdf.write(pr, out)
    print(out)


def _config_path(a):
    p = pathlib.Path(a.config)
    return p / "bom.toml" if p.is_dir() else p


def _source(tool):
    if tool != "solidcraft":
        sys.exit(f"cad-to-bom: no {tool} support; supported: solidcraft")
    from . import solidcraft
    return solidcraft


def cmd_import(a):
    sc = _source(a.tool)
    cfg = _config_path(a)
    try:
        r = sc.import_design(cfg, a.design, stl_dir=a.stl_dir, stl=not a.no_stl, dry_run=a.dry_run)
    except sc.SolidCraftError as e:
        sys.exit(f"cad-to-bom: {e}")
    if a.dry_run:
        return print(r["text"], end="")
    kinds = {}
    for row in r["rows"]:
        k = sc.classify(row)[0]
        kinds[k] = kinds.get(k, 0) + 1
    print(f"{cfg}: {kinds.get('bought', 0)} bought and {kinds.get('printed', 0)} printed parts from {a.design}"
          + (f"; {len(r['stls'])} STLs in {a.stl_dir}" if r.get("stls") else ""))
    made = [sc.part_name(row) for row in r["rows"] if sc.classify(row)[1] == "made"]
    if made:
        print("  check these made parts (no plastic material, not bought): " + ", ".join(made))


def cmd_guide(a):
    sc = _source(a.tool)
    cfg = _config_path(a)
    title = None
    if a.out:
        out = pathlib.Path(a.out)
    elif cfg.is_file():
        pr = Project(cfg)
        c = pr.cfg()
        out = pr.root / (c.get("guide") or "guide")
        title = c.get("title")
    else:
        out = pathlib.Path("guide")
    try:
        doc = sc.write_guide(a.design, out, bom_title=title)
    except sc.SolidCraftError as e:
        sys.exit(f"cad-to-bom: {e}")
    print(f"{out}: {len(doc['steps'])} steps, {len(doc['items'])} items")
    for s in doc["steps"]:
        print(f"  {s['n']:>2}. {s['title']}  [" + ", ".join(f"{x['qty']}x {x['id']}" for x in s["items"]) + "]")


def cmd_doctor(a):
    from .agent import doctor
    cfg = a.config if (pathlib.Path(a.config).exists() or a.config != "bom.toml") else None
    sys.exit(doctor(cfg, offline=a.offline))


def cmd_update(a):
    from .agent import update
    sys.exit(update(skill_only=a.skill_only))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cad-to-bom", description="A bill of materials, checklist and cost tracker for "
                                 "CAD projects: off-the-shelf parts with shop links, 3D printed parts from your exports.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def p(name, fn, help, config=True):
        s = sub.add_parser(name, help=help, description=help)
        if config:
            s.add_argument("-c", "--config", default="bom.toml", help="bom.toml, or its folder (default ./bom.toml)")
            s.add_argument("--offline", action="store_true", help="don't fetch exchange rates")
        s.set_defaults(fn=fn)
        return s

    s = p("init", cmd_init, "write a starter bom.toml", config=False)
    s.add_argument("dir", nargs="?", default=".")
    s = p("serve", cmd_serve, "serve the checklist page")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--open", action="store_true", help="open it in the browser")
    s = p("list", cmd_list, "list items with status and cost")
    s.add_argument("--currency")
    s.add_argument("--missing", action="store_true", help="only off-the-shelf parts with no listing")
    s.add_argument("--listings", action="store_true", help="show each listing, its verdict and spec differences")
    s.add_argument("--json", action="store_true")
    s = p("summary", cmd_summary, "cost totals per section")
    s.add_argument("--currency")
    s = p("search", cmd_search, "print marketplace search links for parts with no listing (or the given ids)")
    s.add_argument("ids", nargs="*")
    s.add_argument("--market")
    s.add_argument("--open", action="store_true", help="open each search in the browser")
    s = p("link", cmd_link, "record a listing for a part")
    s.add_argument("id")
    s.add_argument("market")
    s.add_argument("url")
    s.add_argument("--price", type=float)
    s.add_argument("--currency", help="default: the marketplace's currency")
    s.add_argument("--pack", type=int, default=1, help="units per listing (price is for the whole pack)")
    s.add_argument("--title")
    s.add_argument("--note")
    s.add_argument("--from-price", action="store_true", help="the price is the cheapest variant ('from')")
    s.add_argument("--alt", action="store_true", help="an alternative to the original listing (needs approval)")
    s.add_argument("--spec", action="append", metavar="KEY=VALUE", help="what the listing states, compared with the part's specs")
    s.add_argument("--listing-id", help="replace this listing instead of adding one")
    s = p("verify", cmd_verify, "approve or reject a listing after checking it fits")
    s.add_argument("id")
    s.add_argument("listing")
    s.add_argument("verdict", choices=("approved", "rejected", "unverified"))
    s.add_argument("--reason")
    s = p("status", cmd_status, "set status: todo, ordered or have")
    s.add_argument("status", choices=STATUSES)
    s.add_argument("ids", nargs="+")
    s = p("kit", cmd_kit, "list kits (one purchase that supplies several parts), or switch one between buying the kit and buying each part")
    s.add_argument("id", nargs="?", help="a kit, or a part in it")
    s.add_argument("--order", choices=("kit", "each"), help="kit: buy the one kit for all its parts; each: buy every part on its own")
    s.add_argument("--currency")
    s = p("import-md", cmd_import_md, "convert markdown BOM tables to [[parts]] TOML (printed to stdout)", config=False)
    s.add_argument("file")
    s = p("assemble", cmd_assemble, "the kit to collect and the assembly steps, from the guide the CAD wrote")
    s.add_argument("--json", action="store_true")
    s.add_argument("--reset", action="store_true", help="untick every collected line and done step first")
    s = p("collect", cmd_collect, "mark kit lines collected: item letters, BOM ids or tool names")
    s.add_argument("items", nargs="*")
    s.add_argument("--all", action="store_true", help="every line in the kit")
    s.add_argument("--undo", action="store_true", help="mark them not collected")
    s = p("step", cmd_step, "mark assembly steps done")
    s.add_argument("steps", nargs="+", type=int)
    s.add_argument("--undo", action="store_true", help="mark them not done")
    s = p("guide-pdf", cmd_guide_pdf, "write the assembly guide as a PDF booklet (needs Chrome or Chromium)")
    s.add_argument("-o", "--out", help="default: assembly-guide.pdf in the guide folder")
    s = p("import", cmd_import, "read a CAD design's bill of materials into bom.toml, printed parts as STLs")
    s.add_argument("tool", choices=("solidcraft",))
    s.add_argument("design", help="the saved design (.sc)")
    s.add_argument("--stl-dir", default="STL/solidcraft", help="where printed parts' STLs go (default STL/solidcraft)")
    s.add_argument("--no-stl", action="store_true", help="don't export the printed parts")
    s.add_argument("--dry-run", action="store_true", help="print the bom.toml block instead of writing it")
    s = p("guide", cmd_guide, "draw the assembly guide from a CAD design's exploded views named 'Step N: ...'")
    s.add_argument("tool", choices=("solidcraft",))
    s.add_argument("design", help="the saved design (.sc)")
    s.add_argument("-o", "--out", help="default: the project's guide folder")
    p("doctor", cmd_doctor, "check the install, the agent skill and (if there is one) bom.toml; include its output in bug reports")
    s = p("update", cmd_update, "upgrade cad-to-bom with uv and refresh the agent skill", config=False)
    s.add_argument("--skill-only", action="store_true", help="only refresh the agent skill")
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except (ValueError, tomllib.TOMLDecodeError) as e:
        sys.exit(f"cad-to-bom: {e}")


if __name__ == "__main__":
    main()
