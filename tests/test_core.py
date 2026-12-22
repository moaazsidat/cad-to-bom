import json
import pathlib
import shutil
import threading
import urllib.request

import pytest

from cad_to_bom import mesh
from cad_to_bom.cli import main
from cad_to_bom.project import Project, qty_num, qty_unit, spec_diff

EXAMPLE = pathlib.Path(__file__).parents[1] / "examples" / "text-to-cad" / "desk-lamp"
FX = '\n[fx]\nrates = { CAD = 1.40, GBP = 0.80, EUR = 0.90 }\n'


@pytest.fixture
def proj(tmp_path):
    d = tmp_path / "p"
    shutil.copytree(EXAMPLE, d)
    (d / "bom.toml").write_text((d / "bom.toml").read_text().split("[fx]")[0] + FX)
    return Project(d / "bom.toml", offline=True)


def item(r, name):
    return next(i for i in r["items"] if i["name"].startswith(name))


def test_mesh_box(tmp_path):
    p = tmp_path / "b.stl"
    mesh.write_box_stl(p, 10, 20, 30)
    s = mesh.stats(p)
    assert s["bbox"] == [30, 20, 10] and s["volume_cm3"] == 6.0 and s["triangles"] == 12


def test_qty():
    assert qty_num(4) == 4 and qty_num("2 + 1") == 3 and qty_num("~60") == 60 and qty_num("1 m") == 1
    assert qty_num("—") is None
    assert qty_unit("~375 g") == "g" and qty_unit("1 m") == "m" and qty_unit("4") == "" and qty_unit("2 pcs") == "pcs"
    assert qty_unit("4 + 2") == ""


def test_spec_diff():
    want = {"thread": "M3", "length_mm": 10}
    assert spec_diff(want, {"thread": "m3", "length_mm": 10.0}) == []
    d = {x["key"]: x for x in spec_diff(want, {"length_mm": 12})}
    assert d["length_mm"]["got"] == 12 and d["thread"]["got"] is None


def test_items_and_costs(proj):
    r = proj.report()
    clip = item(r, "cable clip")
    assert clip["kind"] == "printed" and clip["qty"] == 3 and clip["bbox"] == [20, 12, 6]
    screw = item(r, "M3 x 10")
    alt = next(l for l in screw["listings"] if l["role"] == "alt")
    assert alt["review"] and not alt["usable"] and {d["key"] for d in alt["diffs"]} == {"length_mm", "head"}
    # the unapproved alternative is cheaper but doesn't count; the original does: 1 pack of 100 for 4 screws
    assert screw["cost"]["market"] == "amazon.com" and screw["cost"]["line"] == pytest.approx(8.99)
    led = item(r, "LED")
    assert led["cost"]["line"] == pytest.approx(6.50 / 0.80) and led["cost"]["approx"]
    assert r["totals"]["all"] > 0 and r["totals"]["unpriced"] == 2


def test_units_and_buy(proj):
    t = proj.config.read_text()
    t = t.replace('qty = "1 m"\nname = "2-core cable, 0.5 mm²"',
                  'qty = "3 m"\nname = "2-core cable, 0.5 mm²"\n\n  [[parts.links]]\n  market = "amazon.com"\n  url = "https://example.com/cable-5m"\n  price = 7.0')
    t = t.replace('name = "Rubber foot, 12 mm"', 'name = "Rubber foot, 12 mm"\nbuy = 2\n\n  [[parts.links]]\n  market = "amazon.com"\n  url = "https://example.com/feet"\n  price = 3.0')
    proj.config.write_text(t)
    r = proj.report()
    assert item(r, "2-core")["cost"]["packs"] == 1 and item(r, "2-core")["cost"]["line"] == pytest.approx(7.0)
    assert item(r, "Rubber foot")["cost"]["line"] == pytest.approx(6.0)


