import json

import pytest

from friday import wiring
from friday.bench import Bench
from friday.hw import draw


def parts(volts="9V", extra=()):
    return [{"ref": "BT1", "type": "battery", "value": volts, "a": "VCC", "b": "GND"},
            {"ref": "R1", "type": "resistor", "value": "10k", "a": "VCC", "b": "OUT"},
            {"ref": "D1", "type": "led", "value": "red", "a": "OUT", "b": "GND"}, *extra]


def save(bench, items, name="blink", description=""):
    folder = bench.project.dir / "hardware" / name
    folder.mkdir(parents=True)
    (folder / "spec.json").write_text(json.dumps(draw.to_spec(name, items, description)), encoding="utf-8")


@pytest.fixture
def guide(tmp_path):
    bench = Bench(tmp_path)
    bench.open_project("Wire")
    return wiring.Guide(bench)


def test_one_step_at_a_time_supply_last(guide, tmp_path):
    save(guide.bench, parts())
    out = guide.start()
    assert "9 volts" in out["say"] and out["step"] == 1 and "leave it off" in out["say"]
    said = [out["say"]]
    while not out.get("finished"):
        out = guide.step_done("voice")
        said.append(out["say"])
    text = " ".join(said)
    assert "Put R1, the 10k, from the red plus rail to row 10" in text
    assert "long leg in row 10, short leg in the blue minus rail" in text
    assert text.index("Put D1") < text.index("Now connect the 9V supply")
    assert guide.status()["say"].startswith("We're not wiring")


def test_photo_checking(guide, tmp_path):
    save(guide.bench, parts())
    guide.start()
    photo = tmp_path / "p.jpg"
    photo.write_bytes(b"x")
    assert "Get closer" in guide.step_done("photo", photo_path=str(photo))["say"]
    wrong = guide.step_done("photo", False, "R1 in row 11", str(photo))
    assert wrong["step"] == 1 and "row 11" in wrong["say"]
    right = guide.step_done("photo", True, "", str(photo))
    assert right["step"] == 2 and "Looks right in the photo" in right["say"]
    assert list((guide.bench.project.dir / "photos").glob("wiring-*.jpg"))
    with pytest.raises(ValueError):
        guide.step_done("photo", True, "", str(tmp_path / "missing.jpg"))


@pytest.mark.parametrize("items, description", [
    (parts("120V"), ""), (parts("48V"), ""), (parts("9V"), "runs from mains"), (parts("3.7V lipo"), ""),
    (parts("18650"), ""), (parts("9V", [{"ref": "C1", "type": "capacitor", "value": "4700uF",
                                         "a": "VCC", "b": "GND"}]), ""),
])
def test_no_steps_for_hazards(guide, items, description):
    save(guide.bench, items, description=description)
    out = guide.start()
    assert out["hazard"] and out["say"].startswith("HAZARD") and "step" not in out
    assert not guide.path.exists()


def test_unknown_voltage_is_asked(guide):
    save(guide.bench, parts(""))
    with pytest.raises(ValueError, match="voltage"):
        guide.start()
    assert "5 volts" in guide.start(supply_volts=5)["say"]


def test_from_a_saved_netlist_and_no_schematic(guide):
    with pytest.raises(ValueError, match="no schematic"):
        guide.start()
    guide.bench.save_board("8", netlist=[{"name": "V1", "type": "V", "a": "in", "b": "0", "value": 5},
                                         {"name": "R1", "type": "R", "a": "in", "b": "0", "value": 1000}])
    out = guide.start()
    assert out["source"] == "board 8" and "5 volts" in out["say"]
    assert "from the red plus rail to the blue minus rail" in guide.step_done("voice")["say"]


def test_full_row_gets_a_jumper():
    spec = draw.to_spec("many", [{"ref": f"R{i}", "type": "resistor", "value": "1k", "a": "N", "b": f"M{i % 2}"}
                                 for i in range(1, 8)])
    assert any("jumper from row" in s["text"] for s in wiring.plan(wiring.from_spec(spec)))
