"""EE labels: each quantity gets its own letter, tied to the part or node it was measured on."""
import json

import openpyxl
import pytest

from friday import labels, store
from friday.bench import Bench
from friday.relabel import relabel


@pytest.mark.parametrize("name,unit,label,component", [
    # resistance
    ("R3", "kohm", "R3", "R3"), ("resistance of R3", "ohm", "R3", "R3"), ("resistor 3", "ohms", "R3", "R3"),
    ("R1 measured", "kohm", "R1", "R1"),
    # capacitance and charge
    ("capacitance of C2", "uF", "C2", "C2"), ("C1", "nF", "C1", "C1"),
    ("charge on C1", "coulomb", "Q1", "C1"), ("Q1", "coulomb", "Q1", "C1"),
    # current
    ("current through R3", "mA", "I3", "R3"), ("I3", "A", "I3", "R3"), ("current through D1", "mA", "I_D1", "D1"),
    ("supply current", "A", "I_supply", ""),
    # voltage across a part
    ("voltage across R3", "V", "V3", "R3"), ("V3", "V", "V3", "R3"), ("R2 voltage", "mV", "V2", "R2"),
    ("voltage across r 3", "V", "V3", "R3"), ("voltage across C1", "V", "V_C1", "C1"),
    ("voltage across Q1", "V", "V_Q1", "Q1"), ("voltage across LED1", "V", "V_LED1", "LED1"),
    # voltage at a node
    ("V_A", "V", "V_A", ""), ("VA", "V", "V_A", ""), ("node A", "V", "V_A", ""), ("pin 6", "V", "V_pin6", ""),
    ("voltage at pin 6", "V", "V_pin6", ""), ("supply voltage", "V", "V_supply", ""), ("Vout", "V", "V_out", ""),
    ("pin 6 of U1", "V", "V_U1_pin6", "U1"), ("voltage between R1 and R2", "V", "V_R1_R2", ""),
    # other parts and quantities
    ("inductance of L1", "mH", "L1", "L1"), ("resistance of L1", "ohm", "R_L1", "L1"),
    ("power in R3", "mW", "P_R3", "R3"), ("frequency at pin 3", "kHz", "f_pin3", ""),
])
def test_label(name, unit, label, component):
    assert labels.label_for(name, unit) == (label, component)


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


def log(bench, name, value, unit, board=1):
    bench.stage_reading(board, name, value, unit)
    return bench.confirm_reading()["id"]


def readings(bench):
    wb = openpyxl.load_workbook(bench.project.path)
    return [row for _, row in store.rows(wb["Readings"])]


def test_each_quantity_is_stored_with_its_part(bench):
    for name, value, unit in (("voltage across R3", 2.5, "V"), ("current through R3", 0.5, "mA"),
                              ("resistance of R3", 4.7, "kohm"), ("capacitance of C1", 10, "uF"),
                              ("charge on C1", 0.001, "coulomb"), ("pin 6", 3.3, "V")):
        log(bench, name, value, unit)
    got = [(r["ID"], r["Label"], r["Component"] or "", r["Unit"]) for r in readings(bench)]
    assert got == [("V3", "V3", "R3", "V"), ("I3", "I3", "R3", "mA"), ("R3", "R3", "R3", "kohm"),
                   ("C1", "C1", "C1", "uF"), ("Q1", "Q1", "C1", "coulomb"), ("V_pin6", "V_pin6", "", "V")]


def test_repeat_readings_and_latest_wins(bench):
    assert [log(bench, "voltage across R3", v, "V") for v in (1, 2)] == ["V3", "V3.2"]
    log(bench, "current through R3", 1, "mA")
    out = bench.calculate("v/i", {"v": "V3", "i": "i3"})
    assert out["id"] == "CALC1" and out["value"] == pytest.approx(2000) and "v = V3.2" in out["show_your_work"]
    assert bench.calculate("v*1", {"v": "v3.2"})["value"] == pytest.approx(2)
    bench.undo()  # I3
    bench.undo()  # V3.2
    assert bench.calculate("v*1", {"v": "V3"})["value"] == pytest.approx(1)
    assert log(bench, "voltage across R3", 4, "V") == "V3.3"  # a removed ID is never reused


def test_label_prefers_the_named_board(bench):
    log(bench, "voltage across R1", 1, "V", board=1)
    log(bench, "voltage across R1", 2, "V", board=2)
    assert bench.calculate("v*1", {"v": "V1"}, board=1)["value"] == pytest.approx(1)


def test_node_ids_ignore_case_like_excel(bench):
    assert log(bench, "V_A", 1, "V") == "V_A"
    assert log(bench, "node a", 2, "V") == "V_a.2"


def test_batch_and_formulas(bench):
    bench.stage_reading(photo_path=None, board=1, source="voice", readings=[
        {"name": "V3", "value": "2", "unit": "V", "confidence": 1},
        {"name": "V3", "value": "3", "unit": "V", "confidence": 1},
        {"name": "I3", "value": "1", "unit": "mA", "confidence": 1}])
    assert bench.confirm_reading()["ids"] == ["V3", "V3.2", "I3"]
    bench.calculate("v/i", {"v": "V3.2", "i": "I3"})
    wb = openpyxl.load_workbook(bench.project.path)
    formula = wb["Calculations"].cell(2, store.header(wb["Calculations"])["Result"]).value
    assert 'MATCH("V3.2",Readings!' in formula and 'MATCH("I3",Readings!' in formula


def test_relabel_old_project(bench):
    # Written the old way: explicit R and C IDs, no Label.
    for i, (name, value, unit) in enumerate((("voltage across R2", 6, "V"), ("current through R2", 2, "mA"),
                                             ("R1", 1, "kohm")), start=1):
        bench.project.submit({"type": "add", "sheet": "Readings", "row": {
            "ID": f"R{i}", "Board": "1", "Name": name, "Value": value, "Unit": unit, "Time": store.now()}})
    bench.project.submit({"type": "add", "sheet": "Calculations", "row": {
        "ID": "C1", "Board": "1", "Label": "resistance", "Expression": "v/i", "Unit": "Ω", "Time": store.now(),
        "Inputs": json.dumps({"v": {"ref": "R1", "si": 6, "unit": "V"}, "i": {"ref": "R2", "si": 0.002, "unit": "A"}})}})

    want = {"R1": "V2", "R2": "I2", "R3": "R1", "C1": "CALC1"}  # old R1 and new R1 are different rows
    assert relabel(bench.root, "bench") == want
    assert [r["ID"] for r in readings(bench)] == ["R1", "R2", "R3"]  # a dry run writes nothing
    assert relabel(bench.root, "bench", write=True) == want
    assert [(r["ID"], r["Component"]) for r in readings(bench)] == [("V2", "R2"), ("I2", "R2"), ("R1", "R1")]
    assert bench._result("CALC1")[0] == pytest.approx(3000)
    wb = openpyxl.load_workbook(bench.project.path)
    formula = wb["Calculations"].cell(2, store.header(wb["Calculations"])["Result"]).value
    assert 'MATCH("V2",' in formula and 'MATCH("I2",' in formula
    assert relabel(bench.root, "bench", write=True) == {}
    assert list(bench.project.backups.glob("*before-relabel*"))


def test_sample_project_uses_ee_labels(tmp_path):
    from friday.dashboard import data, sample
    sample.load(tmp_path)
    got = data.project(tmp_path, sample.NAME)
    assert [r["id"] for r in got["readings"]] == ["V_A", "V_out", "V_out.2", "R1", "R2", "V_out.3"]
    assert [(c["id"], c["result"]) for c in got["calculations"]][0][0] == "CALC1"
