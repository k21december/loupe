import json
import os
import shutil

import pytest

from friday.hw import demo_esp32, kilib, pipeline, spec

try:
    kilib.library_dir("SYMBOL")
    KICAD = True
except ValueError:
    KICAD = False
TOOLS = KICAD and all(os.environ.get(v) for v in ("LOUPE_KICAD_CLI", "LOUPE_FREEROUTING", "LOUPE_JAVA"))
needs_kicad = pytest.mark.skipif(not KICAD, reason="KiCad libraries not installed")


def test_parser_round_trip():
    text = '(a (b "x \\"y\\"") 1.5)'
    assert kilib.dump(kilib.parse(text)) == text


@pytest.mark.parametrize("name", ["../../etc:passwd", "Device", "a:b/c", ""])
def test_library_names_cannot_be_paths(name):
    with pytest.raises(ValueError):
        kilib.split(name)


def test_drc_error_fails_and_warning_does_not():
    bad = {"violations": [], "unconnected_items": [{"severity": "error", "description": "Missing"}]}
    assert not pipeline.verdict("DRC", bad)["ok"]
    assert pipeline.verdict("ERC", {"sheets": [{"violations": [{"severity": "warning"}]}]})["ok"]


def test_earlier_design_is_never_overwritten(tmp_path):
    assert pipeline.new_folder(tmp_path, "x") != pipeline.new_folder(tmp_path, "x")


def test_bom_cannot_hold_a_formula(tmp_path):
    pipeline.bom({"parts": [{"ref": "R1", "value": "=1+1", "footprint": "a:b"}]}, tmp_path / "b.csv")
    assert "'=1+1" in (tmp_path / "b.csv").read_text()


@needs_kicad
def test_pins_come_from_kicad():
    names = {p["number"]: p["name"] for p in kilib.pins("Regulator_Linear:AP2112K-3.3")}
    assert names["1"] == "VIN" and names["5"] == "VOUT"


@needs_kicad
def test_bad_design_lists_the_problem():
    design = demo_esp32.spec()
    design["parts"][1]["pins"]["99"] = "3V3"
    with pytest.raises(ValueError, match="has no pin 99"):
        spec.check(design)
    spec.check(demo_esp32.spec())


@pytest.mark.skipif(not TOOLS, reason="set the LOUPE_ tool paths to run a real board")
def test_demo_board_passes_erc_and_drc(tmp_path):
    report = pipeline.design(demo_esp32.spec(), tmp_path)
    assert report["passed"], json.dumps(report["checks"])
    assert report["status"].startswith("DRAFT")
    assert (tmp_path / "hardware" / "esp32c3-sht40" / "gerbers-DRAFT.zip").stat().st_size > 1000


@pytest.mark.skipif(not TOOLS, reason="set the LOUPE_ tool paths to run a real board")
def test_failing_erc_stops_before_layout(tmp_path):
    design = demo_esp32.spec()
    design["power_flags"] = []  # nothing drives VBUS or GND
    report = pipeline.design(design, tmp_path)
    assert not report["passed"] and report["status"].startswith("NOT DONE")
    assert not list((tmp_path / "hardware").rglob("*.kicad_pcb"))