def test_approve_alternative_and_change_resets(proj):
    sid = item(proj.report(), "M3 x 10")["id"]
    alt = next(l for l in item(proj.report(), "M3 x 10")["listings"] if l["role"] == "alt")
    proj.update(sid, {"verdict": {"id": alt["id"], "verdict": "approved"}})
    s = item(proj.report(), "M3 x 10")
    assert s["cost"]["market"] == "aliexpress" and s["flags"]["review"] == 0
    # editing the url makes it unverified again
    proj.update(sid, {"listing": {**{k: alt[k] for k in ("id", "market", "role", "price", "pack", "specs")}, "url": "https://example.com/other"}})
    assert item(proj.report(), "M3 x 10")["flags"]["review"] == 1


def test_status_note_currency(proj):
    sid = item(proj.report(), "Rubber foot")["id"]
    proj.update(sid, {"status": "ordered", "note": "in the drawer?"})
    r = proj.report("CAD")
    f = item(r, "Rubber foot")
    assert f["status"] == "ordered" and f["note"] == "in the drawer?" and r["currency"] == "CAD"
    with pytest.raises(ValueError):
        proj.update(sid, {"status": "lost"})
    with pytest.raises(ValueError):
        proj.update(sid, {"listing": {"market": "amazon.com", "url": "javascript:alert(1)"}})


def test_server(proj):
    from http.server import ThreadingHTTPServer
    from cad_to_bom.server import make_handler
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(proj))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        r = json.load(urllib.request.urlopen(base + "/api/project?cur=EUR"))
        assert r["currency"] == "EUR"
        clip = item(r, "cable clip")
        stl = urllib.request.urlopen(base + "/api/mesh?id=" + clip["id"]).read()
        assert len(stl) == 84 + 50 * 12
        req = urllib.request.Request(base + "/api/item", json.dumps({"id": clip["id"], "status": "have"}).encode(),
                                     {"Content-Type": "application/json"})
        assert json.load(urllib.request.urlopen(req))["status"] == "have"
        assert b"<title>" in urllib.request.urlopen(base + "/").read()
    finally:
        srv.shutdown()


def test_cli(proj, capsys):
    main(["summary", "-c", str(proj.config), "--offline"])
    assert "Total" in capsys.readouterr().out
    main(["list", "-c", str(proj.config), "--offline", "--listings"])
    assert "diff: " in capsys.readouterr().out


def test_import_md(tmp_path, capsys):
    md = tmp_path / "b.md"
    md.write_text("# Frame\n\n| Qty | Part | Notes |\n|---|---|---|\n| 4 | **M5 x 30** screw | stainless |\n| ~2 m | wire | |\n")
    main(["import-md", str(md)])
    out = capsys.readouterr().out
    assert 'name = "M5 x 30 screw"' in out and "qty = 4" in out and 'qty = "~2 m"' in out


