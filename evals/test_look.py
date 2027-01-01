"""The shared look: one set of tokens in the dashboard, the phone app and the concept video, nothing from the network,
motion that can be turned off, and a pairing page that keeps its code on this computer."""
import http.client
import plistlib
import re
import threading
from pathlib import Path

import pytest

from friday import pair
from friday.dashboard import app

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "friday" / "dashboard" / "static"
NAMES = ("bg", "panel", "amber", "ink", "muted", "line")
TOKENS = {k: v.lower() for k, v in re.findall(r"--(\w+): (#[0-9a-fA-F]{6})", (STATIC / "tokens.css").read_text())}


def test_phone_app_uses_the_same_colors():
    theme = (ROOT / "ios/Loupe/Views/Theme.swift").read_text()
    app_colors = {k.lower(): f"#{v.lower()}" for k, v in re.findall(r"static let loupe(\w+) = Color\(hex: 0x(\w{6})\)", theme)}
    for name in (*NAMES, "warm", "fail"):
        assert app_colors[name] == TOKENS[name], name


def test_video_uses_the_same_colors():
    source = ROOT / "media/video/src/lib.jsx"
    if not source.is_file():
        pytest.skip("the video source is not in this checkout")
    line = re.search(r"export const C = \{(.*?)\}", source.read_text()).group(1)
    video = {k: v.lower() for k, v in re.findall(r"(\w+): '(#\w{6})'", line)}
    assert video == {k: TOKENS[k] for k in NAMES}


def test_nothing_comes_from_the_network():
    pages = [*STATIC.glob("*.*"), STATIC.parent / "pair.html"]
    for path in pages:
        found = set(re.findall(r"(?:https?:)?//[\w.-]+\.\w+", path.read_text(encoding="utf-8")))
        assert found <= {"http://www.w3.org"}, path.name


def test_motion_can_be_turned_off():
    for name in ("style.css", "pair.css"):
        css = (STATIC / name).read_text()
        assert re.search(r"prefers-reduced-motion: reduce\) \{\s*\*.*?animation: none !important", css, re.S), name
    script = (STATIC / "app.js").read_text()
    assert script.count(".animate(") == 1 and "if (!still.matches && ui.seen)" in script
    assert "accessibilityReduceMotion" in (ROOT / "ios/Loupe/Views/Theme.swift").read_text()


def test_phone_fonts_are_bundled():
    paths = re.findall(r"path: (\.\./\S+\.ttf)", (ROOT / "ios/project.yml").read_text())
    assert paths and all((ROOT / "ios" / p).is_file() for p in paths)
    info = plistlib.loads((ROOT / "ios/Loupe/Info.plist").read_bytes())
    assert info["UIAppFonts"] == [Path(p).name for p in paths]


def test_every_icon_exists():
    script = (STATIC / "app.js").read_text()
    icons = set(re.findall(r"^  (\w+): \"M", script, re.M))
    used = set(re.findall(r"\bicon\(\"(\w+)\"\)", script)) | set(re.findall(r"empty\(.*, \"(\w+)\"\)", script))
    assert len(used) > 6 and used <= icons


@pytest.fixture
def get(tmp_path):
    handler = app.make_handler(tmp_path, "secret", {"127.0.0.1"})
    server = app.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.closing = threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(path, **headers):
        link = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        link.request("GET", path, headers=headers)
        reply = link.getresponse()
        return reply.status, reply.read().decode()
    call.handler = handler
    yield call
    server.shutdown()
    server.server_close()


def test_pairing_page_never_prints_the_token(get, monkeypatch):
    pytest.importorskip("segno")
    monkeypatch.setattr(pair, "channel_token", lambda: "tok-1234567890")
    monkeypatch.setattr(pair, "lan_ip", lambda: "192.168.1.5")
    monkeypatch.setattr(pair, "tailscale_ip", lambda: None)
    status, page = get("/pair")
    assert status == 200 and "<svg" in page and "192.168.1.5" in page
    assert "tok-1234567890" not in page and "claudevision" not in page and "$" not in page


def test_pairing_page_says_what_is_wrong(get, monkeypatch):
    def down():
        raise RuntimeError("Can't pair: <no session>")
    monkeypatch.setattr(pair, "make_code", down)
    status, page = get("/pair")
    assert status == 200 and "&lt;no session&gt;" in page and "Try again" in page and "class=\"code\"" not in page


def test_pairing_page_is_for_this_computer_only(get, monkeypatch):
    monkeypatch.setattr(pair, "page", lambda: pytest.fail("made a code for another device"))
    monkeypatch.setattr(get.handler, "_local", lambda self: False)
    assert get("/pair", Cookie="loupe=secret")[0] == 403
    assert get("/pair")[0] == 401
