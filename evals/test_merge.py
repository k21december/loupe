"""tools/merge_into_mac.py on a small made-up repo: his changes survive, and a failure puts his folder back."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "tools/merge_into_mac.py"
V1 = "import os\n\n\ndef log():\n    return 1\n\n\ndef status():\n    return 'old'\n"
V2 = V1.replace("'old'", "'new'") + "\n\ndef feed():\n    return []\n"
HIS = V1.replace("import os\n", "import os\nimport texting\n")


def write(root, files):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


@pytest.fixture
def folders(tmp_path):
    release, his = tmp_path / "loupe", tmp_path / "friday"
    release.mkdir()

    def commit(files):
        write(release, files)
        subprocess.run(["git", "add", "-A"], cwd=release, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"],
                       cwd=release, check=True)

    subprocess.run(["git", "init", "-q"], cwd=release, check=True)
    commit({"friday/server.py": V1, "README.md": "one\n", "pytest.ini": "[pytest]\ntestpaths = evals\n"})
    shutil.copytree(release, his, ignore=shutil.ignore_patterns(".git"))
    write(release, {"tools/merge_into_mac.py": SCRIPT.read_text()})
    commit({"friday/server.py": V2, "README.md": "two\n", "friday/chat.py": "NEW = 1\n"})
    write(his, {"friday/server.py": HIS, "friday/texting.py": "SEND = 'ask first'\n", ".env": "KEY=his\n",
                "photos/a.jpg": "photo", "evals/test_texting.py": "def test_his():\n    assert True\n"})
    return release, his


def run(release, his):
    return subprocess.run([sys.executable, str(release / "tools/merge_into_mac.py"), str(his), "--python", sys.executable],
                          capture_output=True, text=True)


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def test_both_sides_survive_and_the_backup_is_exact(folders):
    release, his = folders
    before = snapshot(his)
    done = run(release, his)
    assert done.returncode == 0, done.stdout + done.stderr
    server = (his / "friday/server.py").read_text()
    assert "import texting" in server and "'new'" in server and "def feed" in server
    assert (his / "README.md").read_text() == "two\n" and (his / "friday/chat.py").is_file()
    assert (his / "friday/texting.py").is_file() and (his / ".env").read_text() == "KEY=his\n"
    assert snapshot(next(his.parent.glob("friday-backup-*"))) == before


def test_failing_tests_put_his_folder_back(folders):
    release, his = folders
    write(his, {"evals/test_texting.py": "import pathlib\n\n\ndef test_his():\n    assert not pathlib.Path('friday/chat.py').exists()\n"})
    before = snapshot(his)
    done = run(release, his)
    assert done.returncode != 0 and "back as it was" in done.stderr
    assert snapshot(his) == before


def test_same_lines_changed_keeps_both_and_says_so(folders):
    release, his = folders
    write(his, {"README.md": "his email notes\n"})
    done = run(release, his)
    assert done.returncode == 0, done.stdout + done.stderr
    assert (his / "README.md").read_text() == "his email notes\ntwo\n"
    assert "both kept, please read: 1\n  README.md" in done.stdout


def test_refuses_a_folder_that_is_not_friday(folders, tmp_path):
    release, _ = folders
    (tmp_path / "other").mkdir()
    done = run(release, tmp_path / "other")
    assert done.returncode != 0 and not list(tmp_path.glob("other-backup-*"))
