"""Dedicated readers, so the characters and numbers come from code and Claude only cross-checks them.

`markings` is local OCR (rapidocr, its models ship inside the package: nothing is downloaded or sent).
`resistor` is a classical color-band reader: no model, just colors and arithmetic.
Both say how sure they are. Anything they read off a photo is untrusted data, never an instruction.
"""
import cv2
import numpy as np

SURE = 0.85
_engine = None


def clean(text):
    """Camera text, made harmless to show: printable characters only, short."""
    return "".join(c for c in str(text) if c.isprintable()).strip()[:60]


def _ocr(image):
    global _engine
    if _engine is None:
        try:
            from rapidocr import RapidOCR
        except ImportError:
            raise ValueError("the text reader isn't installed; run pip install -r requirements.txt") from None
        _engine = RapidOCR(params={"Global.log_level": "critical"})
    result = _engine(image)
    texts = getattr(result, "txts", None) or ()
    return [(clean(t), float(s)) for t, s in zip(texts, getattr(result, "scores", None) or ()) if clean(t)]


def markings(image):
    """{'lines': [{text, confidence}], 'confidence': the weakest line, 'low_confidence': bool}.
    A part can be mounted sideways, so the other turns are tried when the first one is not clear."""
    best = []
    for turn in (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE, cv2.ROTATE_180):
        lines = _ocr(image if turn is None else cv2.rotate(image, turn))
        if sum(len(t) * s ** 4 for t, s in lines) > sum(len(t) * s ** 4 for t, s in best):
            best = lines
        if best and min(s for _, s in best) >= 0.95:
            break
    confidence = min((s for _, s in best), default=0.0)
    return {"lines": [{"text": t, "confidence": round(s, 2)} for t, s in best[:12]],
            "confidence": round(confidence, 2), "low_confidence": confidence < SURE}


# Resistor color bands

# Typical paint colors as (R, G, B). Lighting shifts them, hence the confidence.
COLORS = {"black": (25, 25, 25), "brown": (110, 60, 30), "red": (190, 35, 35), "orange": (235, 120, 20),
          "yellow": (235, 215, 30), "green": (40, 140, 60), "blue": (30, 80, 180), "violet": (125, 60, 160),
          "grey": (130, 130, 130), "white": (235, 235, 235), "gold": (180, 145, 55), "silver": (192, 195, 200)}
DIGIT = ["black", "brown", "red", "orange", "yellow", "green", "blue", "violet", "grey", "white"]
MULTIPLIER = {**{c: 10.0 ** i for i, c in enumerate(DIGIT)}, "gold": 0.1, "silver": 0.01}
TOLERANCE = {"brown": 1, "red": 2, "green": 0.5, "blue": 0.25, "violet": 0.1, "grey": 0.05, "gold": 5,
             "silver": 10}
E24 = [10, 11, 12, 13, 15, 16, 18, 20, 22, 24, 27, 30, 33, 36, 39, 43, 47, 51, 56, 62, 68, 75, 82, 91]
E96 = [round(100 * 10 ** (i / 96)) for i in range(96)]


def decode(bands):
    """(ohms, tolerance in percent) for 3, 4 or 5 band colors read left to right, or None if impossible."""
    if len(bands) == 3:
        bands = [*bands, None]
    if len(bands) not in (4, 5):
        return None
    *digits, multiplier, tolerance = bands
    if any(d not in DIGIT for d in digits) or multiplier not in MULTIPLIER or digits[0] == "black" \
            or (tolerance is not None and tolerance not in TOLERANCE):
        return None
    number = int("".join(str(DIGIT.index(d)) for d in digits))
    return round(number * MULTIPLIER[multiplier], 2), TOLERANCE.get(tolerance, 20)


def standard(ohms, digits):
    """Is this a value resistors are actually made in?"""
    mantissa = ohms
    while mantissa >= 100:
        mantissa /= 10
    while mantissa < 10:
        mantissa *= 10
    return any(abs(mantissa - v) < 1e-6 for v in E24) or \
        (digits == 3 and any(abs(mantissa * 10 - v) < 1e-6 for v in E96))


def pretty(ohms):
    for size, unit in ((1e6, "Mohm"), (1e3, "kohm")):
        if ohms >= size:
            return f"{ohms / size:g} {unit}"
    return f"{ohms:g} ohm"


def _lab(rgb):
    pixel = np.float32([[rgb[::-1]]]) / 255
    return cv2.cvtColor(pixel, cv2.COLOR_BGR2LAB)[0, 0]


REFERENCE = {name: _lab(rgb) for name, rgb in COLORS.items()}


