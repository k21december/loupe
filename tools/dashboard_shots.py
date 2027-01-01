"""Screenshots and a short screen capture of the dashboard, from made-up data in a temporary folder.

  python3 tools/dashboard_shots.py OUT_DIR            # one PNG per screen
  python3 tools/dashboard_shots.py OUT_DIR --video    # capture.mp4 (needs ffmpeg)

Needs playwright and Chrome. It never opens your real projects, and the chat lines are written in, not asked.
"""
import base64
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from friday import chat, events, pair, store  # noqa: E402
from friday.bench import Bench  # noqa: E402
from friday.dashboard import app, sample  # noqa: E402

# The pairing page shows a made-up token and addresses, so the picture is safe to share.
pair.channel_token, pair.lan_ip, pair.tailscale_ip = lambda: "SAMPLE", lambda: "192.168.1.20", lambda: "100.64.0.9"
TABS = ["Map", "Readings", "Calculations", "Parts", "Files", "PCB"]


def board_picture(path):
    im = Image.new("RGB", (900, 560), "#0d0c0a")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((60, 40, 840, 520), 22, fill="#12291f", outline="#a29c91", width=3)
    for i in range(5):
        y = 130 + i * 70
        d.line([(170, y), (300, y), (340, y + 30), (560, y + 30), (600, y), (740, y)], fill="#ffb000", width=7)
    for box in ((90, 100, 170, 460), (420, 90, 480, 470), (740, 180, 800, 380)):
        d.rectangle(box, fill="#0a0a0a", outline="#2b2824", width=2)
    for x, y in ((90, 70), (810, 70), (90, 490), (810, 490)):
        d.ellipse((x - 13, y - 13, x + 13, y + 13), fill="#0a0a0a", outline="#ece7dc", width=4)
    im.save(path)


def seed_chat(root):
    if chat.history(root):
        return
    for role, text in (("you", "what's the voltage at Vout"),
                       ("friday", "V_OUT is 1.6 V, measured. The divider math says 1.61 V, so R1 and R2 look right.")):
        chat._append(chat.chat_dir(root) / "history.jsonl", {"role": role, "text": text, "time": store.now()})


def seed(root):
    name = sample.load(root)
    base = Path(root) / name
    design = base / "hardware" / "SAMPLE-divider"
    (design / "renders").mkdir(parents=True)
    board_picture(design / "renders" / "top.png")
    (design / "report.json").write_text(json.dumps({
        "status": "DRAFT for your review. Not ordered.", "passed": True,
        "checks": [{"name": "ERC", "ok": True, "detail": "Schematic check, 0 errors"},
                   {"name": "DRC", "ok": True, "detail": "Board rules check, 0 errors"}],
        "review": ["SAMPLE: check the connector pinout", "SAMPLE: check the resistor footprints"]}))
    (design / "bom.csv").write_text("SAMPLE\n")
    seed_chat(root)
    return name, base


def log_reading(root, name, label, value, unit):
    bench = Bench(root)
    bench.project = store.Project(root, name)
    bench.project.submit({"type": "add", "sheet": "Readings", "row": {
        "Board": "8", "Name": label, "Value": value, "Unit": unit, "Time": store.now(), "Source": "sample",
        "Confidence": 0.97}})


def start(root):
    server = app.serve(root, "127.0.0.1", 0, "screens", {"127.0.0.1", "localhost"})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}/"


def shots(browser, out):
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as bare:
        seed(root)
        url = start(root)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(url)
        page.wait_for_selector("#view svg")

        def snap(name):
            page.wait_for_timeout(1500)
            page.screenshot(path=out / f"{name}.png")

        snap("map")
        page.click(".toggle button >> nth=1")
        page.wait_for_selector(".stage image")
        snap("map-photo")
        for tab in TABS[1:]:
            page.click(f"#tabs button:has-text('{tab}')")
            snap(tab.lower())
        page.click("#export")
        snap("export")
        page.keyboard.press("Escape")
        page.click("#settings")
        page.wait_for_selector("#settings-dialog[open]")
        snap("settings")
        page.set_viewport_size({"width": 390, "height": 844})
        page.keyboard.press("Escape")
        page.click("#tabs button:has-text('Map')")
        snap("phone")
        page.set_viewport_size({"width": 1440, "height": 900})
        page.goto(start(bare))
        snap("empty")
        if page.request.get(url + "pair").ok:
            page.goto(url + "pair")
            snap("pair")


def video(browser, out):
    """Frames straight from Chrome, so text stays sharp."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        lab = folder / "projects"
        lab.mkdir()
        seed_chat(lab)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto(start(lab))
        cdp = page.context.new_cdp_session(page)
        frames = []

        def keep(event):
            path = folder / f"{len(frames):05}.jpg"
            path.write_bytes(base64.b64decode(event["data"]))
            frames.append((event["metadata"]["timestamp"], path))
            cdp.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

        cdp.on("Page.screencastFrame", keep)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 93})
        page.wait_for_timeout(1300)
        page.click("#load-sample")
        page.wait_for_timeout(2600)
        name, base = seed(lab)
        log_reading(lab, name, "Vout", 1.62, "V")
        page.wait_for_timeout(2000)
        events.log(base, "heard", "SAMPLE: log the current through R1")
        page.wait_for_timeout(1000)
        log_reading(lab, name, "I_R1", 0.34, "mA")
        page.wait_for_timeout(1900)
        for tab in TABS[1:]:
            page.click(f"#tabs button:has-text('{tab}')")
            page.wait_for_timeout(1200)
        page.click("#export")
        page.wait_for_timeout(900)
        page.check("#export-form input[value=photos]")
        page.wait_for_timeout(700)
        page.click("#do-export")
        page.wait_for_timeout(1500)
        page.keyboard.press("Escape")
        page.click("#settings")
        page.wait_for_timeout(1000)
        page.check("#set-highres")
        page.wait_for_timeout(900)
        page.keyboard.press("Escape")
        page.click("#tabs button:has-text('Map')")
        page.wait_for_timeout(700)
        page.mouse.move(420, 330)
        page.mouse.move(640, 390, steps=30)
        page.wait_for_timeout(1000)
        end = time.time()
        cdp.send("Page.stopScreencast")
        listing = folder / "frames.txt"
        times = [t for t, _ in frames] + [max(end, frames[-1][0] + 0.05)]
        listing.write_text("".join(f"file '{p}'\nduration {b - a:.4f}\n" for (a, p), b in zip(frames, times[1:])))
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-r", "30",
                        "-c:v", "libx264", "-crf", "23", "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(out / "capture.mp4")], check=True)
        print(f"{len(frames)} frames")


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        (video if "--video" in sys.argv else shots)(browser, out)
        browser.close()
    print(f"{out}: {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
