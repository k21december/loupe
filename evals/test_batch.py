""""Log all the data you see": one frame, many readings, one yes, one undo."""
import asyncio
import json
import re
import sys
from pathlib import Path

import openpyxl
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from friday.bench import Bench

ROOT = Path(__file__).resolve().parents[1]


def item(name, value, unit, confidence=0.99, **more):
    return dict(name=name, value=value, unit=unit, confidence=confidence, **more)


FRAME = [item("meter reading", "4.98", "V"), item("supply voltage", "5.00", "V"),
         item("supply current", "0.12", "A")]


def sentences(text):
    return len([s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s])


def logged(bench):
    return [(r["ID"], r["Name"], r["Value"], r["Unit"]) for r in bench.recall()["readings"]]


def photo(tmp_path):
    path = tmp_path / "frame.jpg"
    path.write_bytes(b"not really a jpeg")
    return str(path)


def test_batch_is_logged_only_after_yes_with_one_photo(tmp_path):
    b = Bench(tmp_path / "home")
    out = b.stage_reading("8", readings=FRAME, photo_path=photo(tmp_path), source="camera")
    assert out["say"] == ("I see 4.98 V meter reading, 5.00 V supply voltage and 0.12 A supply current. "
                          "Log all three?")
    assert logged(b) == []
    assert b.confirm_reading()["say"] == "Logged V_meter, V_supply and I_supply."
    rows = b.recall()["readings"]
    assert [r["Value"] for r in rows] == [4.98, 5.0, 0.12]
    assert len({r["Photo"] for r in rows}) == 1 and rows[0]["Photo"]
    assert len(list((b.project.dir / "photos").iterdir())) == 1
    assert b.confirm_reading()["say"] == "There's nothing waiting to be saved."


@pytest.mark.parametrize("bad,why", [
    (item("supply current", "0.12", "A", confidence=0.5), "not sure enough"),
    (item("supply current", "0.12", "A", problem="glare"), "glare"),
    (item("supply current", None, "A", problem="cut off."), "cut off"),
    (item("supply current", "0.1?", "A"), "no clear number"),
    (item("supply current", "nan", "A"), "no clear number"),
    (item("supply current", "0.12", ""), "no unit visible"),
    (item("supply current", "3", "dBm"), "unit dBm"),
    ({"name": "supply current", "value": "0.12", "unit": "A"}, "no confidence score"),
    (item("supply current", "0.12", "A", confidence=95), "no confidence score"),
])
def test_doubtful_value_is_not_logged_and_he_hears_why(tmp_path, bad, why):
    b = Bench(tmp_path)
    say = b.stage_reading(8, readings=[FRAME[0], bad])["say"]
    assert "I can't read supply current" in say and why in say and "get closer" in say
    assert say.endswith("Log it?") and sentences(say) <= 2
    b.confirm_reading()
    assert logged(b) == [("V_meter", "meter reading", 4.98, "V")]


def test_nothing_readable_leaves_nothing_waiting(tmp_path):
    b = Bench(tmp_path)
    b.stage_reading(8, "older", 1, "V")
    out = b.stage_reading(8, readings=[item("meter", None, "V", problem="blurry")])
    assert out["staged"] is None and "get closer" in out["say"] and sentences(out["say"]) == 1
    b.confirm_reading()  # a stray "yes" must not log the older reading
    assert logged(b) == []
    assert "get closer" in b.stage_reading(8, readings=[])["say"]


def test_threshold_can_move_but_not_below_the_floor(tmp_path):
    b = Bench(tmp_path)
    mid = [item("meter", "1", "V", confidence=0.85)]
    assert b.stage_reading(1, readings=mid)["staged"] is None
    assert b.stage_reading(1, readings=mid, min_confidence=0.8)["staged"]
    low = [item("meter", "1", "V", confidence=0.3)]
    assert b.stage_reading(1, readings=low, min_confidence=0)["staged"] is None


