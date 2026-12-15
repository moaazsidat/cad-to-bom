"""cad_to_bom.assembly_guide: the drawing half of assembly guides, kept here as a fallback for text-to-cad's
cad.assembly_guide. It needs build123d, which cad-to-bom itself never installs, so these skip without it."""

import json
from pathlib import Path

import pytest

pytest.importorskip("build123d")


def _parts():
    from build123d import Align, Box, Cylinder, Pos

    low = (Align.CENTER, Align.CENTER, Align.MIN)
    plate = Box(60, 40, 4, align=low)
    block = Pos(0, 0, 4) * Box(20, 20, 10, align=low)
    pins = [Pos(x, y, 4) * Cylinder(1.5, 20, align=low) for x in (-24, 24) for y in (-14, 14)]
    return plate, block, pins


def _guide():
    from cad_to_bom.assembly_guide import Guide

    plate, block, pins = _parts()
    guide = Guide("Test block", base=[plate])
    guide.step("Drop the block on", note="Square to the edges.").add(block, item="A", name="block", move=(0, 0, 40))
    step = guide.step("Pins in", view="iso-left")
    step.add(pins, item="B", name="pin 3x20", bom="pins-3x20", move=(0, 0, 30), true_size=True)
    return guide


def test_writes_steps_items_and_the_guide_json(tmp_path):
    from cad_to_bom.assembly_guide import assembly_guide

    out = tmp_path / "guide"
    written = assembly_guide(out=out)(_guide)()
    assert sorted(p.name for p in written) == ["guide.json", "item-A.svg", "item-B-1to1.svg", "item-B.svg",
                                               "step-01.svg", "step-02.svg"]
    doc = json.loads((out / "guide.json").read_text(encoding="utf-8"))
    assert [s["title"] for s in doc["steps"]] == ["Drop the block on", "Pins in"]
    assert doc["steps"][1]["items"] == [{"id": "B", "qty": 4}]
    pin = next(i for i in doc["items"] if i["id"] == "B")
    assert (pin["qty"], pin["bom"], pin["length_mm"]) == (4, "pins-3x20", 20.0)
    step = (out / "step-02.svg").read_text(encoding="utf-8")
    assert step.count(">B</text>") == 1
    assert step.count("<line x1=") - step.count('stroke-width="1.2"/>') == 4
    assert 'width="22.00mm"' in (out / "item-B-1to1.svg").read_text(encoding="utf-8")


def test_bytes_are_a_function_of_the_content(tmp_path):
    from cad_to_bom.assembly_guide import assembly_guide

    a, b = tmp_path / "a", tmp_path / "b"
    assembly_guide(out=a)(_guide)()
    assembly_guide(out=b)(_guide)()
    for f in sorted(a.iterdir()):
        assert f.read_bytes() == (b / f.name).read_bytes(), f.name


def test_a_later_step_is_drawn_against_what_came_before(tmp_path):
    from cad_to_bom.assembly_guide import Guide, _write

    plate, block, pins = _parts()
    g = Guide("g", base=[plate])
    g.step("block").add(block, item="A", move=(0, 0, 40))
    g.step("pins").add(pins[:1], item="B", move=(0, 0, 30))
    _write(g, tmp_path)
    grey = (tmp_path / "step-02.svg").read_text(encoding="utf-8").split('stroke="#a3a3a3"')
    assert len(grey[1]) + len(grey[2]) > 400


def test_refusals(tmp_path):
    from cad_to_bom.assembly_guide import Guide, _write

    plate, block, pins = _parts()
    g = Guide("g")
    with pytest.raises(ValueError, match="unknown view"):
        g.step("x", view="sideways")
    with pytest.raises(ValueError, match="needs a title"):
        g.step("  ")
    step = g.step("x")
    with pytest.raises(ValueError, match="1-3 letters"):
        step.add(block, item="A-1")
    with pytest.raises(ValueError, match="finite"):
        step.add(block, item="A", move=(0, 0, float("nan")))
    step.add(block, item="A", name="block")
    with pytest.raises(ValueError, match="two parts under one letter"):
        step.add(pins, item="A", name="pin")
    g.step("empty")
    with pytest.raises(ValueError, match="adds nothing"):
        _write(g, tmp_path / "e")
    with pytest.raises(TypeError, match="returns a Guide"):
        _write("not a guide", tmp_path / "n")
