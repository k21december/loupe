import pytest

from friday import chat
from friday.bench import Bench
from friday.voice_delete import VoiceDelete, said_yes


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


@pytest.fixture
def setup(tmp_path):
    bench = Bench(tmp_path)
    bench.open_project("Amp")
    logged = []  # whatever IDs the store hands out
    for name, value, board in (("VCC", 5, "8"), ("out", 2.5, "8"), ("tail", 1.2, "3")):
        bench.stage_reading(board, name, value, "V")
        logged.append(bench.confirm_reading()["id"])
    clock = Clock()
    return bench, VoiceDelete(bench, clock), clock, logged


def ids(bench):
    return sorted(r["ID"] for r in bench._rows("Readings"))


def later(clock):
    clock.t += 5


def test_reads_back_deletes_after_yes_logs_and_restores(setup):
    bench, voice, clock, (first, second, third) = setup
    say = voice.propose(ids=[second.lower()], board="Board 8")["say"]
    assert second in say and "2.5 V" in say and "board 8" in say and len(ids(bench)) == 3
    later(clock)
    voice.confirm("Yes, delete it.")
    assert ids(bench) == sorted([first, third])
    assert list((bench.root / ".trash").glob("*-Amp/removed-rows.json"))
    assert any(e["kind"] == "trashed" and second in e["text"] for e in chat.feed(bench.root, bench.project.dir))
    voice.restore()
    assert ids(bench) == sorted([first, second, third])


def test_last_reading(setup):
    bench, voice, clock, (first, second, third) = setup
    assert f"reading {third}," in voice.propose(last="reading")["say"]
    assert f"reading {second}," in voice.propose(last="readings", board="8")["say"]
    later(clock)
    voice.confirm("yeah go ahead")
    assert ids(bench) == sorted([first, third])


def test_last_calculation_and_note(setup):
    bench, voice, _, (first, second, _) = setup
    calc = bench.calculate("a - b", {"a": first, "b": second})["id"]
    bench.add_note("8", "hello")
    assert f"calculation {calc}," in voice.propose(last="calculation")["say"]
    assert "hello" in voice.propose(last="note")["say"]


@pytest.mark.parametrize("words", ["no", "no, don't", "yes... wait, no", "what?", "", "yesterday", "do not delete it"])
def test_anything_but_yes_keeps_it(setup, words):
    bench, voice, clock, logged = setup
    voice.propose(ids=[logged[0]])
    later(clock)
    voice.confirm(words)
    voice.confirm("yes")  # the proposal is gone after a refusal
    assert len(ids(bench)) == 3 and not chat.pending(bench.root)


def test_yes_variants():
    assert all(map(said_yes, ["Yes.", "yep", "Confirm", "do it", "yes please", "Yeah, remove it Friday"]))


def test_not_in_the_same_breath_and_not_much_later(setup):
    bench, voice, clock, logged = setup
    voice.propose(ids=[logged[0]])
    assert voice.confirm("yes").get("error") and len(ids(bench)) == 3
    clock.t += 600
    voice.confirm("yes")
    assert len(ids(bench)) == 3


def test_a_reading_staged_after_the_readback_stops_the_delete(setup):
    bench, voice, clock, logged = setup
    voice.propose(ids=[logged[0]])
    bench.stage_reading("8", "x", 1, "V")
    later(clock)
    voice.confirm("yes")
    assert len(ids(bench)) == 3 and not voice.waiting


def test_wrong_board_unknown_id_and_nothing_waiting(setup):
    bench, voice, clock, (_, _, third) = setup
    assert "board 3" in voice.propose(ids=[third], board="8")["say"]
    assert "nothing changed" in voice.propose(ids=["Z99"])["say"]
    later(clock)
    voice.confirm("yes")
    assert len(ids(bench)) == 3


def test_entry_or_part_is_asked_about(setup):
    bench, voice, _, (_, _, third) = setup
    bench.add_part("8", f"{third} resistor", "10k")
    part = bench._rows("Parts")[0]["ID"]
    out = voice.propose(ids=[third])
    assert part in out["say"] and not voice.waiting
    assert f"part {part}" in voice.propose(ids=[third], board="8")["say"]  # the reading is on board 3


def test_delete_clears_a_waiting_reading(setup):
    bench, voice, _, logged = setup
    bench.stage_reading("8", "x", 1, "V")
    voice.propose(ids=[logged[0]])
    assert not bench._staged()


def test_delete_the_open_project(setup):
    bench, voice, clock, _ = setup
    say = voice.propose(project="amp", whole_project=True)["say"]
    assert "whole project Amp" in say and "3 readings" in say
    later(clock)
    voice.confirm("yes")
    assert not (bench.root / "Amp").exists() and bench.project.name == "bench"
    voice.restore()
    assert (bench.root / "Amp" / "Amp.xlsx").is_file()