def test_versions_in_sync():
    """VERSION, the package, the skill and every plugin manifest agree (scripts/sync_version.py writes them)."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "scripts" / "sync_version.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr or r.stdout


def test_skill_version_parse():
    from cad_to_bom.agent import skill_version
    assert skill_version("Written for `cad-to-bom==0.2.0`. Before") == "0.2.0"
    assert skill_version("nothing here") is None


def test_mcmaster_market():
    from cad_to_bom import markets
    m = markets.resolve("mcmaster")
    assert m["name"] == "McMaster-Carr" and m["currency"] == "USD"
    assert markets.search_url(m, "608 bearing") == "https://www.mcmaster.com/608%20bearing/"


def test_unknown_top_level_key(tmp_path):
    import pytest
    from cad_to_bom.project import Project
    (tmp_path / "bom.toml").write_text('title = "x"\n[[part]]\nname = "a"\nqty = 1\n')
    with pytest.raises(ValueError, match="did you mean 'parts'"):
        Project(tmp_path / "bom.toml", offline=True).cfg()


def test_unknown_nested_keys(tmp_path):
    import pytest
    from cad_to_bom.project import Project
    (tmp_path / "bom.toml").write_text('[[parts]]\nname = "a"\nqtty = 1\n[[parts.links]]\nmarket = "aliexpress"\n'
                                       'url = "https://x"\ncost = 2\n[[parts]]\nqty = 1\n')
    with pytest.raises(ValueError) as e:
        Project(tmp_path / "bom.toml", offline=True).cfg()
    m = str(e.value)
    assert "parts[0] (a): 'qtty'" in m and "did you mean 'price'" in m and "parts[1]: needs a name" in m


def test_builtin_flag_and_new_markets():
    from cad_to_bom import markets
    for mid, name in (("digikey", "DigiKey"), ("mouser", "Mouser")):
        m = markets.resolve(mid)
        assert m["name"] == name and m["builtin"] and "{q}" in m["search"]
    assert markets.resolve({"id": "mcmaster", "currency": "CAD"})["builtin"]
    assert not markets.resolve({"id": "lcsc", "currency": "USD", "search": "https://x/{q}"})["builtin"]


def _guide_project(tmp_path):
    import json
    (tmp_path / "bom.toml").write_text('title = "t"\n[[parts]]\nname = "M3 screw"\nqty = 4\n'
                                       '[[tools]]\nname = "2.5 mm hex key"\n')
    g = tmp_path / "guide"
    g.mkdir()
    (g / "step-01.svg").write_text("<svg/>")
    (g / "guide.json").write_text(json.dumps({
        "title": "Guide", "steps": [{"n": 1, "title": "Fit it", "note": "", "image": "step-01.svg",
                                     "items": [{"id": "A", "qty": 4}, {"id": "B", "qty": 1}]}],
        "items": [{"id": "A", "name": "screw", "bom": "parts-bought-m3-screw", "qty": 4, "icon": "item-A.svg"},
                  {"id": "B", "name": "washer", "bom": None, "qty": 1, "icon": "item-B.svg"}]}))
    from cad_to_bom.project import Project
    return Project(tmp_path / "bom.toml", offline=True)


def test_assembly_kit_and_steps(tmp_path):
    from cad_to_bom import assembly
    pr = _guide_project(tmp_path)
    r = assembly.report(pr)
    kinds = {k["item"] or k["name"]: k["kind"] for k in r["kit"]}
    assert kinds == {"A": "bought", "B": "other", "2.5 mm hex key": "tool"}
    assert r["progress"] == {"collected": 0, "kit": 3, "done": 0, "steps": 1, "missing": 1}
    keys = assembly.resolve_keys(r, ["A", "B", "2.5 mm hex key"])
    assembly.update(pr, {"collect": keys, "value": True})
    assembly.update(pr, {"done": 1, "value": True})
    r = assembly.report(pr)
    assert r["progress"]["collected"] == 3 and r["steps"][0]["done"]
    # collecting is separate from the BOM's ordering status
    assert pr.report()["items"][0]["status"] == "todo"
    assert assembly.guide_file(pr, "step-01.svg") and not assembly.guide_file(pr, "../bom.toml")
    assembly.update(pr, {"reset": True})
    p = assembly.report(pr)["progress"]
    assert p["collected"] == 0 and p["done"] == 0


def test_assembly_unknown_bom_id(tmp_path):
    import json
    from cad_to_bom import assembly
    pr = _guide_project(tmp_path)
    f = tmp_path / "guide" / "guide.json"
    g = json.loads(f.read_text())
    g["items"][0]["bom"] = "nope"
    f.write_text(json.dumps(g))
    assert "no BOM part 'nope'" in assembly.report(pr)["problems"][0]


def test_assembly_one_part_supplies_two_items(tmp_path):
    import json
    from cad_to_bom import assembly
    pr = _guide_project(tmp_path)
    f = tmp_path / "guide" / "guide.json"
    g = json.loads(f.read_text())
    g["items"][1].update(name="long screw", bom="parts-bought-m3-screw")
    f.write_text(json.dumps(g))
    kit = {k["item"]: k for k in assembly.report(pr)["kit"] if k["item"]}
    assert kit["A"]["name"] == "Screw" and kit["B"]["name"] == "Long screw"
    assert kit["A"]["from"] == "M3 screw" and kit["A"]["key"] != kit["B"]["key"]
    # the same item listed twice under one part still makes one line
    g["items"][1]["name"] = "screw"
    f.write_text(json.dumps(g))
    kit = [k for k in assembly.report(pr)["kit"] if k["item"]]
    assert len(kit) == 1 and kit[0]["qty"] == 5 and kit[0]["from"] is None


KIT_TOML = '''title = "t"
currency = "USD"
markets = ["amazon.com"]
[[kits]]
id = "springs"
name = "Spring assortment"
links = [{ market = "amazon.com", url = "https://example.com/s", price = 9.0 }]
[[parts]]
id = "pinch"
name = "Pinch spring"
kit = "springs"
specs = { wire_mm = 0.6 }
[[parts]]
id = "dancer"
name = "Dancer spring"
kit = "springs"
[[parts]]
id = "screw"
name = "M3 screw"
qty = 4
links = [{ market = "amazon.com", url = "https://example.com/m3", price = 1.0 }]
'''


def _kit_project(tmp_path):
    from cad_to_bom.project import Project
    (tmp_path / "bom.toml").write_text(KIT_TOML)
    return Project(tmp_path / "bom.toml", offline=True)


def test_kit_bought_once(tmp_path):
    pr = _kit_project(tmp_path)
    r = pr.report()
    it = {d["id"]: d for d in r["items"]}
    # both parts are listed, the kit's price counts once
    assert it["pinch"]["cost"]["line"] == 9.0 and it["dancer"]["cost"] == {**it["pinch"]["cost"], "line": 0.0, "shared": True}
    assert r["totals"]["all"] == 13.0
    assert it["pinch"]["kit"]["with"] == ["Dancer spring"] and it["pinch"]["listings"][0]["url"].endswith("/s")
    # the kit's listing isn't checked against one part's specs
    assert not it["pinch"]["flags"]["review"]
    # status set on one part is the kit's, so both move
    pr.update("pinch", {"status": "ordered"})
    it = {d["id"]: d for d in pr.report()["items"]}
    assert it["pinch"]["status"] == it["dancer"]["status"] == "ordered"
    # a listing added to a part goes on the kit
    pr.update("dancer", {"listing": {"market": "amazon.com", "url": "https://example.com/s2", "price": 7.0}})
    assert len(pr.report()["kits"][0]["listings"]) == 2


def test_kit_bought_each(tmp_path):
    pr = _kit_project(tmp_path)
    pr.update("springs", {"status": "ordered"})
    pr.update("pinch", {"order": "each"})
    r = pr.report()
    it = {d["id"]: d for d in r["items"]}
    assert r["kits"][0]["order"] == "each" and it["pinch"]["kit"]["order"] == "each"
    # the parts keep the kit's status, then go their own way
    assert it["pinch"]["status"] == it["dancer"]["status"] == "ordered"
    pr.update("pinch", {"status": "have", "listing": {"market": "amazon.com", "url": "https://example.com/p", "price": 2.0,
                                          "specs": {"wire_mm": 0.6}}})
    it = {d["id"]: d for d in pr.report()["items"]}
    assert it["pinch"]["status"] == "have" and it["dancer"]["status"] == "ordered"
    assert it["pinch"]["cost"]["line"] == 2.0 and it["dancer"]["cost"] is None
    # back to the kit: the part's own listing is kept for later
    pr.update("springs", {"order": "kit"})
    it = {d["id"]: d for d in pr.report()["items"]}
    assert it["pinch"]["cost"]["line"] == 9.0 and pr.state()["pinch"]["listings"]


def test_kit_unknown(tmp_path):
    import pytest
    from cad_to_bom.project import Project
    (tmp_path / "bom.toml").write_text(KIT_TOML.replace('kit = "springs"\nspecs', 'kit = "nope"\nspecs'))
    with pytest.raises(ValueError, match="kit 'nope' isn't in"):
        Project(tmp_path / "bom.toml", offline=True).report()
