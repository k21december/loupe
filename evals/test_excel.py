"""His manual edits survive, and a locked file never loses a reading."""
import os
import zipfile

import openpyxl
import pytest
from openpyxl.chart import BarChart, Reference

from friday import store
from friday.bench import Bench


def log(b, value, name="node", unit="V", board=1):
    b.stage_reading(board, name, value, unit)
    return b.confirm_reading()


def values(b, sheet="Readings"):
    return [r["Value"] for _, r in store.rows(openpyxl.load_workbook(b.project.path)[sheet])]


def test_manual_edits_survive(tmp_path):
    b = Bench(tmp_path)
    log(b, 1.0)
    log(b, 2.0)
    wb = openpyxl.load_workbook(b.project.path)
    ws = wb["Readings"]
    ws["D2"] = 1.5                      # corrects a value
    ws["L1"], ws["L2"] = "My comment", "probe was loose"
    ws["L3"] = "=D2+D3"                 # his own formula
    mine = wb.create_sheet("My stuff")
    mine["A1"], mine["A2"] = 4, "=A1*2"
    chart = BarChart()
    chart.add_data(Reference(mine, min_col=1, min_row=1, max_row=1))
    mine.add_chart(chart, "C1")
    wb.save(b.project.path)

    log(b, 3.0)
    b.add_note(1, "after edit")
    b.view(chart=True)
    b.undo()

    wb = openpyxl.load_workbook(b.project.path)
    ws = wb["Readings"]
    assert (ws["D2"].value, ws["L2"].value, ws["L3"].value) == (1.5, "probe was loose", "=D2+D3")
    assert wb["My stuff"]["A2"].value == "=A1*2"
    assert len(wb["My stuff"]._charts) == 1 and len(wb["Chart 1"]._charts) == 1
    assert values(b) == [1.5, 2.0]
    assert b.average_last(5)["value"] == pytest.approx(1.75)  # uses his corrected number
    assert len(list(b.project.backups.glob("*.xlsx"))) >= 4


@pytest.mark.parametrize("lock", ["~$bench.xlsx", ".~lock.bench.xlsx#"])
def test_open_workbook_queues_everything(tmp_path, lock):
    b = Bench(tmp_path)
    log(b, 0.5)
    before = b.project.path.read_bytes()
    (b.project.dir / lock).write_text("x")
    replies = [log(b, v) for v in range(1, 11)]
    assert all("queued" in r["say"] for r in replies)
    assert [r["id"] for r in replies] == [f"V_meas.{n}" for n in range(2, 12)]
    assert b.project.path.read_bytes() == before
    assert b.average_last(3)["value"] == pytest.approx(9)  # queued readings are usable

    (b.project.dir / lock).unlink()
    again = Bench(tmp_path)              # also survives a restart
    assert again.project.flush() == 0
    again.project.flush()
    assert values(again) == [0.5, *range(1, 11)]


def test_permission_error_keeps_the_reading(tmp_path, monkeypatch):
    b = Bench(tmp_path)
    log(b, 1)
    real = os.replace

    def locked(src, dst):
        if str(dst).endswith(".xlsx"):
            raise PermissionError("locked by Excel")
        return real(src, dst)

    monkeypatch.setattr(os, "replace", locked)
    assert "queued" in log(b, 2)["say"]
    monkeypatch.setattr(os, "replace", real)
    assert b.project.flush() == 0 and values(b) == [1, 2]


def test_he_saves_while_friday_is_writing(tmp_path, monkeypatch):
    b = Bench(tmp_path)
    log(b, 1)
    real, fired = store.shutil.copy2, []

    def he_saves(src, dst):
        real(src, dst)
        if not fired:
            fired.append(1)
            wb = openpyxl.load_workbook(src)
            wb["Readings"]["L2"] = "typed mid-write"
            wb.save(src)

    monkeypatch.setattr(store.shutil, "copy2", he_saves)
    log(b, 2)
    assert openpyxl.load_workbook(b.project.path)["Readings"]["L2"].value == "typed mid-write"
    assert values(b) == [1, 2]


