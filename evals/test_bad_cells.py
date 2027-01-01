"""What Excel itself shows after he clears or types over a reading, before Friday writes again."""
import datetime
import shutil

import openpyxl
import pytest

from friday.bench import Bench
from test_calcs import recalculated

pytestmark = pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice not installed")


def build(tmp_path):
    b = Bench(tmp_path)
    for name, value in (("open", 10), ("loaded", 5)):
        b.stage_reading(1, name, value, "V")
        b.confirm_reading()
    b.stage_reading(1, "load", 1, "kohm")
    b.confirm_reading()
    b.calculate("thevenin_resistance_loaded", dict(voc="V_open", vload="V_loaded", rload="R_load"))  # CALC1
    avg = b.calculate("average(a,b)", dict(a="V_open", b="V_loaded"))                # CALC2
    b.calculate("x * 2", dict(x=avg["id"]))                                             # CALC3
    b.calculate("max(a,b)", dict(a="V_open", b="V_loaded"))                             # CALC4
    b.view("V")
    return b


@pytest.mark.parametrize("cell,typed", [("D3", None), ("D3", "abc"), ("D3", "5"), ("D3", True),
                                        ("E3", "mV"), ("E3", None), ("E3", "bananas")])
def test_bad_input_shows_an_error_not_a_number(tmp_path, cell, typed):
    b = build(tmp_path)
    wb = openpyxl.load_workbook(b.project.path)
    wb["Readings"][cell].value = typed
    wb.save(b.project.path)
    out = recalculated(b.project.path, tmp_path)
    assert out["Readings"]["F3"].value == "#N/A"
    assert [out["Calculations"].cell(r, 6).value for r in range(2, 6)] == ["#N/A"] * 4
    assert out["Sort 1"]["D2"].value == "#N/A"  # the edited reading (5 V sorts first)
    assert out["Sort 1"]["D3"].value == 10      # the untouched one still works


def test_friday_writing_again_keeps_the_flag_and_accepts_a_fix(tmp_path):
    b = build(tmp_path)
    for typed, want in ((None, "#N/A"), (datetime.datetime(2026, 1, 1), "#N/A"), ("bananas", "#N/A"), (8, 9)):
        wb = openpyxl.load_workbook(b.project.path)
        wb["Readings"]["D3"].value = typed
        if typed == 8:  # the earlier date left a date format; Excel keeps it until reset
            wb["Readings"]["D3"].number_format = "General"
        wb.save(b.project.path)
        b.add_note(1, "trigger a write")
        out = recalculated(b.project.path, tmp_path)
        assert out["Calculations"]["F3"].value == want


def test_changed_unit_is_picked_up_at_the_next_write(tmp_path):
    b = build(tmp_path)
    wb = openpyxl.load_workbook(b.project.path)
    wb["Readings"]["E3"].value = "mV"
    wb.save(b.project.path)
    b.add_note(1, "trigger a write")
    assert recalculated(b.project.path, tmp_path)["Calculations"]["F3"].value == pytest.approx(5.0025)
