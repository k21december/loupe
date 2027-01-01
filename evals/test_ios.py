"""The vendored phone app and channel: files the installer needs, names, credit, and leftovers of the trim.

These read the source only. They do not compile Swift: tools/build_ios.sh does that, on a Mac.
"""
import plistlib
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "ios" / "Loupe"
SWIFT = {p.name: p.read_text(encoding="utf-8") for p in APP.rglob("*.swift")}


def test_app_is_named_loupe():
    info = plistlib.loads((APP / "Info.plist").read_bytes())
    assert info["CFBundleDisplayName"] == "Loupe"
    assert "com.example.loupe" in (ROOT / "ios/Config/Base.xcconfig").read_text()
    assert '.loupe"' in (ROOT / "setup.sh").read_text()
    # friday.pair still makes claudevision:// links, so the app must still open them.
    assert "claudevision" in info["CFBundleURLTypes"][0]["CFBundleURLSchemes"]


def test_project_paths_exist():
    text = (ROOT / "ios/project.yml").read_text() + (ROOT / "ios/Config/Base.xcconfig").read_text()
    for path in re.findall(r"Loupe/[\w.-]+\.(?:plist|entitlements)", text):
        assert (ROOT / "ios" / path).is_file(), path


@pytest.mark.parametrize("gone", ["HomeAssistant", "ModeManager", "modeManager", "VisionMode", "WAVStreamPlayer",
                                  "wavStream", "hexToColor"])
def test_trimmed_code_has_no_references(gone):
    assert [name for name, text in SWIFT.items() if gone in text] == []


@pytest.mark.parametrize("kept", ["wakeWord", "captureFrame", "StartLoupeIntent", "PairLink", "uploadImage",
                                  "Pointing.pointsAtSomething"])
def test_kept_features_are_still_there(kept):
    assert any(kept in text for text in SWIFT.values())


@pytest.mark.parametrize("name", sorted(SWIFT))
def test_braces_balance(name):
    code = re.sub(r'"(?:\\.|[^"\\\n])*"|//.*', "", SWIFT[name])
    for pair in ("{}", "()", "[]"):
        assert code.count(pair[0]) == code.count(pair[1]), pair


def test_credit_and_license():
    for name in ("ios/LICENSE", "channel/LICENSE", "THIRD_PARTY_NOTICES.md"):
        assert "Copyright (c) 2026 MR Dula Solutions" in (ROOT / name).read_text(), name
    for name in ("README.md", "THIRD_PARTY_NOTICES.md"):
        text = (ROOT / name).read_text()
        assert "Nathan Bolda" in text and "mrdulasolutions" in text, name


@pytest.mark.parametrize("script", ["install_loupe.sh", "install_loupe_mac.sh", "install_mac.sh", "start.sh",
                                    "setup.sh", "tools/resign_phone_app.sh", "tools/build_ios.sh"])
def test_scripts_parse_and_run_directly(script):
    assert subprocess.run(["bash", "-n", str(ROOT / script)]).returncode == 0
    assert (ROOT / script).stat().st_mode & 0o111, "not executable"


def test_installer_needs_no_second_clone():
    text = (ROOT / "install_loupe.sh").read_text()
    assert "setup.sh" in text and "git clone" not in text and "patches/" not in text
    assert (ROOT / "channel/server.ts").is_file() and (ROOT / "channel/bun.lock").is_file()
