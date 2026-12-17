"""SolidCraft as a CAD source. The unit tests need nothing; the end-to-end ones run the example design through
solidcraft-cli and skip without it."""

import json
import pathlib
import shutil
import tomllib

import pytest

from cad_to_bom import solidcraft as sc
from cad_to_bom.project import Project

EXAMPLE = pathlib.Path(__file__).resolve().parents[1] / "examples" / "solidcraft" / "spool-holder"


def row(**kw):
    base = {"part_number": "", "description": "", "definition": "", "material": "", "finish": "",
            "bom_type": "normal", "count": 1, "components": [1]}
    return {**base, **kw}


def test_classify():
    assert sc.classify(row(part_number="ISO 4762 M4x16", description="Socket head cap screw M4x16",
                           material="Steel")) == ("bought", "fasteners", "")
    assert sc.classify(row(part_number="608", description="Deep groove ball bearing 608"))[:2] == ("bought", "bearings")
    assert sc.classify(row(part_number="FOOT", description="Rubber foot", bom_type="purchased"))[:2] == ("bought", "parts")
    assert sc.classify(row(description="Upright", material="PETG"))[:2] == ("printed", "printed")
    assert sc.classify(row(description="Plate", material="Aluminium 6061"))[:2] == ("bought", "made")


def test_ids_specs_and_names():
    r = row(part_number="ISO 4762 M4x16", description="Socket head cap screw M4x16", material="Steel")
    assert sc.part_id(r) == "iso-4762-m4x16"
    assert sc.specs(r) == {"thread": "M4", "length_mm": 16, "material": "Steel", "part_number": "ISO 4762 M4x16"}
    p = row(description="Spool hub", material="PLA")
    assert sc.stl_stem(p) == "Spool_hub"
    # the id cad-to-bom gives the printed part made from Spool_hub.stl
    assert sc.bom_id(p) == "printed-printed-spool-hub"


def test_block_groups_printed_by_material_and_is_valid_toml(tmp_path):
    rows = [row(part_number="ISO 4762 M4x16", description="Socket head cap screw M4x16", count=4),
            row(description="Base plate", material="PETG"), row(description="Spool hub", material="PLA", count=2)]
    text = sc.block("design.sc", rows, "STL/solidcraft")
    c = tomllib.loads(text)
    assert c["parts"][0]["qty"] == 4 and c["parts"][0]["section"] == "fasteners"
    assert {g["material"]: g["qty"] for g in c["printed"]} == {"PETG": {"Base_plate": 1}, "PLA": {"Spool_hub": 2}}


def test_write_block_replaces_only_its_own_block(tmp_path):
    cfg = tmp_path / "bom.toml"
    cfg.write_text('title = "X"\n\n[[parts]]\nname = "hand-written"\n', encoding="utf-8")
    sc.write_block(cfg, sc.block("d.sc", [row(description="Foot", bom_type="purchased", part_number="F1")], "STL"))
    sc.write_block(cfg, sc.block("d.sc", [row(description="Foot", bom_type="purchased", part_number="F1", count=4)],
                                 "STL"))
    text = cfg.read_text(encoding="utf-8")
    assert text.count(sc.BEGIN) == 1 and "hand-written" in text
    c = tomllib.loads(text)
    assert [(p["name"], p.get("qty", 1)) for p in c["parts"]] == [("hand-written", 1), ("Foot", 4)]


def test_parse_step():
    assert sc.parse_step("Step 3: Fit the motor [iso_back_left] | Cable to the left.") == \
        (3, "Fit the motor", "Cable to the left.", "iso_back_left")
    assert sc.parse_step("step 1 - Base") == (1, "Base", "", "iso")
    assert sc.parse_step("Exploded") is None
    assert sc._view("iso") == "iso"
    below = sc._view("below")
    assert below["direction"][2] > 0 and abs(sum(a * b for a, b in zip(below["direction"], below["up"]))) < 1e-9
    with pytest.raises(sc.SolidCraftError):
        sc._view("sideways")


def test_letters_and_points():
    assert [sc._letter(i) for i in (0, 25, 26, 27)] == ["A", "Z", "AA", "AB"]
    # arc flags are not points
    assert sc._points("M1 2L3 4A5 5 0 0 1 9 10Q1 1 2 2Z") == [(1, 2), (3, 4), (9, 10), (1, 1), (2, 2)]


def test_plan_starts_with_the_parts_no_step_adds():
    rows = {"plate": row(part_number="P", description="Plate", material="PETG"),
            "screw": row(part_number="ISO 4762 M3x8", description="Screw M3x8")}
    occ = {1: {"id": 1, "name": "plate:1", "bodies": ["B1"], "row": rows["plate"], "path": [1]},
           2: {"id": 2, "name": "screw:1", "bodies": ["B2"], "row": rows["screw"], "path": [2]},
           3: {"id": 3, "name": "screw:2", "bodies": ["B3"], "row": rows["screw"], "path": [3]}}
    info = {"occurrences": occ, "views": [
        {"name": "Step 2: Screws again", "moves": [["screw:2", [0, 0, 20]]]},
        {"name": "Step 1: Screws", "moves": [[2, [0, 0, 20]]]},
        {"name": "Exploded 1", "moves": []}]}
    p = sc.plan(info)
    assert [s["n"] for s in p["steps"]] == [1, 2]
    assert p["steps"][0]["moves"] == {1: [0.0, 0.0, 0.0], 2: [0.0, 0.0, 20.0]}
    assert p["steps"][0]["items"] == {"A": 1, "B": 1} and p["steps"][1]["items"] == {"B": 1}
    assert p["items"]["B"]["qty"] == 2
    with pytest.raises(sc.SolidCraftError, match="Step N"):
        sc.plan({"occurrences": occ, "views": []})


needs_cli = pytest.mark.skipif(sc.find_cli() is None, reason="solidcraft-cli not installed")


@needs_cli
def test_import_and_guide_from_the_example(tmp_path):
    shutil.copy(EXAMPLE / "spool-holder.sc", tmp_path)
    cfg = tmp_path / "bom.toml"
    cfg.write_text('title = "Spool holder"\n', encoding="utf-8")
    r = sc.import_design(cfg, tmp_path / "spool-holder.sc")
    assert sorted(f.name for f in r["stls"]) == ["Base_plate.stl", "Spool_hub.stl", "Upright.stl"]
    pr = Project(cfg, offline=True)
    items = {d["id"]: d for d in pr.items()[1]}
    assert items["iso-4762-m4x16"]["qty"] == 4 and items["printed-printed-upright"]["qty"] == 2
    doc = sc.write_guide(tmp_path / "spool-holder.sc", tmp_path / "guide")
    assert [len(s["items"]) for s in doc["steps"]] == [3, 1, 2, 1]
    bom = {i["id"]: i["bom"] for i in doc["items"]}
    assert set(bom.values()) <= set(items)  # every item points at a part the import made
    screw = next(i for i in doc["items"] if i["bom"] == "iso-4762-m4x16")
    assert screw["length_mm"] == 16 and (tmp_path / "guide" / screw["true_size"]).is_file()
    step = (tmp_path / "guide" / "step-02.svg").read_text(encoding="utf-8")
    assert sc.GREY in step and "stroke-dasharray" in step  # earlier parts grey, insertion lines dashed
    from cad_to_bom import assembly
    rep = assembly.report(pr)
    assert rep["progress"]["kit"] == 7 and not rep["problems"]
    assert json.loads((tmp_path / "guide" / "guide.json").read_text())["source"]["tool"] == "solidcraft"
