"""High-res photo mode. Photos are made here with Pillow; no glasses, iCloud or macOS is involved."""
import asyncio
import datetime as dt
import json
import os
import threading
import urllib.error
import urllib.request

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

from friday import chat, events, highres
from friday.bench import Bench
from friday.dashboard import app, data


def photo(path, size=(3024, 4032), make="Meta AI", model="Ray-Ban Meta Smart Glasses", taken=None,
          orientation=None, color="navy"):
    path.parent.mkdir(parents=True, exist_ok=True)
    exif = Image.Exif()
    if make:
        exif[271] = make
    if model:
        exif[272] = model
    exif[306] = (taken or dt.datetime.now()).strftime("%Y:%m:%d %H:%M:%S")
    if orientation:
        exif[274] = orientation
    exif[0x8825] = {1: "N", 2: (42.0, 21.0, 0.0)}  # a location
    Image.new("RGB", size, color).save(path, "JPEG", exif=exif)
    return path


@pytest.fixture
def root(tmp_path):
    Bench(tmp_path / "Friday").open_project("amp")
    (tmp_path / "Friday" / "amp").mkdir(exist_ok=True)
    return tmp_path / "Friday"


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "icloud"
    path.mkdir()
    return path


def turn_on(root, folder, **more):
    highres.save_settings(root, True, str(folder), **more)


def imported(root, name="amp"):
    return sorted((root / name / "photos").glob("hires-*"))


def test_off_by_default_and_takes_nothing(root, folder):
    photo(folder / "a.jpg")
    assert highres.settings(root)["highres"] is False
    assert highres.sync(root) == [] and not imported(root)
    facts, jpeg = highres.view(root / "amp", root)
    assert jpeg is None and "mode is off" in facts["say"]


def test_only_photos_that_arrive_after_turning_on(root, folder):
    photo(folder / "old.jpg")
    turn_on(root, folder)
    assert highres.sync(root) == []
    photo(folder / "new.jpg", color="red")
    [added] = highres.sync(root)
    assert added.parent == root / "amp" / "photos"
    assert highres.sync(root) == []  # once
    assert (folder / "new.jpg").is_file()  # the original stays
    with Image.open(added) as im:
        assert im.size == (3024, 4032)
        assert not im.getexif()  # no location, no camera details
    assert f"photos/{added.name}" in data.project(root, "amp")["photos"]
    assert any("High-res photo added" in e["text"] for e in events.feed(root / "amp"))


def test_off_then_on_again_skips_what_arrived_meanwhile(root, folder):
    turn_on(root, folder)
    highres.save_settings(root, highres=False)
    photo(folder / "while-off.jpg")
    highres.save_settings(root, highres=True)
    assert highres.sync(root) == []


def test_other_cameras_and_old_photos_are_left_alone(root, folder):
    turn_on(root, folder)
    photo(folder / "selfie.jpg", make="Apple", model="iPhone 15", color="red")
    photo(folder / "screenshot.jpg", make=None, model=None, color="green")
    photo(folder / "backfill.jpg", taken=dt.datetime.now() - dt.timedelta(days=30), color="white")
    assert highres.sync(root) == [] and not imported(root)
    assert highres.status(root)["skipped"]


def test_any_camera_for_a_glasses_only_folder(root, folder):
    turn_on(root, folder, any_camera=True)
    photo(folder / "untagged.jpg", make=None, model=None)
    assert len(highres.sync(root)) == 1


def test_photos_library_originals_and_subfolders(root, tmp_path):
    library = tmp_path / "Photos Library.photoslibrary"
    (library / "originals").mkdir(parents=True)
    turn_on(root, library)
    photo(library / "originals" / "A" / "A1.jpeg")
    photo(library / "derivatives" / "thumb.jpeg", color="red")
    assert len(highres.sync(root)) == 1


