import pytest

from friday.bench import Bench
from friday.naming import infer


def part(ref, a="x", b="y", **extra):
    return {"ref": ref, "pins": {"1": a, "2": b}, **extra}


LED = part("D1", "OUT", "0", type="led")


@pytest.mark.parametrize("text, unit, parts, label, ref", [
    ("voltage across R3", "V", [part("R3")], "V3", "R3"),
    ("current through R3", "mA", [part("R3")], "I3", "R3"),
    ("R3", "kohm", [part("R3")], "R3", "R3"),
    ("R1 measured", "kohm", [part("R1")], "R1", "R1"),
    ("current through the LED", "mA", [LED, part("R1")], "I_D1", "D1"),
    ("voltage across the capacitor", "V", [part("C2")], "V_C2", "C2"),
    ("the resistance", "ohm", [part("R7")], "R7", "R7"),
    ("capacitance of C1", "uF", [], "C1", "C1"),
    ("charge on C1", "uC", [part("C1")], "Q1", "C1"),
    ("charge on C1", "uC", [part("C1"), part("Q1")], "Q_C1", "C1"),
    ("voltage across D2", "V", [part("D2")], "V_D2", "D2"),
])
def test_component_labels(text, unit, parts, label, ref):
    out = infer(text, unit, parts)
    assert (out["label"], out["ref"]) == (label, ref)


@pytest.mark.parametrize("text, label", [
    ("voltage at point A", "V_A"), ("VA", "V_A"), ("supply", "V_supply"), ("supply voltage", "V_supply"),
    ("input voltage", "V_in"), ("Vout", "V_out"), ("voltage at pin 6", "V_pin6"),
    ("voltage between A and B", "V_AB"), ("voltage at U1 pin 6", "V_U1_pin6"),
])
def test_named_points_make_no_component(text, label):
    out = infer(text, "V", [part("R1")])
    assert (out["label"], out["ref"], out["new"]) == (label, None, None)


@pytest.mark.parametrize("text, unit, parts, label, new", [
    ("current through the LED", "mA", [part("D1", type="diode")], "I_D2", "D2"),
    ("voltage across the transistor", "V", [], "V_Q1", "Q1"),
    ("the capacitor", "nF", [part("C1"), part("C3")][:0], "C1", "C1"),
    ("current through the inductor", "A", [], "I_L1", "L1"),
    ("voltage across the op amp", "V", [], "V_U1", "U1"),
    ("voltage across R5", "V", [part("R1")], "V5", "R5"),
])
def test_unknown_part_is_created_and_announced(text, unit, parts, label, new):
    out = infer(text, unit, parts)
    assert (out["label"], out["new"]) == (label, new)
    assert new in out["say"]


def test_ambiguous_asks_one_question():
    two = [part("R1", "pin6", "0"), part("R2", "pin6", "VCC"), part("R3")]
    for text, unit in (("voltage across the resistor near pin 6", "V"), ("resistor near pin 6", "kohm"),
                       ("current at pin 6", "mA")):
        out = infer(text, unit, two)
        assert out == {"question": out["question"]}
        assert "R1 or R2" in out["question"] and "R3" not in out["question"]


def test_pin_picks_the_only_neighbour_through_a_chip():
    parts = [{"ref": "U1", "pins": {"6": "TRIG"}}, part("R1", "TRIG", "0"), part("R2")]
    assert infer("current through the resistor near pin 6", "mA", parts)["label"] == "I1"
    assert infer("resistor near U1 pin 6", "kohm", parts)["label"] == "R1"


@pytest.mark.parametrize("unit", ["V", "mA", "uF", "mH", "uC", "W"])
def test_non_resistance_never_becomes_a_plain_r(unit):
    for text in ("reading", "it", "measured"):
        out = infer(text, unit, [part("R1"), part("R2")])
        assert not str(out.get("label", "")).startswith("R")


def test_no_target_asks_and_non_electrical_is_left_alone():
    assert "question" in infer("reading", "V", [part("R1")])
    assert infer("gate delay", "s") == {"label": None}
    assert infer("case temperature", "degC") == {"label": None}


def test_netlist_shape_and_supply_source():
    netlist = [{"name": "V1", "type": "V", "a": "VA", "b": "0", "value": 5},
               {"name": "R1", "type": "R", "a": "VA", "b": "0", "value": 1000}]
    assert infer("the resistor", "ohm", netlist)["label"] == "R1"
    assert infer("voltage across the resistor", "V", netlist)["label"] == "V1"


def test_logging_links_the_led_and_announces_a_new_one(tmp_path):
    bench = Bench(tmp_path)
    out = bench.stage_reading(1, "current through the LED", 5, "mA")
    assert "as I_D1, adding D1" in out["say"]
    assert bench.confirm_reading()["id"] == "I_D1"
    again = bench.stage_reading(1, "voltage across the LED", 2, "V")
    assert "V_D1" in again["say"] and "adding" not in again["say"]  # the same D1, not a new one
    assert bench.confirm_reading()["id"] == "V_D1"


def test_logging_asks_instead_of_guessing(tmp_path):
    bench = Bench(tmp_path)
    bench.save_board(1, netlist=[{"name": "R1", "type": "R", "a": "pin6", "b": "0", "value": 1000},
                                 {"name": "R2", "type": "R", "a": "pin6", "b": "VCC", "value": 1000}])
    bench.stage_reading(1, "supply", 5, "V")
    out = bench.stage_reading(1, "resistor near pin 6", 1, "kohm")
    assert out == {"say": "Which one, R1 or R2?", "staged": None}
    assert bench.confirm_reading()["say"] == "There's nothing waiting to be saved."


def test_batch_reuses_the_part_it_just_added(tmp_path):
    bench = Bench(tmp_path)
    out = bench.stage_reading(1, readings=[
        {"name": "voltage across the capacitor", "value": "3", "unit": "V", "confidence": 1},
        {"name": "the capacitor", "value": "10", "unit": "uF", "confidence": 1},
        {"name": "supply", "value": "5", "unit": "V", "confidence": 1}])
    assert "adding C1 as new" in out["say"]
    assert bench.confirm_reading()["ids"] == ["V_C1", "C1", "V_supply"]


@pytest.mark.parametrize("name, unit, label", [
    ("load", "kohm", "R_load"), ("load resistor", "ohm", "R_load_resistor"), ("R_load", "ohm", "R_load"),
    ("open circuit voltage", "V", "V_open_circuit"), ("battery voltage", "V", "V_battery"),
    ("supply", "V", "V_supply"), ("input voltage", "V", "V_in"), ("voltage at point A", "V", "V_A"),
])
def test_logging_keeps_his_own_names(tmp_path, name, unit, label):
    bench = Bench(tmp_path)
    bench.save_board(1, netlist=[{"name": "R1", "type": "R", "a": "x", "b": "0", "value": 1},
                                 {"name": "R2", "type": "R", "a": "x", "b": "y", "value": 1}])
    bench.stage_reading(1, name, 1, unit)
    assert bench.confirm_reading()["id"] == label
