"""A calculation whose reading was later undone or deleted must not break the report or memory."""
import datetime
from pathlib import Path

import openpyxl
import pytest

from friday.bench import Bench


def setup(tmp_path):
    b = Bench(tmp_path)
    for name, value in (("open", 10), ("short", 5)):
        b.stage_reading(1, name, value, "V")
        b.confirm_reading()
    first = b.calculate("average(a,b)", dict(a="V_open", b="V_short"), board="1")
    b.calculate("x * 2", dict(x=first["id"]), board="1")  # a calculation built on that one
    return b


def undo(b):
    b.undo()


def delete_row(b):
    wb = openpyxl.load_workbook(b.project.path)
    wb["Readings"].delete_rows(3)
    wb.save(b.project.path)


@pytest.mark.parametrize("remove", [undo, delete_row])
def test_report_and_recall_after_reading_is_removed(tmp_path, remove):
    b = setup(tmp_path)
    remove(b)
    text = Path(b.make_report(1)["file"]).read_text()
    assert "b = V_short (missing: there is no V_short)" in text
    assert "a = V_open (10 V)" in text
    assert "x = CALC1 (can't recompute: there is no V_short)" in text  # the dependent one says so too
    assert text.count("gives **can't recompute: there is no V_short**") == 2
    assert all("can't recompute" in c["result_now"] for c in b.recall(1)["calculations"])
    b.make_report()  # and it keeps working


def test_cleared_value_cell(tmp_path):
    b = setup(tmp_path)
    wb = openpyxl.load_workbook(b.project.path)
    wb["Readings"]["D3"] = None  # V_short's Value only
    wb.save(b.project.path)
    text = Path(b.make_report(1)["file"]).read_text()
    assert "b = V_short (missing: V_short has no number in its Value cell)" in text
    assert text.count("gives **can't recompute: V_short has no number in its Value cell**") == 2
    assert b.average_last(5)["value"] == pytest.approx(10)  # the blank one is skipped
    assert b.view("V")["ids"] == ["V_open"]


@pytest.mark.parametrize("typed", [None, "abc", datetime.datetime(2026, 1, 1)])
def test_any_one_edited_cell_never_breaks_report_or_memory(tmp_path, typed):
    b = setup(tmp_path)
    b.save_board(1, "divider", left_off="here")
    b.add_part(1, "resistor", "1k")
    b.add_note(1, "note")
    good = b.project.path.read_bytes()
    cells = [(ws.title, c.coordinate) for ws in openpyxl.load_workbook(b.project.path)
             for row in ws.iter_rows(min_row=2) for c in row]
    broke = []
    for sheet, at in cells:
        b.project.path.write_bytes(good)
        wb = openpyxl.load_workbook(b.project.path)
        wb[sheet][at].value = typed
        wb.save(b.project.path)
        for action in (b.make_report, b.recall, b.average_last, b.view):
            try:
                action()
            except Exception as e:
                broke.append(f"{sheet}!{at} {action.__name__}: {type(e).__name__}: {e}")
    assert not broke, "\n".join(broke)