def test_crash_after_save_does_not_duplicate(tmp_path):
    b = Bench(tmp_path)
    log(b, 1)
    b.project.applied.unlink()
    assert b.project.flush() == 0 and values(b) == [1]


def test_damaged_file_and_torn_journal(tmp_path):
    b = Bench(tmp_path)
    log(b, 1)
    good = b.project.path.read_bytes()
    b.project.path.write_bytes(b"not a workbook")
    with open(b.project.journal, "a") as f:
        f.write('{"op_id": "torn')
    b.project.submit({"type": "add", "sheet": "Notes", "row": {"ID": "N1", "Board": "1", "Note": "kept"}})
    assert b.project.path.read_bytes() == b"not a workbook" and len(b.project.pending()) == 1
    b.project.path.write_bytes(good)
    assert b.project.flush() == 0


def test_refuses_to_destroy_a_text_box(tmp_path):
    b = Bench(tmp_path)
    log(b, 1)
    with zipfile.ZipFile(b.project.path, "a") as z:
        z.writestr("xl/drawings/drawing9.xml", "<xdr:wsDr><xdr:sp></xdr:sp></xdr:wsDr>")
    before = b.project.path.read_bytes()
    assert "queued" in log(b, 2)["say"]
    assert b.project.path.read_bytes() == before


def test_text_is_never_run_as_a_formula(tmp_path):
    b = Bench(tmp_path)
    b.add_note(1, '=HYPERLINK("http://x","y")\x07')
    log(b, 1, name="=1+1")
    log(b, 2)
    wb = openpyxl.load_workbook(b.project.path)
    assert wb["Notes"]["C2"].data_type == "s" and wb["Readings"]["C2"].data_type == "s"


def test_undo_confirm_and_memory(tmp_path):
    b = Bench(tmp_path)
    b.save_board(1, "voltage divider", left_off="measure Vout under load")
    b.stage_reading(1, "battery voltage", 8.31, "V")
    assert not b.project.path.exists() or values(b) == []   # nothing saved before yes
    b.confirm_reading()
    assert "8.31" in b.undo()["say"] and values(b) == []
    assert log(b, 2, name="battery voltage")["id"] == "V_battery.2"  # IDs are never reused
    memory = Bench(tmp_path).recall(1)
    assert memory["boards"][0]["Left off"] == "measure Vout under load"
    assert b.stage_reading(1, "x", 1, "V", source="camera", confidence="low")["staged"] is None
    with pytest.raises(ValueError):
        b.stage_reading(1, "x", 1, "blorps")
    assert b.stage_reading(1, "rail", 400, "V")["say"].startswith("HAZARD")


def test_photo_is_copied_and_datasheet_missing(tmp_path):
    b = Bench(tmp_path / "home")
    shot = tmp_path / "shot.jpg"
    shot.write_bytes(b"\xff\xd8fake")
    b.stage_reading(1, "vout", 3.3, "V", photo_path=str(shot), source="camera")
    shot.unlink()
    b.confirm_reading()
    photo = openpyxl.load_workbook(b.project.path)["Readings"]["I2"].value
    assert (b.project.dir / photo).read_bytes() == b"\xff\xd8fake"
    with pytest.raises(ValueError):
        b.datasheet_search(str(shot), "dropout")
    assert "nothing was sent" in b.save_draft("../../evil.txt", "hi")["say"]
    assert (b.project.dir / "drafts" / "evil.txt").exists()


def test_chart_shows_only_measured_points(tmp_path):
    b = Bench(tmp_path)
    log(b, 5)
    log(b, 9)
    b.view(chart=True)
    b.add_note(1, "rewrite")
    ws = openpyxl.load_workbook(b.project.path)["Chart 1"]
    series = ws._charts[0].series[0]
    assert not series.smooth and series.marker.symbol == "circle"
    assert ws["H1"].value is None and ws.column_dimensions["Z"].hidden