def test_unclear_label_or_board_is_asked_not_logged(tmp_path):
    b = Bench(tmp_path)
    say = b.stage_reading(8, readings=[FRAME[0], item("display", "3.30", "V", question="which channel is it?")])["say"]
    assert "label for 3.30 V: which channel is it." in say and sentences(say) <= 2
    out = b.stage_reading(readings=FRAME)
    assert out["staged"] is None and out["say"] == "Tell me which board these are from."


def test_one_undo_removes_the_whole_batch_and_only_it(tmp_path):
    b = Bench(tmp_path)
    b.stage_reading(8, "before", 1, "V")
    b.confirm_reading()
    b.stage_reading(8, readings=FRAME)
    b.confirm_reading()
    assert b.undo()["say"] == "Removed that batch of three, V_meter, V_supply and I_supply."
    assert [r[0] for r in logged(b)] == ["V_before"]
    assert b.undo()["say"].startswith("Removed V_before,")
    b.stage_reading(8, "before", 1, "V")
    assert b.confirm_reading()["id"] == "V_before.2"  # IDs are never reused


def test_batch_waits_whole_while_the_workbook_is_open(tmp_path):
    b = Bench(tmp_path)
    lock = b.project.dir / "~$bench.xlsx"
    lock.write_text("x")
    b.stage_reading(8, readings=FRAME)
    say = b.confirm_reading()["say"]
    assert "queued" in say and sentences(say) <= 2
    assert not b.project.path.exists() and len(b.project.ops()) == 1
    lock.unlink()
    assert b.project.flush() == 0
    assert openpyxl.load_workbook(b.project.path)["Readings"].max_row == 4


def test_newest_list_or_reading_replaces_what_was_waiting(tmp_path):
    b = Bench(tmp_path)
    first = b.stage_reading(8, readings=FRAME)["staged"]
    b.stage_reading(8, readings=[item("meter reading", "4.89", "V")])
    with pytest.raises(ValueError):
        b.confirm_reading(first)
    b.stage_reading(8, "spoken", 2, "V")
    b.confirm_reading()
    assert logged(b) == [("V_spoken", "spoken", 2, "V")]
    b.stage_reading(8, readings=FRAME)
    b.cancel_reading()
    b.confirm_reading()
    assert len(logged(b)) == 1


def test_long_list_goes_to_a_file_and_hazard_comes_first(tmp_path):
    b = Bench(tmp_path)
    frame = FRAME + [item("generator frequency", "1.000", "kHz"), item("rail", "120", "V"),
                     item("scope", None, "V", problem="Glare. Too bright.")]
    say = b.stage_reading(8, readings=frame)["say"]
    assert say.startswith("HAZARD") and sentences(say) <= 2
    assert "I see 5 readings, starting 4.98 V meter reading and 5.00 V supply voltage" in say
    assert say.endswith("Log all five?")
    text = (b.project.dir / "drafts" / "batch.md").read_text(encoding="utf-8")
    assert "generator frequency = 1 kHz" in text and "scope: Glare" in text


def test_batch_through_the_mcp_server(tmp_path):
    async def session():
        params = StdioServerParameters(command=sys.executable, args=["-m", "friday.server"], cwd=str(ROOT),
                                       env={"FRIDAY_HOME": str(tmp_path), "PYTHONPATH": str(ROOT)})
        async with stdio_client(params) as (read, write), ClientSession(read, write) as s:
            await s.initialize()

            async def call(tool, **args):
                return json.loads((await s.call_tool(tool, args)).content[0].text)

            return (await call("stage_reading", board="8", readings=FRAME), await call("confirm_reading"),
                    await call("undo"), await call("stage_reading", board="8"))

    staged, confirmed, undone, incomplete = asyncio.run(session())
    assert staged["say"].endswith("Log all three?")
    assert confirmed["ids"] == ["V_meter", "V_supply", "I_supply"]
    assert "batch of three" in undone["say"]
    assert incomplete["error"]
