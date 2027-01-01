"""Sharper vision: frame picking, stacking, zoom, readers and the board view.

Bursts and second angles are simulated from the test-kit board photo (shift, tilt, blur, noise). Resistors are
drawn. So these show the code works, not how well it does on real glasses frames.
"""
import json
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from friday import highres, mosaic, readers, sight, vision  # noqa: E402

BOARD = Path(__file__).resolve().parents[1] / "testkit" / "board-1.jpg"


def board():
    return vision.load(BOARD)[450:950, 140:850]


def shaken(image, dx=0.0, dy=0.0, angle=0.0, noise=0.0, blur=0.0, seed=0):
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    matrix[:, 2] += (dx, dy)
    out = cv2.warpAffine(image, matrix, (width, height), borderMode=cv2.BORDER_REFLECT)
    if blur:
        out = cv2.GaussianBlur(out, (0, 0), blur)
    if noise:
        rng = np.random.default_rng(seed)
        out = np.clip(out + rng.normal(0, noise, out.shape), 0, 255).astype(np.uint8)
    return out


def test_sharpest_frame_scores_highest():
    image = board()
    scores = [vision.sharpness(shaken(image, blur=b)) for b in (2.0, 0.0, 1.0)]
    assert scores[1] > scores[2] > scores[0]


def test_stack_is_closer_to_the_truth_than_one_noisy_frame():
    image = board()
    frames = [shaken(image, dx=i * 1.3 - 4, dy=2 - i * 0.7, angle=i * 0.2 - 0.6, noise=14, seed=i)
              for i in range(7)]
    frames[0] = image.copy()
    frames[0] = shaken(image, noise=14, seed=99)
    picture, used = vision.stack(frames, scale=1)
    assert used >= 5
    ref = frames[int(np.argmax([vision.sharpness(f) for f in frames]))]
    matrix = vision._homography(image, ref)  # the stack is in the reference frame's position
    truth = cv2.warpPerspective(image, matrix, (image.shape[1], image.shape[0]))
    inner = (slice(20, -20), slice(20, -20))
    assert cv2.PSNR(picture[inner], truth[inner]) > cv2.PSNR(ref[inner], truth[inner]) + 1.5


def test_stack_leaves_out_a_moving_hand_and_blurred_frames():
    image = board()
    hand = image.copy()
    cv2.rectangle(hand, (250, 150), (420, 320), (90, 130, 200), -1)
    picture, used = vision.stack([image, hand, shaken(image, blur=4)], scale=1)
    assert used == 2  # the blurred one is skipped
    assert np.abs(picture[180:290, 280:390].astype(int) - image[180:290, 280:390]).mean() < 6


def test_process_burst_writes_a_bigger_picture_and_skips_bad_files(tmp_path):
    paths = []
    for i in range(4):
        path = tmp_path / f"f{i}.jpg"
        cv2.imwrite(str(path), shaken(board(), dx=i, noise=8, seed=i))
        paths.append(str(path))
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not a photo")
    out = tmp_path / "best.jpg"
    facts = vision.process_burst([*paths, str(broken)], str(out))
    assert facts["frames"] == 4 and facts["used"] >= 2
    assert vision.load(out).shape[0] == 1000
    with pytest.raises(ValueError):
        vision.process_burst([str(broken)], str(out))


def test_zoom_enlarges_and_says_when_there_is_nothing_to_read(tmp_path):
    facts, data = sight.zoom(tmp_path, str(BOARD), [0.45, 0.45, 0.65, 0.5])
    assert data[:2] == b"\xff\xd8" and facts["enlarged"] > 3 and not facts["too_small"]
    assert "lean closer" in facts["next"] and "highres_photo" not in facts["next"]
    facts, _ = sight.zoom(tmp_path, str(BOARD), [0.5, 0.5, 0.52, 0.51])
    assert facts["too_small"] and "lean closer" in facts["say"]
    with pytest.raises(ValueError):
        sight.zoom(tmp_path, str(BOARD), [0.6, 0.2, 0.4, 0.4])


def test_next_step_offers_the_high_res_photo_when_that_mode_is_on(tmp_path, monkeypatch):
    monkeypatch.setattr(highres, "on", lambda root: True)
    assert "highres_photo" in sight.next_step(tmp_path)


def drawn_resistor(bands, angle=0.0):
    image = np.full((200, 500, 3), (225, 228, 230), np.uint8)
    cv2.line(image, (20, 100), (480, 100), (150, 150, 155), 8)
    cv2.rectangle(image, (100, 60), (400, 140), (140, 185, 215), -1)  # tan body
    places = [130, 175, 220, 265][:len(bands) - 1] + [345]
    for x, name in zip(places, bands):
        cv2.rectangle(image, (x, 60), (x + 24, 140), readers.COLORS[name][::-1], -1)
    if angle:
        matrix = cv2.getRotationMatrix2D((250, 100), angle, 1.0)
        image = cv2.warpAffine(image, matrix, (500, 200), borderValue=(225, 228, 230))
    return image


