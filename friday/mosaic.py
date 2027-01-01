"""One growing picture of a board per project: each view from another angle is warped onto it.

This assumes the board is roughly flat. Tall parts lean differently from each angle, so the board view is
for finding where things are; read markings from the original photos.
Kept in <project>/boardview/. Starting over keeps the old picture beside the new one.
"""
import contextlib
import fcntl
import re
import time
from pathlib import Path

import cv2
import numpy as np

from . import vision

EDGE = 1600  # longest side a photo is brought down to before stitching
CANVAS = 4000  # longest side the board view may grow to
INLIERS = 25


def _paths(project_dir, name):
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:40] or "board"
    folder = Path(project_dir) / "boardview"
    return folder, folder / f"{slug}.png", folder / f"{slug}-mask.png"


@contextlib.contextmanager
def _locked(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def current(project_dir, name="board"):
    """The board view's file, or None."""
    path = _paths(project_dir, name)[1]
    return path if path.is_file() else None


def _match(photo, board, board_mask):
    """The map from photo pixels to board pixels, or None when they do not clearly show the same thing."""
    sift = cv2.SIFT_create(4000)
    a, da = sift.detectAndCompute(cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY), None)
    b, db = sift.detectAndCompute(cv2.cvtColor(board, cv2.COLOR_BGR2GRAY), board_mask)
    if da is None or db is None or len(a) < INLIERS or len(b) < INLIERS:
        return None
    pairs = cv2.BFMatcher().knnMatch(da, db, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < INLIERS:
        return None
    src = np.float32([a[m.queryIdx].pt for m in good])
    dst = np.float32([b[m.trainIdx].pt for m in good])
    matrix, inliers = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    if matrix is None or int(inliers.sum()) < max(INLIERS, 0.35 * len(good)):
        return None
    return matrix


def _corners(image, matrix):
    height, width = image.shape[:2]
    points = np.float32([[0, 0], [width, 0], [width, height], [0, height]]).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(points, matrix).reshape(-1, 2)


def _detail(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return cv2.GaussianBlur(np.abs(cv2.Laplacian(gray, cv2.CV_32F)), (0, 0), 7)


def add(project_dir, photo_path, name="board", restart=False):
    """Stitch one photo in. Returns facts; 'added' is False (and nothing changes) if it doesn't line up."""
    photo = vision.load(photo_path)
    scale = EDGE / max(photo.shape[:2])
    if scale < 1:
        photo = cv2.resize(photo, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    folder, path, mask_path = _paths(project_dir, name)
    with _locked(folder):
        if restart and path.is_file():
            stamp = time.strftime("%Y%m%d-%H%M%S")
            path.rename(folder / f"{path.stem}-before-{stamp}.png")
            mask_path.rename(folder / f"{path.stem}-mask-before-{stamp}.png")
        board = cv2.imread(str(path)) if path.is_file() else None
        if board is None:
            cv2.imwrite(str(path), photo)
            cv2.imwrite(str(mask_path), np.full(photo.shape[:2], 255, np.uint8))
            return {"added": True, "started": True, "new_area_percent": 100, "file_path": str(path)}
        mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
        matrix = _match(photo, board, mask)
        refused = {"added": False, "file_path": str(path),
                   "why": "it doesn't overlap the board view clearly enough"}
        if matrix is None:
            return refused
        corners = _corners(photo, matrix)
        area = cv2.contourArea(corners)
        if not (cv2.isContourConvex(corners) and 0.2 < area / (photo.shape[0] * photo.shape[1]) < 5):
            return refused
        height, width = board.shape[:2]
        low = np.floor(np.minimum(corners.min(axis=0), [0, 0]))
        high = np.ceil(np.maximum(corners.max(axis=0), [width, height]))
        size = (int(high[0] - low[0]), int(high[1] - low[1]))
        if max(size) > CANVAS:
            return {**refused, "why": "the board view would grow too large; start it over"}
        shift = np.array([[1, 0, -low[0]], [0, 1, -low[1]], [0, 0, 1]])
        x, y = int(-low[0]), int(-low[1])
        canvas, have = np.zeros((size[1], size[0], 3), np.uint8), np.zeros((size[1], size[0]), np.uint8)
        canvas[y:y + height, x:x + width], have[y:y + height, x:x + width] = board, mask
        warped = cv2.warpPerspective(photo, shift @ matrix, size, flags=cv2.INTER_CUBIC)
        covers = cv2.warpPerspective(np.full(photo.shape[:2], 255, np.uint8), shift @ matrix, size,
                                     flags=cv2.INTER_NEAREST)
        covers = cv2.erode(covers, np.ones((3, 3), np.uint8))
        fresh = (covers > 0) & (have == 0)
        better = (covers > 0) & (have > 0) & (_detail(warped) > 1.25 * _detail(canvas))
        canvas[fresh | better] = warped[fresh | better]
        have[fresh] = 255
        cv2.imwrite(str(path), canvas)
        cv2.imwrite(str(mask_path), have)
    return {"added": True, "started": False, "file_path": str(path),
            "new_area_percent": round(100 * float(fresh.sum()) / max(1, int((have > 0).sum())), 1),
            "sharper_area_percent": round(100 * float(better.sum()) / max(1, int((have > 0).sum())), 1)}
