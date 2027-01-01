import os
import shutil

import pytest

from friday.hw import draw

PARTS = [{"ref": "BT1", "type": "battery", "value": "9V", "a": "VCC", "b": "GND"},
         {"ref": "R1", "type": "resistor", "value": "10k", "a": "VCC", "b": "OUT"},
         {"ref": "D1", "type": "led", "value": "red", "a": "OUT", "b": "GND"}]


def test_spec_from_spoken_parts():
    spec = draw.to_spec("9 V LED!", PARTS)
    assert spec["name"] == "9 V LED" and spec["drawn"]
    led = spec["parts"][2]
    assert led["pins"] == {"2": "OUT", "1": "GND"}  # anode is KiCad pin 2
    with pytest.raises(ValueError, match="both ends"):
        draw.to_spec("x", [{"ref": "R1", "type": "resistor", "a": "VCC"}])
    with pytest.raises(ValueError, match="type"):
        draw.to_spec("x", [{"ref": "U1", "type": "microwave"}])


@pytest.mark.skipif(not (os.environ.get("LOUPE_KICAD_CLI") or shutil.which("kicad-cli")), reason="needs KiCad")
def test_kicad_draws_and_checks_it(tmp_path):
    report = draw.draw(draw.to_spec("led", PARTS), tmp_path)
    assert report["passed"], report
    folder = tmp_path / "hardware" / "led"
    assert (folder / "schematic.pdf").stat().st_size and (folder / "spec.json").is_file()


@pytest.mark.skipif(not (os.environ.get("LOUPE_KICAD_CLI") or shutil.which("kicad-cli")), reason="needs KiCad")
def test_a_floating_end_is_refused(tmp_path):
    with pytest.raises(ValueError, match="only reaches"):
        draw.draw(draw.to_spec("bad", PARTS[:2]), tmp_path)
