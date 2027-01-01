"""Renaming a logged reading ("call R5 I1"), and the migration over every project in the Friday folder."""
import json

import openpyxl
import pytest

from friday import chat, relabel, store
from friday.bench import Bench


def old_row(bench, item_id, name, value, unit):
    """An entry as the old build wrote it: an explicit R<n> ID and no Label."""
    bench.project.submit({"type": "add", "sheet": "Readings", "row": {
        "ID": item_id, "Board": "1", "Name": name, "Value": value, "Unit": unit, "Time": store.now()}})


def readings(bench):
    wb = openpyxl.load_workbook(bench.project.path)
    return {r["ID"]: r for _, r in store.rows(wb["Readings"])}


def formula(bench):
    wb = openpyxl.load_workbook(bench.project.path)
    return wb["Calculations"].cell(2, store.header(wb["Calculations"])["Result"]).value


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


def test_rename_r5_to_i1(bench):
    old_row(bench, "R5", "I1", 0.18, "mA")
    out = bench.rename_entry("r5", "I1")
    assert out["id"] == "I1" and "R5" in out["say"] and "I1" in out["say"]
    row = readings(bench)["I1"]
    assert (row["Label"], row["Component"], row["Value"]) == ("I1", "R1", 0.18)
    assert "R5" not in readings(bench)
    assert list(bench.project.backups.glob("*before-rename*"))


def test_rename_moves_calculations_and_later_logging(bench):
    old_row(bench, "R1", "voltage", 2, "V")
    old_row(bench, "R2", "current", 1, "mA")
    bench.calculate("v/i", {"v": "R1", "i": "R2"})
    bench.rename_entry("R1", "V1")
    bench.rename_entry("R2", "current through R1")
    assert 'MATCH("V1",' in formula(bench) and 'MATCH("I1",' in formula(bench)
    assert bench._result("CALC1")[0] == pytest.approx(2000)
    bench.stage_reading(1, "current through R1", 3, "mA")
    assert bench.confirm_reading()["id"] == "I1.2"
    bench.undo()
    assert list(readings(bench)) == ["V1", "I1"]


def test_rename_to_a_taken_label(bench):
    old_row(bench, "R1", "I1", 1, "mA")
    old_row(bench, "R2", "current", 2, "mA")
    bench.rename_entry("R1", "I1")
    out = bench.rename_entry("last", "I1")
    assert out["id"] == "I1.2" and "already" in out["say"]
    assert bench.rename_entry("I1.2", "I1")["id"] == "I1.2"


@pytest.mark.parametrize("item_id,to", [("R5", "V1"), ("R5", "R7"), ("R9", "I1"), ("R5", "")])
def test_rename_refuses(bench, item_id, to):
    old_row(bench, "R5", "I1", 0.18, "mA")
    with pytest.raises(ValueError):
        bench.rename_entry(item_id, to)
    assert list(readings(bench)) == ["R5"]


def test_rename_waits_for_a_closed_workbook(bench):
    old_row(bench, "R5", "I1", 0.18, "mA")
    lock = bench.project.dir / f"~${bench.project.path.name}"
    lock.write_text("")
    with pytest.raises(ValueError, match="close the workbook"):
        bench.rename_entry("R5", "I1")
    lock.unlink()
    assert bench.rename_entry("R5", "I1")["id"] == "I1"


def test_rename_drops_an_old_delete_button(bench):
    old_row(bench, "R5", "I1", 0.18, "mA")
    chat.propose_remove(bench.root, "bench", ["R5"])
    bench.rename_entry("R5", "I1")
    assert chat.pending(bench.root) == []


def test_chat_and_voice_offer_rename(tmp_path):
    from friday import voice

    class Tools:
        def tool(self):
            return lambda fn: fn

    bench = Bench(tmp_path)
    old_row(bench, "R5", "I1", 0.18, "mA")
    assert voice.register(Tools(), bench)["rename_entry"]("R5", "I1")["id"] == "I1"
    assert "rename_entry" in voice.INSTRUCTIONS
    assert "rename_entry" in chat.BENCH_TOOLS and "rename_entry" in chat.TYPED


def test_migrates_every_project_once(tmp_path):
    for name in ("Board 8", "Amp"):
        bench = Bench(tmp_path)
        bench.open_project(name)
        old_row(bench, "R5", "I1", 0.18, "mA")
    broken = tmp_path / "Broken"
    broken.mkdir()
    (broken / "Broken.xlsx").write_text("not a workbook")
    done, skipped = relabel.relabel_all(tmp_path)
    assert done == {"Amp": {"R5": "I1"}, "Board 8": {"R5": "I1"}} and list(skipped) == ["Broken"]
    assert relabel.relabel_all(tmp_path)[0] == {}
    journal = (tmp_path / "Amp" / "journal.jsonl").read_text()
    assert json.loads(journal.splitlines()[0])["row"]["ID"] == "I1"