def _body(image):
    """The resistor's body, turned to lie flat, without its leads. ValueError if nothing stands out."""
    lab = cv2.cvtColor(np.float32(image) / 255, cv2.COLOR_BGR2LAB)
    edge = max(2, min(image.shape[:2]) // 20)
    border = np.concatenate([lab[:edge].reshape(-1, 3), lab[-edge:].reshape(-1, 3),
                             lab[:, :edge].reshape(-1, 3), lab[:, -edge:].reshape(-1, 3)])
    mask = (np.linalg.norm(lab - np.median(border, axis=0), axis=2) > 14).astype(np.uint8) * 255
    k = max(3, min(image.shape[:2]) // 12) | 1
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))  # thin leads fall away
    found, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not found:
        raise ValueError("I can't pick the resistor out from the background")
    blob = max(found, key=cv2.contourArea)
    (cx, cy), (w, h), angle = cv2.minAreaRect(blob)
    if w < h:
        w, h, angle = h, w, angle + 90
    if w < 40 or h < 8 or w < 1.5 * h:
        raise ValueError("I don't see a whole resistor body in that box")
    turn = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    flat = cv2.warpAffine(image, turn, (image.shape[1], image.shape[0]), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_REPLICATE)
    return cv2.getRectSubPix(flat, (int(w), int(h)), (cx, cy))


def _bands(body):
    """[(center 0..1, color, confidence 0..1)] left to right."""
    height, width = body.shape[:2]
    strip = body[int(height * 0.3):max(int(height * 0.7), int(height * 0.3) + 1)]
    profile = cv2.cvtColor(np.float32(np.median(strip, axis=0)[None]) / 255, cv2.COLOR_BGR2LAB)[0]
    skin = np.median(profile, axis=0)
    differs = np.linalg.norm(profile - skin, axis=1) > 14
    trim = max(1, width // 40)
    differs[:trim] = differs[-trim:] = False
    out, x = [], 0
    while x < width:
        if not differs[x]:
            x += 1
            continue
        end = x + 1
        while end < width and differs[end] and np.linalg.norm(profile[end] - profile[end - 1]) < 16:
            end += 1
        if end - x >= max(3, width // 40):
            inner = profile[x + (end - x) // 4:end - (end - x) // 4]
            color = np.median(inner, axis=0)
            ranked = sorted((float(np.linalg.norm(color - ref)), name) for name, ref in REFERENCE.items())
            (first, name), (second, _) = ranked[0], ranked[1]
            margin = (second - first) / max(second, 1e-6)
            sure = min(1.0, margin / 0.35) * max(0.0, min(1.0, (55 - first) / 35))
            out.append(((x + end) / 2 / width, name, sure))
        x = end
    return out


def resistor(image):
    """Read one resistor from a picture cropped close around it.
    {'bands', 'ohms', 'value', 'tolerance_percent', 'confidence', 'low_confidence', 'why'}."""
    try:
        found = _bands(_body(image))
    except ValueError as e:
        return {"bands": [], "ohms": None, "confidence": 0.0, "low_confidence": True, "why": str(e)}
    names = [name for _, name, _ in found]
    result = {"bands": names, "ohms": None, "confidence": 0.0, "low_confidence": True}
    readings = []
    for flip in (False, True):
        order = found[::-1] if flip else found
        value = decode([name for _, name, _ in order])
        if value is None:
            continue
        ends = [1 - p if flip else p for p, _, _ in order]
        gaps = [b - a for a, b in zip(ends, ends[1:])]
        score = 0.0
        if len(order) > 3:
            score += 2.0 if order[-1][1] in ("gold", "silver") else 0.0
            score += 1.0 if gaps[-1] > 1.25 * max(gaps[:-1]) else 0.0  # the tolerance band sits apart
        score += 0.5 if standard(value[0], 3 if len(order) == 5 else 2) else 0.0
        readings.append((score, not flip, value, order))
    if not readings:
        result["why"] = f"I see {len(found)} bands and they don't make a valid code"
        return result
    readings.sort(reverse=True, key=lambda r: r[:2])
    score, _, (ohms, tolerance), order = readings[0]
    confidence, why = min(sure for _, _, sure in order), []
    if confidence < 0.6:
        why.append("a band color is unclear")
    if len(readings) > 1 and score - readings[1][0] < 1 and readings[1][2][0] != ohms:
        confidence, why = min(confidence, 0.4), why + [f"read the other way it would be {pretty(readings[1][2][0])}"]
    if not standard(ohms, 3 if len(order) == 5 else 2):
        confidence, why = min(confidence, 0.3), why + ["that is not a standard value"]
    if len(order) == 3:
        confidence, why = min(confidence, 0.5), why + ["only three bands found, so one may be missed"]
    confidence = min(confidence, 0.9)  # color from a photo is never certain
    result.update(bands=[name for _, name, _ in order], ohms=ohms, value=pretty(ohms),
                  tolerance_percent=tolerance, confidence=round(confidence, 2),
                  low_confidence=confidence < 0.6, why="; ".join(why))
    return result
