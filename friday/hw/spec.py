"""A design is plain data (never code), so text from a photo or datasheet can't run anything.

{"name": "sensor-node", "description": "...",
 "board": {"width": 40, "height": 50},
 "parts": [{"ref": "R1", "symbol": "Device:R", "footprint": "Resistor_SMD:R_0603_1608Metric",
            "value": "5.1k", "pins": {"1": "CC1", "2": "GND"}, "at": [10, 20, 0], "lcsc": ""}],
 "power_flags": ["GND"], "review_notes": ["..."]}

Pins not listed are left unconnected on purpose. "at" is [x mm, y mm, degrees] from the top left.
"""
import re

from . import kilib

SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,40}")
REF = re.compile(r"[A-Z]{1,3}[0-9]{1,3}")
NET = re.compile(r"[A-Za-z0-9_+~.-]{1,32}")


def check(spec):
    """Raise ValueError with every problem at once; return the spec if it is usable."""
    bad = []
    if not SAFE.fullmatch(str(spec.get("name", ""))):
        bad.append("name must be letters, numbers, spaces, - or _")
    board = spec.get("board") or {}
    if not all(isinstance(board.get(k), (int, float)) and 5 <= board[k] <= 200 for k in ("width", "height")):
        bad.append("board needs width and height between 5 and 200 mm")
    parts, refs, nets = spec.get("parts") or [], set(), {}
    if not 1 <= len(parts) <= 80:
        bad.append("a design needs 1 to 80 parts (bigger boards are beyond this tool)")
    for p in parts:
        ref = str(p.get("ref", ""))
        if not REF.fullmatch(ref) or ref in refs:
            bad.append(f"bad or repeated reference '{ref}'")
            continue
        refs.add(ref)
        try:
            numbers = {x["number"] for x in kilib.pins(p.get("symbol", ""))}
            pads = kilib.pads(p.get("footprint", ""))
        except ValueError as e:
            bad.append(f"{ref}: {e}")
            continue
        missing = numbers - pads
        if missing:
            bad.append(f"{ref}: footprint has no pad for pin(s) {', '.join(sorted(missing))}")
        for number, net in (p.get("pins") or {}).items():
            if str(number) not in numbers:
                bad.append(f"{ref}: {p['symbol']} has no pin {number}")
            if not NET.fullmatch(str(net)):
                bad.append(f"{ref}: bad net name '{net}'")
            nets.setdefault(str(net), []).append(f"{ref}.{number}")
        at = p.get("at")
        if not (isinstance(at, list) and len(at) == 3 and all(isinstance(v, (int, float)) for v in at)):
            bad.append(f"{ref}: 'at' must be [x, y, degrees]")
    bad += [f"net {n} only reaches {pins[0]}" for n, pins in nets.items() if len(pins) < 2]
    bad += [f"power flag on unknown net {n}" for n in spec.get("power_flags", []) if n not in nets]
    if bad:
        raise ValueError("; ".join(bad))
    return spec