def test_half_synced_file_is_taken_once_complete(root, folder):
    turn_on(root, folder)
    whole = photo(folder.parent / "whole.jpg").read_bytes()
    (folder / "p.jpg").write_bytes(whole[:len(whole) // 2])
    assert highres.sync(root) == []
    assert "try again" in highres.status(root)["problem"]
    (folder / "p.jpg").write_bytes(whole)
    assert len(highres.sync(root)) == 1
    assert highres.status(root)["problem"] == ""


def test_same_photo_twice_is_one_import_and_links_are_ignored(root, folder, tmp_path):
    turn_on(root, folder)
    first = photo(folder / "a.jpg")
    (folder / "copy.jpg").write_bytes(first.read_bytes())
    os.symlink(photo(tmp_path / "elsewhere.jpg", color="red"), folder / "link.jpg")
    assert len(highres.sync(root)) == 1


def test_goes_to_the_project_used_last(root, folder):
    turn_on(root, folder)
    Bench(root).open_project("psu")
    Bench(root).project.dir.mkdir(exist_ok=True)
    photo(folder / "a.jpg")
    assert highres.sync(root)[0].parent == root / "psu" / "photos"


def test_rotated_photo_is_stored_upright(root, folder):
    turn_on(root, folder)
    photo(folder / "a.jpg", size=(4032, 3024), orientation=6)
    with Image.open(highres.sync(root)[0]) as im:
        assert im.size == (3024, 4032)


def test_bad_folders_are_refused(root, tmp_path):
    for bad in ("relative/path", "~", "/", str(root), str(tmp_path / "missing")):
        with pytest.raises(ValueError):
            highres.save_settings(root, True, bad)
    assert highres.settings(root)["highres"] is False


def test_view_zooms_at_full_resolution(root, folder):
    turn_on(root, folder)
    facts, jpeg = highres.view(root / "amp", root)
    assert jpeg is None and "capture button" in facts["say"]
    photo(folder / "a.jpg")
    facts, jpeg = highres.view(root / "amp", root)  # looks in the folder itself, no dashboard needed
    assert facts["say"].startswith("Using the high-res photo from ") and facts["size"] == [3024, 4032]
    import io
    assert max(Image.open(io.BytesIO(jpeg)).size) == highres.VIEW_EDGE
    facts, jpeg = highres.view(root / "amp", root, box=[0, 0, 0.25, 0.25])
    assert Image.open(io.BytesIO(jpeg)).size == (756, 1008)
    with pytest.raises(ValueError):
        highres.view(root / "amp", root, box=[0.5, 0, 0.2, 1])


def test_shrunk_copy_is_not_called_high_res(root, folder):
    turn_on(root, folder)
    photo(folder / "small.jpg", size=(768, 1024))
    facts, _ = highres.view(root / "amp", root)
    assert "not full resolution" in facts["say"]


def test_friday_says_which_picture(root, folder, tmp_path):
    frame = tmp_path / "frame.jpg"
    Image.new("RGB", (504, 896)).save(frame)
    bench = Bench(root)
    reading = dict(board="1", name="supply", value="5", unit="V", source="camera")
    assert bench.stage_reading(**reading, photo_path=str(frame))["say"].startswith("Got it")  # off: as before
    turn_on(root, folder)
    assert bench.stage_reading(**reading, photo_path=str(frame))["say"].startswith("From the live stream: ")
    blurry = bench.stage_reading(**reading, photo_path=str(frame), confidence="low")
    assert "Press the capture button" in blurry["say"] and blurry["staged"] is None
    batch = bench.stage_reading(board="1", source="camera", photo_path=str(frame),
                                readings=[{"name": "supply", "unit": "V", "problem": "blurry"}])
    assert "press the capture button" in batch["say"]

    photo(folder / "a.jpg")
    sharp = str(highres.sync(root)[0])
    assert bench.stage_reading(**reading, photo_path=sharp)["say"].startswith("From the high-res photo: ")
    bench.confirm_reading()
    assert bench.recall("1")["readings"][-1]["Photo"] == f"photos/{imported(root)[0].name}"
    assert len(imported(root)) == 1  # not copied again
    again = bench.stage_reading(**reading, photo_path=sharp, confidence="low")
    assert "even in the high-res photo" in again["say"]


def test_both_tool_servers_return_the_picture(root, folder):
    turn_on(root, folder)
    photo(folder / "a.jpg")

    async def glasses():
        env = {**os.environ, "FRIDAY_HOME": str(root), "PYTHONPATH": str(chat.Path(__file__).parents[1])}
        server = StdioServerParameters(command=chat.sys.executable, args=["-m", "friday.hw.tools"], env=env)
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            return (await session.call_tool("highres_photo", {})).content

    text, image = asyncio.run(glasses())
    assert json.loads(text.text)["say"].startswith("Using the high-res photo") and image.type == "image"

    for voice in (False, True):
        server = chat.build(root, project="amp", voice=voice)
        assert "highres_photo" in {t.name for t in asyncio.run(server.list_tools())}
        out = asyncio.run(server.call_tool("highres_photo", {"box": [0, 0, 0.5, 0.5]}))
        assert "image" in str(out)


def test_settings_over_the_dashboard(root, folder, monkeypatch):
    server = app.serve(root, "127.0.0.1", 0, "secret", {"127.0.0.1"})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"

    def call(path, body=None, headers=None):
        request = urllib.request.Request(url + path, data=None if body is None else json.dumps(body).encode(),
                                         headers=headers if headers is not None else {"X-Loupe": "1"})
        with urllib.request.urlopen(request, timeout=10) as reply:
            return json.loads(reply.read())

    try:
        assert call("/api/settings")["highres"] is False
        with pytest.raises(urllib.error.HTTPError):  # another site can't flip it
            call("/api/settings", {"highres": True}, headers={})
        assert call("/api/settings", {"highres": True, "folder": str(folder)})["highres"] is True
        assert call("/api/state")["highres"] is True
        # a phone over Tailscale may switch the mode, but not point it at another folder
        monkeypatch.setattr(server.RequestHandlerClass, "_local", lambda self: False)
        cookie = {"X-Loupe": "1", "Cookie": "loupe=secret"}
        assert call("/api/settings", {"highres": False, "folder": str(folder)}, cookie)["highres"] is False
        with pytest.raises(urllib.error.HTTPError) as refused:
            call("/api/settings", {"folder": "/tmp"}, cookie)
        assert refused.value.code == 403
    finally:
        server.closing.set()
        server.shutdown()
        server.server_close()


def test_the_watcher_imports_and_stops(root, folder, monkeypatch):
    turn_on(root, folder)
    photo(folder / "a.jpg")
    monkeypatch.setattr(highres, "EVERY", 0.05)
    stop = threading.Event()
    thread = threading.Thread(target=highres.watch, args=(root, stop), daemon=True)
    thread.start()
    for _ in range(200):
        if imported(root):
            break
        stop.wait(0.05)
    stop.set()
    thread.join(5)
    assert len(imported(root)) == 1 and not thread.is_alive()
