import json

import pytest

from friday.hw import boardmap


def part(ref="R1", confidence=0.95, **more):
    return {"ref": ref, "type": "resistor", "value": "1k", "confidence": confidence, "pins": {"1": "IN"}, **more}


def test_unsure_parts_are_reported_and_updates_merge(tmp_path):
    assert boardmap.save(tmp_path, [part(), part("R2", 0.5)]) == ["R2"]
    assert boardmap.save(tmp_path, [part("R2", 0.97)]) == []
    saved = json.loads((tmp_path / "map.json").read_text())["components"]
    assert [c["ref"] for c in saved] == ["R1", "R2"] and saved[1]["confidence"] == 0.97


def test_confidence_is_required(tmp_path):
    with pytest.raises(ValueError):
        boardmap.save(tmp_path, [part(confidence=None)])
    assert not (tmp_path / "map.json").exists()


def test_only_real_photos_are_copied(tmp_path):
    secret = tmp_path / "token"
    secret.write_text("x")
    with pytest.raises(ValueError):
        boardmap.save(tmp_path, [part(photo=str(secret))])
