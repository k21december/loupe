import re
import subprocess
import sys
from pathlib import Path

import openpyxl

from friday import demo

ROOT = Path(__file__).resolve().parents[1]


def test_demo_runs_the_session(tmp_path):
    out = demo.run(tmp_path)
    for reply in out["replies"]:
        assert len(re.split(r"(?<=[.?!])\s+", reply.strip())) <= 2, reply
    assert any("500 Ω" in r for r in out["replies"])
    assert "R2 open" in Path(out["report"]).read_text(encoding="utf-8")
    assert {"Sort 1", "Chart 1"} <= set(openpyxl.load_workbook(out["workbook"]).sheetnames)


def test_demo_command_leaves_the_real_folder_alone(tmp_path):
    env = {"HOME": str(tmp_path), "TMPDIR": str(tmp_path), "PATH": "/usr/bin:/bin"}
    done = subprocess.run([sys.executable, "-m", "friday.demo"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "Friday: Logged V_supply." in done.stdout and "report.md" in done.stdout
    assert not (tmp_path / "Friday").exists()
