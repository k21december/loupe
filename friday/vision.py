"""Make the best picture out of a burst of glasses frames: pick the sharpest, stack, clean up, zoom.

All local (OpenCV). Stacking can only recover detail that the frames really hold: it lowers noise and uses
the small shifts between frames, it does not invent what the camera never saw.
"""
from pathlib import Path

import cv2
import numpy as np

SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
MAX_BYTES = 40 * 1024 * 1024
MAX_FRAMES = 10
MAX_EDGE = 2576  # longest side of a stacked picture
ZOOM_EDGE = 1200  # longest side of a zoomed crop
TINY = 40  # source pixels on the short side; below this there is nothing to enlarge


def load(path):
    """The photo as a BGR array, upright. ValueError if it is not a photo we can use."""
    path = Path(path).expanduser()
    if path.suffix.lower() not in SUFFIXES or not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError(f"'{path.name}' is not a photo I can open")
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"'{path.name}' is not a photo I can open")
    return image


def jpeg(image, quality=92):
    ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("I couldn't encode that picture")
    return data.tobytes()


def sharpness(image):
    """Variance of the Laplacian, measured at one size so photos can be compared. Higher is sharper."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    scale = 640 / max(gray.shape)
    if scale < 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _homography(source, target):
    """The 3x3 map from source pixels to target pixels, or None if the two do not clearly line up."""
    orb = cv2.ORB_create(3000)
    a, da = orb.detectAndCompute(cv2.cvtColor(source, cv2.COLOR_BGR2GRAY), None)
    b, db = orb.detectAndCompute(cv2.cvtColor(target, cv2.COLOR_BGR2GRAY), None)
    if da is None or db is None:
        return None
    matches = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db)
    if len(matches) < 12:
        return None
    src = np.float32([a[m.queryIdx].pt for m in matches])
    dst = np.float32([b[m.trainIdx].pt for m in matches])
    matrix, inliers = cv2.findHomography(src, dst, cv2.RANSAC, 2.0)
    if matrix is None or int(inliers.sum()) < 10:
        return None
    return matrix


def stack(frames, scale=2):
    """(picture, how many frames went in). Aligns every usable frame to the sharpest one, on a finer grid,
    and averages them. Pixels that disagree with the sharpest frame (a moving hand) are left out."""
    scores = [sharpness(f) for f in frames]
    best = int(np.argmax(scores))
    ref = frames[best]
    height, width = ref.shape[:2]
    scale = max(1.0, min(float(scale), MAX_EDGE / max(height, width)))
    size = (round(width * scale), round(height * scale))
    base = cv2.resize(ref, size, interpolation=cv2.INTER_CUBIC).astype(np.float32)
    total, weight, used = base.copy(), np.ones(base.shape[:2], np.float32), 1
    smooth_base = cv2.GaussianBlur(base, (0, 0), 1.5 * scale)
    grow = np.diag([scale, scale, 1.0])
    for i, frame in enumerate(frames):
        if i == best or frame.shape != ref.shape or scores[i] < 0.4 * scores[best]:
            continue
        matrix = _homography(frame, ref)
        if matrix is None:
            continue
        warped = cv2.warpPerspective(frame.astype(np.float32), grow @ matrix, size, flags=cv2.INTER_CUBIC)
        inside = cv2.warpPerspective(np.ones((height, width), np.float32), grow @ matrix, size,
                                     flags=cv2.INTER_NEAREST)
        diff = np.abs(cv2.GaussianBlur(warped, (0, 0), 1.5 * scale) - smooth_base).mean(axis=2)
        w = np.exp(-(diff / 12.0) ** 2) * inside
        total += warped * w[..., None]
        weight += w
        used += 1
    return np.clip(total / weight[..., None], 0, 255).astype(np.uint8), used


def enhance(image, denoise=True):
    """Denoise, even out the contrast (CLAHE on lightness only, so colors stay true), sharpen a little."""
    if denoise:
        image = cv2.bilateralFilter(image, 5, 20, 3)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8)).apply(lab[..., 0])
    image = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    soft = cv2.GaussianBlur(image, (0, 0), 1.2)
    return cv2.addWeighted(image, 1.6, soft, -0.6, 0)


def process_burst(paths, out):
    """Stack and clean up a burst into `out` (a .jpg). Frames that can't be opened are skipped."""
    frames = []
    for path in list(paths)[:MAX_FRAMES]:
        try:
            frames.append(load(path))
        except ValueError:
            continue
    if not frames:
        raise ValueError("none of the frames could be opened")
    # The shape most frames share; an odd one out would not line up.
    shapes = [f.shape for f in frames]
    common = max(shapes, key=shapes.count)
    frames = [f for f in frames if f.shape == common]
    picture, used = stack(frames)
    Path(out).write_bytes(jpeg(enhance(picture, denoise=used < 3)))
    return {"file_path": str(out), "frames": len(frames), "used": used,
            "sharpness": round(max(sharpness(f) for f in frames), 1)}


def crop(image, box):
    """Part of a photo. box is [left, top, right, bottom] as fractions from 0 to 1."""
    if not box:
        return image
    if len(box) != 4 or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        raise ValueError("box is [left, top, right, bottom] as fractions from 0 to 1")
    height, width = image.shape[:2]
    part = image[round(box[1] * height):round(box[3] * height), round(box[0] * width):round(box[2] * width)]
    if min(part.shape[:2]) < 2:
        raise ValueError("that box is too small")
    return part


def zoom(image, box):
    """(enlarged and cleaned-up part, facts about how much detail was really there)."""
    part = crop(image, box)
    height, width = part.shape[:2]
    scale = min(8.0, max(1.0, ZOOM_EDGE / max(height, width)))
    big = cv2.resize(part, None, fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)
    return enhance(big), {"source_pixels": [width, height], "enlarged": round(scale, 1),
                          "too_small": min(height, width) < TINY}