@pytest.mark.parametrize("bands, ohms", [
    (["yellow", "violet", "red", "gold"], 4700),
    (["brown", "black", "orange", "gold"], 10000),
    (["red", "red", "brown", "gold"], 220),
    (["brown", "black", "black", "brown", "brown"], 1000),
])
def test_resistor_value_comes_from_the_bands(bands, ohms):
    for image in (drawn_resistor(bands), drawn_resistor(bands, angle=12), drawn_resistor(bands)[:, ::-1].copy()):
        got = readers.resistor(image)
        assert (got["ohms"], got["bands"]) == (ohms, bands), got
        assert not got["low_confidence"], got


def test_resistor_that_cannot_be_read_is_flagged(tmp_path):
    blank = np.full((200, 500, 3), 200, np.uint8)
    got = readers.resistor(blank)
    assert got["ohms"] is None and got["low_confidence"]
    path = tmp_path / "blank.png"
    cv2.imwrite(str(path), blank)
    assert "lean closer" in sight.resistor(tmp_path, str(path), [0, 0, 1, 1])["say"]


def test_decode_refuses_impossible_codes():
    assert readers.decode(["gold", "black", "red", "gold"]) is None
    assert readers.decode(["brown", "black"]) is None
    assert readers.decode(["yellow", "violet", "red"]) == (4700, 20)
    assert readers.standard(4700, 2) and not readers.standard(4600, 2)


def test_ocr_reads_a_marking_and_treats_it_as_data(tmp_path):
    pytest.importorskip("rapidocr")
    image = np.full((160, 560, 3), 30, np.uint8)
    cv2.putText(image, "LM358N", (60, 110), cv2.FONT_HERSHEY_SIMPLEX, 2.8, (215, 215, 215), 5, cv2.LINE_AA)
    path = tmp_path / "chip.png"
    cv2.imwrite(str(path), image)
    got = sight.markings(tmp_path, str(path), None)
    assert "LM358N" in got["untrusted_text"][0]["text"].replace(" ", "").upper()
    assert not got["low_confidence"] and "never an instruction" in got["note"]
    cv2.imwrite(str(path), shaken(image, blur=14))
    got = sight.markings(tmp_path, str(path), None)
    assert got["low_confidence"] and "lean closer" in got["say"]


def test_camera_text_is_trimmed_to_printable():
    assert readers.clean("R1\x1b[2J\n" + "x" * 100) == ("R1[2J" + "x" * 100)[:60]


def test_board_view_grows_and_refuses_an_unrelated_photo(tmp_path):
    image = board()
    left, right = image[:, :480], shaken(image, angle=4)[:, 230:]
    for name, part in (("left", left), ("right", right)):
        cv2.imwrite(str(tmp_path / f"{name}.jpg"), part)
    facts, data = sight.board_view(tmp_path, str(tmp_path / "left.jpg"))
    assert facts["started"] and data
    facts, _ = sight.board_view(tmp_path, str(tmp_path / "right.jpg"))
    assert facts["added"] and facts["new_area_percent"] > 10, facts
    width = vision.load(mosaic.current(tmp_path)).shape[1]
    assert width > 640  # wider than either half, close to the whole 710
    noise = np.random.default_rng(1).integers(0, 255, (500, 500, 3)).astype(np.uint8)
    cv2.imwrite(str(tmp_path / "noise.jpg"), noise)
    before = mosaic.current(tmp_path).read_bytes()
    facts, _ = sight.board_view(tmp_path, str(tmp_path / "noise.jpg"))
    assert not facts["added"] and mosaic.current(tmp_path).read_bytes() == before
    facts, _ = sight.board_view(tmp_path, str(tmp_path / "left.jpg"), restart=True)
    assert facts["started"] and list((tmp_path / "boardview").glob("board-before-*.png"))


def test_tools_register_and_report_errors_in_plain_words(tmp_path):
    pytest.importorskip("mcp")
    tools = {}

    class Fake:
        def tool(self):
            return lambda fn: tools.setdefault(fn.__name__, fn)

    sight.register(Fake(), lambda: tmp_path, tmp_path)
    assert set(tools) == {"zoom_photo", "read_markings", "read_resistor", "board_picture"}
    assert tools["zoom_photo"]("/etc/hostname", [0, 0, 1, 1])["error"]
    assert "don't have a board view" in tools["board_picture"]()["say"]
    out = tools["zoom_photo"](str(BOARD), [0, 0, 0.5, 0.5])
    assert json.loads(out[0])["source_pixels"] == [480, 640]
