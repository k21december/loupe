"""The meter scorer itself. The real photo test is still waiting for Krish's photos."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from meter_eval import score  # noqa: E402

TOOL = Path(__file__).resolve().parents[1] / "tools" / "meter_eval.py"


def test_scorer_counts_every_miss(tmp_path):
    (tmp_path / "labels.csv").write_text("file,value,unit\na.jpg,5,V\nb.jpg,1.5,kohm\nc.jpg,2,A\nd.jpg,3,V\n")
    (tmp_path / "predictions.csv").write_text("file,value,unit\na.jpg,5000,mV\nb.jpg,1.5,ohm\nc.jpg,,\n")
    r = score(tmp_path)
    assert (r["right"], r["wrong"], r["asked_or_missing"]) == (["a.jpg"], ["b.jpg"], ["c.jpg", "d.jpg"])


@pytest.mark.parametrize("count", [1, 7])
def test_reports_x_of_n_for_any_number_of_photos(tmp_path, count):
    rows = "".join(f"{i}.jpg,{i},V\n" for i in range(count))
    for name in ("labels.csv", "predictions.csv"):
        (tmp_path / name).write_text("file,value,unit\n" + rows)
    (tmp_path / "extra.jpg").write_bytes(b"x")
    run = subprocess.run([sys.executable, str(TOOL), str(tmp_path)], capture_output=True, text=True, check=True)
    assert f"read right: {count} of {count};" in run.stdout
    assert "not scored (no label): extra.jpg" in run.stdout


def test_duplicate_label_is_refused(tmp_path):
    (tmp_path / "labels.csv").write_text("file,value,unit\na.jpg,5,V\na.jpg,6,V\n")
    with pytest.raises(SystemExit):
        score(tmp_path)
