"""Friday's canned replies sound like a person, and the instruction examples keep to two sentences."""
import re
from pathlib import Path

import pytest

from friday.bench import Bench, spoken_fault

ROOT = Path(__file__).resolve().parents[1]


def sentences(text):
    return len([s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s])


@pytest.mark.parametrize("fault, said", [
    ("R2 open", "R2 is open"),
    ("R1 shorted", "R1 is shorted"),
    ("D1 installed backwards", "D1 is installed backwards"),
    ("V1 supply dead or unplugged", "V1 supply is dead or unplugged"),
    ("R1 is 10x too big", "R1 is 10x too big"),
])
def test_fault_labels_are_spoken_as_phrases(fault, said):
    assert spoken_fault(fault) == said


def test_read_back_asks_casually_and_logs_nothing(tmp_path):
    b = Bench(tmp_path)
    say = b.stage_reading(1, "supply", 4.98, "V")["say"]
    assert say == "Got it, 4.98 V for supply on board 1. Save it?"
    assert b.recall()["readings"] == []


def test_instruction_examples_are_short_and_never_say_safe():
    text = (ROOT / "visionclaude" / "CLAUDE.md").read_text(encoding="utf-8")
    spoken = re.findall(r'^> Friday: "(.*)"$', text, re.M)
    assert len(spoken) >= 5
    for line in spoken:
        assert sentences(line) <= 2 and not re.search(r"\bsafe\b", line, re.I), line


def test_persona_is_the_first_section_of_the_instructions():
    text = (ROOT / "visionclaude" / "CLAUDE.md").read_text(encoding="utf-8")
    persona = text.split("\n## ")[1]
    for must in ('"she"', "every session", "Words she uses", "Words she doesn't use", "> Friday:"):
        assert must in persona, must
