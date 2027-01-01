"""The brief: spoken replies are at most two sentences, including hazard and queued-file cases."""
import re

import pytest

from friday.bench import Bench


def sentences(text):
    return len([s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s])


def part(name, kind, a, b, value):
    return dict(name=name, type=kind, a=a, b=b, value=value)


@pytest.mark.parametrize("volts", [10, 400])            # 400 V triggers the hazard warning
@pytest.mark.parametrize("locked", [False, True])       # a locked file adds the "queued" notice
def test_every_spoken_reply_is_two_sentences_at_most(tmp_path, volts, locked):
    b = Bench(tmp_path)
    if locked:
        (b.project.dir / "~$bench.xlsx").write_text("x")
    net = [part("V1", "V", "in", "gnd", volts), part("R1", "R", "in", "out", 1000),
           part("R2", "R", "out", "gnd", 1000)]
    desc = "mains supply" if volts > 50 else "divider"
    replies = [
        b.save_board(1, desc, netlist=net),
        b.stage_reading(1, "rail", volts, "V"), b.confirm_reading(),
        b.stage_reading(1, "x", 1, "V", source="camera", confidence="low"),
        b.calculate("average(a)", dict(a="V_rail"), "1"),
        b.average_last(5),                              # fewer readings than asked for
        b.view("V"), b.view("V", chart=True),
        b.diagnose(1, {"in": f"{volts} V", "out": f"{volts / 2} V"}),   # healthy
        b.diagnose(1, {"out": "0 V"}),                                  # several faults
        b.diagnose(1, {"in": "0 V", "out": "0 V"}),                     # one fault
        b.diagnose(1, {"out": f"{volts * 0.77} V"}),                    # nothing fits
        b.add_part(1, "resistor"), b.add_note(1, "n"), b.make_report(1), b.undo(),
    ]
    long = [r["say"] for r in replies if sentences(r["say"]) > 2]
    assert not long, "\n".join(long)
    if volts > 50:
        for i in (0, 1, 4, 5, 8, 9, 10, 11):
            assert replies[i]["say"].startswith("HAZARD"), replies[i]["say"]
            assert "no wiring steps" in replies[i]["say"] and "de-energize" in replies[i]["say"]
