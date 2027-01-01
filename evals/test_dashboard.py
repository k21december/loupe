"""Loupe dashboard, feed and export, against real project folders in a temp directory."""
import io
import json
import threading
import urllib.error
import urllib.request
import zipfile

import openpyxl
import pytest
from PIL import Image

from friday import events, export, store
from friday.dashboard import app, data, sample

SECRET = "s3cret"


@pytest.fixture
def root(tmp_path):
    sample.load(tmp_path)
    return tmp_path


@pytest.fixture
def project(root):
    return store.Project(root, sample.NAME)


@pytest.fixture
def url(root):
    server = app.serve(root, "127.0.0.1", 0, SECRET, {"127.0.0.1", "localhost"})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.closing.set()
    server.shutdown()
    server.server_close()


def call(url, body=None, headers=None):
    request = urllib.request.Request(url, data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


POST = {"X-Loupe": "1"}
Q = "?project=SAMPLE%20Board%208"


def test_empty_root_shows_nothing_made_up(tmp_path):
    assert data.projects(tmp_path) == []
    assert events.status(tmp_path) == {"glasses": None, "friday": None}
    (tmp_path / "bench" / "photos").mkdir(parents=True)
    seen = data.project(tmp_path, "bench")
    assert seen["readings"] == seen["feed"] == seen["map"]["components"] == seen["designs"] == []


def test_sample_loads_labeled_and_removes(root):
    seen = data.project(root, sample.NAME)
    assert seen["sample"] and len(seen["readings"]) == 6 and len(seen["photos"]) == 2
    assert seen["calculations"][0]["result"] == "1.617 V"
    assert seen["map"]["source"] == "Friday's board mapping"
    sample.remove(root)
    assert data.projects(root) == []


def test_remove_only_touches_the_sample(tmp_path):
    (tmp_path / sample.NAME / "photos").mkdir(parents=True)
    with pytest.raises(ValueError):
        sample.remove(tmp_path)
    with pytest.raises(ValueError):
        sample.load(tmp_path)
    assert (tmp_path / sample.NAME / "photos").is_dir()


def test_undo_from_feed(project):
    events.undo(project, "Readings", "V_out.3")
    assert len(data.project(project.dir.parent, project.name)["readings"]) == 5
    with pytest.raises(ValueError):
        events.undo(project, "Readings", "V_out.3")
    with pytest.raises(ValueError):
        events.undo(project, "Boards", "8")


def test_status_goes_stale(tmp_path):
    events.set_status(tmp_path, glasses=True, friday="listening")
    assert events.status(tmp_path)["friday"] == "listening"
    (tmp_path / "status.json").write_text(json.dumps({"glasses": True, "glasses_at": "2020-01-01T00:00:00"}))
    assert events.status(tmp_path)["glasses"] is None


def test_map_falls_back_to_netlist_then_kicad(root):
    base = root / sample.NAME
    (base / "map.json").unlink()
    assert data.project(root, sample.NAME)["map"]["source"] == "saved netlist, board 8"
    other = root / "pcb only" / "hardware" / "node"
    other.mkdir(parents=True)
    (other / "spec.json").write_text(json.dumps({"parts": [
        {"ref": "R1", "symbol": "Device:R", "value": "5.1k", "pins": {"1": "CC1", "2": "GND"}}]}))
    (other / "report.json").write_text(json.dumps({
        "passed": False, "status": "NOT DONE: a check failed.", "folder": "/Users/someone/Friday",
        "checks": [{"name": "ERC", "ok": False, "detail": "1 errors"}]}))
    seen = data.project(root, "pcb only")
    assert seen["map"]["source"] == "KiCad design node"
    assert seen["designs"][0]["passed"] is False and seen["designs"][0]["checks"][0]["name"] == "ERC"


def test_export_keeps_formulas_and_adds_needed_readings(project):
    made = export.export(project, ["calculations"])
    book = openpyxl.load_workbook(made["file"])
    assert book.sheetnames == ["Readings", "Calculations"]
    formulas = [c.value for row in book["Calculations"] for c in row if str(c.value).startswith("=")]
    assert formulas and "MATCH" in formulas[0]


def test_export_zip_is_shareable(project):
    design = project.dir / "hardware" / "node"
    design.mkdir(parents=True)
    (design / "report.json").write_text('{"folder": "/Users/someone/Friday/x"}')
    (design / "schematic.pdf").write_bytes(b"%PDF-1.4")
    exif = Image.Exif()
    exif[0x010E] = "where I was"
    Image.new("RGB", (8, 8)).save(project.dir / "photos" / "gps.jpg", exif=exif)
    (project.dir / "photos" / "link.jpg").symlink_to("/etc/hostname")
    project.submit({"type": "add", "sheet": "Notes", "row": {
        "Board": "8", "Note": "saved at /home/someone/Friday/a.txt", "Time": store.now()}})
    made = export.export(project, ["notes", "schematics", "photos", "pcb"])
    with zipfile.ZipFile(made["file"]) as z:
        names = z.namelist()
        assert {"hardware/node/schematic.pdf", "hardware/node/report.json", "photos/gps.jpg"} <= set(names)
        assert "photos/link.jpg" not in names
        assert b"someone" not in z.read("hardware/node/report.json")
        assert not Image.open(io.BytesIO(z.read("photos/gps.jpg"))).getexif()
        book = openpyxl.load_workbook(io.BytesIO(z.read(f"{project.name}.xlsx")))
    assert book.sheetnames == ["Notes"]
    assert not any("someone" in str(c.value) for row in book["Notes"] for c in row)


def test_export_refuses_nothing_to_export(tmp_path):
    with pytest.raises(ValueError):
        export.export(store.Project(tmp_path, "new"))


def test_send_needs_a_known_recipient_and_a_yes(root, project):
    sent = []
    with pytest.raises(ValueError):
        export.prepare_send(project, "Ryan")
    (root / "contacts.json").write_text(json.dumps({"Ryan Lee": "ryan@example.com", "Ryan Wu": "wu@example.com"}))
    with pytest.raises(ValueError):
        export.prepare_send(project, "Ryan")
    draft = export.prepare_send(project, "Ryan Lee")
    assert "ryan@example.com" in draft["say"]
    for reply in ("no", "don't send it", "yes but not yet", ""):
        assert not export.confirm_send(project, draft["id"], reply, sent.append)["sent"]
    with pytest.raises(ValueError):
        export.confirm_send(project, "wrong", "yes, send it", sent.append)
    assert not sent
    assert export.confirm_send(project, draft["id"], "Yes, send it.", sent.append)["sent"]
    assert [d["to"] for d in sent] == ["ryan@example.com"]
    with pytest.raises(ValueError):
        export.confirm_send(project, draft["id"], "yes, send it", sent.append)
    assert "sent" in [e["kind"] for e in events.feed(project.dir)]


def test_server_serves_page_and_project(url):
    assert b"Loupe" in call(url + "/")[1]
    code, body = call(url + "/api/project" + Q)
    assert code == 200 and len(json.loads(body)["readings"]) == 6


def test_server_blocks_bad_requests(url, root):
    (root / "secret.txt").write_text("no")
    for path in ("../secret.txt", "/etc/passwd", ".loupe-sample", "../../etc/passwd"):
        assert call(url + f"/file{Q}&path={urllib.parse.quote(path, safe='')}")[0] == 404
    assert call(url + "/static/..%2F..%2Fstore.py")[0] == 404
    assert call(url + "/api/project?project=..")[0] == 400
    assert call(url + "/api/state", headers={"Host": "evil.example"})[0] == 403
    assert call(url + "/api/sample/remove", b"{}")[0] == 403  # no X-Loupe header
    assert data.projects(root)


def test_upload_accepts_only_images(url):
    good = io.BytesIO()
    Image.new("RGB", (4, 4)).save(good, "PNG")
    code, body = call(url + f"/api/upload{Q}&name=..%2F..%2Fboard.png", good.getvalue(), POST)
    saved = json.loads(body)["saved"]
    assert code == 200 and "/" not in saved and saved.endswith(".png")
    assert call(url + f"/api/upload{Q}&name=x.png", b"<script>", POST)[0] == 400
    assert call(url + f"/api/upload{Q}&name=x.html", good.getvalue(), POST)[0] == 400


def test_tailnet_needs_the_token(root):
    handler = app.make_handler(root, SECRET, {"127.0.0.1"})

    class Remote(handler):
        def _local(self):
            return False

    server = app.ThreadingHTTPServer(("127.0.0.1", 0), Remote)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        assert call(base + "/api/state")[0] == 401
        assert call(base + "/api/state?k=wrong")[0] == 401
        assert call(base + "/api/state", headers={"Cookie": f"loupe={SECRET}"})[0] == 200
        assert call(base + "/api/open" + Q, b"{}", {**POST, "Cookie": f"loupe={SECRET}"})[0] == 403
    finally:
        server.shutdown()
        server.server_close()
