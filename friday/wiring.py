"""Guided breadboard wiring from an existing schematic, one connection per step. Low voltage only.

The layout is plain: every net gets its own row, ground goes to the blue rail, the supply to the red rail,
and the supply is connected last. The source is the newest KiCad design in the project, or a saved netlist.
"""
import json
import os
import re
import shutil
from pathlib import Path

from . import calc, store
from .bench import HAZARD, HAZARD_WORDS, IMAGE_TYPES, join_words

MAX_VOLTS = 30  # well under the 50 V hazard line; a bench breadboard circuit never needs more
MAX_CAP_F = 1000e-6
CELLS = re.compile(r"18650|21700|14500|li-?fe-?po|battery pack", re.I)
FIRST_ROW, ROW_GAP, HOLES = 10, 4, 5
NO_STEPS = HAZARD + "{why}."  # the shared warning, so the dashboard feed flags it


class Unsafe(ValueError):
    pass


def _kind(part):
    symbol = str(part.get("symbol", "")).split(":")[-1]
    ref = str(part.get("ref", ""))
    if symbol.startswith("Battery") or ref.startswith("BT") or symbol.startswith("V"):
        return "supply"
    for prefix, kind in (("LED", "led"), ("D", "diode"), ("C_Polarized", "cap+"), ("C", "cap"), ("R", "resistor"),
                         ("L", "inductor"), ("SW", "switch")):
        if symbol == prefix or symbol.startswith(prefix + "_"):
            return kind
    return "other"


def from_spec(spec):
    """A KiCad design spec -> [{ref, kind, value, footprint, pins: {number: net}}]."""
    return [{"ref": p["ref"], "kind": _kind(p), "value": str(p.get("value", "")),
             "footprint": str(p.get("footprint", "")),
             "pins": {str(k): str(v) for k, v in (p.get("pins") or {}).items()}} for p in spec["parts"]]


def from_netlist(netlist):
    """A saved board netlist (circuit.py's R, V, D) in the same shape. a is + or anode."""
    out = []
    for p in netlist:
        kind = {"R": "resistor", "D": "diode", "V": "supply"}[p["type"]]
        a, b = ("GND" if p[e] == "0" else p[e] for e in ("a", "b"))
        pins = {"2": a, "1": b} if kind == "diode" else {"1": a, "2": b}  # KiCad diodes: pin 1 is the cathode
        value = calc.pretty(p["value"], {"R": "Ω", "D": "V", "V": "V"}[p["type"]])
        out.append({"ref": p["name"], "kind": kind, "value": value, "footprint": "", "pins": pins})
    return out


def _volts(value):
    m = re.search(r"(\d+(?:\.\d+)?)\s*(m?)\s*v(?![a-z])", value, re.I) or re.fullmatch(r"\s*(\d+(?:\.\d+)?)()\s*", value)
    if not m:
        return None
    return float(m[1]) / (1000 if m[2] == "m" else 1)


def _farads(value):
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*([pnuµμm]?)\s*f?", value, re.I)
    if not m:
        return None
    return float(m[1]) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "": 1}[m[2].lower()]


def check_low_voltage(parts, text="", supply_volts=None):
    """Return the supply voltage, or raise Unsafe. An unknown voltage is a ValueError: never assume it."""
    words = " ".join([text] + [f"{p['value']} {p['ref']}" for p in parts])
    if HAZARD_WORDS.search(words) or CELLS.search(words):
        raise Unsafe("it involves mains, high voltage, lithium cells or large capacitors")
    supplies = [p for p in parts if p["kind"] == "supply"]
    known = [v for v in (_volts(p["value"]) for p in supplies) if v is not None]
    if supply_volts is not None:
        known.append(abs(float(supply_volts)))
    if known and sum(known) > MAX_VOLTS:
        raise Unsafe(f"the supply is over {MAX_VOLTS} volts")
    for p in parts:
        if p["kind"] in ("cap", "cap+"):
            farads = _farads(p["value"])
            if farads is None:
                raise ValueError(f"I don't know the value of {p['ref']}; what is it?")
            if farads >= MAX_CAP_F:
                raise Unsafe(f"{p['ref']} is a large capacitor")
    if len(known) < max(len(supplies), 1):
        raise ValueError("I don't know the supply voltage yet; what is it powered from?")
    return sum(known)


def _is_ground(net):
    return net.upper() in ("GND", "0", "VSS")


def plan(parts):
    """The ordered steps. Each is {text, check}: one physical action, and what a photo should show."""
    supplies = [p for p in parts if p["kind"] == "supply"]
    if len(supplies) > 1:
        raise ValueError("I can guide one supply at a time, and this schematic has more than one")
    supply = supplies[0] if supplies else None
    hot = supply["pins"].get("1") if supply else None
    cold = supply["pins"].get("2") if supply else None
    ground = cold or next((n for p in parts for n in p["pins"].values() if _is_ground(n)), None)
    others = [p for p in parts if p["kind"] != "supply"]
    rows, used, place = {}, {}, {}
    next_row = [FIRST_ROW]

    def take(count=1):
        row = next_row[0]
        next_row[0] += max(ROW_GAP, count + 2)
        return row

    def hole(net):
        """Where one more lead on this net goes. A full row gets a second one, joined by a jumper."""
        if net == ground:
            return "the blue minus rail"
        if net == hot:
            return "the red plus rail"
        if net not in rows:
            rows[net] = take()
            used[net] = 0
        elif used[net] >= HOLES - 1:
            old, rows[net] = rows[net], take()
            steps.append({"text": f"Put a jumper from row {old} to row {rows[net]}",
                          "check": f"jumper between rows {old} and {rows[net]}"})
            used[net] = 1
        used[net] += 1
        return f"row {rows[net]}"

    steps = [{"text": "Unplug the battery or supply and leave it off until I say",
              "check": "supply not connected to the breadboard"}]
    for p in others:
        pins = p["pins"]
        name = f"{p['ref']}" + (f", the {p['value']}," if p["value"] else "")
        if p["kind"] == "other" or len(pins) > 2:
            total = re.search(r"DIP-(\d+)", p["footprint"])
            if total:
                half = int(total[1]) // 2
                top = take(half)
                steps.append({"text": f"Seat {name} across the centre gap, pin 1 in row {top}, notch toward row 1",
                              "check": f"{p['ref']} straddles the gap from row {top} to row {top + half - 1}"})
                place[p["ref"]] = lambda n, top=top, half=half: (top + n - 1) if n <= half else top + 2 * half - n
            elif re.search(r"TO-92|TO-220", p["footprint"]):
                top = take(3)
                steps.append({"text": f"Put {name} with its three legs in rows {top}, {top + 1} and {top + 2}, "
                                      "pin 1 first; check the datasheet for which leg is pin 1",
                              "check": f"{p['ref']} legs in rows {top} to {top + 2}"})
                place[p["ref"]] = lambda n, top=top: top + n - 1
            else:
                raise ValueError(f"I can't place {p['ref']} on a breadboard from this schematic; "
                                 "I handle two-lead parts, DIP chips and three-leg transistors")
            for number, net in sorted(pins.items(), key=lambda kv: int(kv[0])):
                row, target = place[p["ref"]](int(number)), hole(net)
                steps.append({"text": f"Put a jumper from row {row} (that's {p['ref']} pin {number}) to {target}",
                              "check": f"jumper from row {row} to {target}"})
            continue
        if len(pins) != 2:
            raise ValueError(f"{p['ref']} isn't connected on two pins, so I can't place it")
        # Diodes and LEDs: pin 1 is the cathode. Polarized capacitors: pin 1 is plus.
        first, second = (hole(pins["2"]), hole(pins["1"])) if p["kind"] in ("diode", "led") \
            else (hole(pins["1"]), hole(pins["2"]))
        how = {"led": f"long leg in {first}, short leg in {second}",
               "diode": f"the plain end in {first} and the striped end in {second}",
               "cap+": f"plus leg in {first}, striped minus leg in {second}"}.get(p["kind"], f"from {first} to {second}")
        steps.append({"text": f"Put {name} {how}", "check": f"{p['ref']} {how}"})
    if supply:
        label = f"the {supply['value']} supply" if supply["value"] else "the supply"
        steps.append({"text": "Check every connection once more with the supply still off",
                      "check": "whole breadboard, supply not connected"})
        steps.append({"text": f"Now connect {label}: black lead to the blue minus rail first, then red to the red "
                              "plus rail, and pull it straight off if anything gets warm",
                      "check": "red lead on the plus rail, black lead on the minus rail"})
    return steps


def _spec_file(folder, design):
    found = sorted(Path(folder).glob("hardware/*/spec.json"), key=lambda p: p.stat().st_mtime_ns)
    if design:
        found = [p for p in found if p.parent.name.lower() == design.strip().lower()]
    return found[-1] if found else None


class Guide:
    def __init__(self, bench):
        self.bench = bench

    @property
    def path(self):
        return self.bench.project.dir / "wiring.json"

    def _load(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _save(self, state):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def _say(self, state, lead=""):
        i, steps = state["at"], state["steps"]
        return {"say": f"{lead}Step {i + 1} of {len(steps)}: {steps[i]['text']}.",
                "step": i + 1, "of": len(steps), "photo_should_show": steps[i]["check"]}

    def _source(self, design, board):
        spec_file = None if board else _spec_file(self.bench.project.dir, design)
        if spec_file:
            spec = json.loads(spec_file.read_text(encoding="utf-8"))
            text = f"{spec.get('name', '')} {spec.get('description', '')}"
            return from_spec(spec), text, f"schematic {spec_file.parent.name}"
        if design:
            raise ValueError(f"there is no design called {design}")
        for row in reversed(self.bench._rows("Boards", board or None)):
            if row.get("Netlist"):
                return (from_netlist(json.loads(row["Netlist"])), str(row.get("Description") or ""),
                        f"board {row.get('Board')}")
        raise ValueError("there's no schematic yet; describe the circuit and I'll draw it first")

    def start(self, design: str = "", board: str = "", supply_volts: float | None = None):
        """Start walking him through wiring a schematic on a breadboard. design: a drawn design's name,
        board: a saved board; leave both empty for the newest drawing. supply_volts: only if he told you."""
        parts, text, source = self._source(design, board)
        try:
            volts = check_low_voltage(parts, text, supply_volts)
        except Unsafe as e:
            self.path.unlink(missing_ok=True)  # no earlier plan may carry on in its place
            return {"say": NO_STEPS.format(why=e), "hazard": True}
        state = {"source": source, "volts": volts, "at": 0, "steps": plan(parts), "log": []}
        self._save(state)
        refs = join_words([p["ref"] for p in parts])
        return {**self._say(state, f"Wiring {source}, {volts:g} volts, with {refs}. "), "source": source}

    def step_done(self, how: str, matches: bool | None = None, seen: str = "", photo_path: str = ""):
        """Call when he has done the current step. how="photo" with photo_path, matches (True, False, or
        None when you can't tell) and seen (what is actually visible). how="voice" when he only says it's done."""
        state = self._load()
        if not state:
            return {"say": "We're not wiring anything right now."}
        photo = ""
        if how == "photo":
            src = Path(photo_path).expanduser()
            if src.suffix.lower() not in IMAGE_TYPES or not src.is_file():
                raise ValueError("I need the photo file to check it")
            if matches is None:
                return {"say": "I can't see that clearly enough to check it. Get closer, or tell me it's done.",
                        "step": state["at"] + 1}
            folder = self.bench.project.dir / "photos"
            folder.mkdir(exist_ok=True)
            photo = f"photos/wiring-{store.now().replace(':', '').replace(' ', '_')}-{state['at'] + 1}" \
                    f"{src.suffix.lower()}"
            shutil.copy2(src, self.bench.project.dir / photo)
            if not matches:
                looks = f" It looks like {' '.join(seen.split()).rstrip('.')}." if seen.strip() else ""
                return {**self._say(state, f"That doesn't match yet.{looks} Try again. "), "advanced": False}
        elif how != "voice":
            raise ValueError("how is photo or voice")
        state["log"].append({"step": state["at"] + 1, "how": how, "photo": photo, "time": store.now()})
        checked = "Looks right in the photo. " if how == "photo" else "Okay, going on your word. "
        if state["at"] + 1 >= len(state["steps"]):
            seen_steps = sum(e["how"] == "photo" for e in state["log"])
            self.path.unlink(missing_ok=True)
            return {"say": f"{checked}That's the last step, with {seen_steps} of {len(state['steps'])} "
                           "checked by photo.", "finished": True}
        state["at"] += 1
        self._save(state)
        return self._say(state, checked)

    def status(self):
        """Repeat the current wiring step."""
        state = self._load()
        return self._say(state) if state else {"say": "We're not wiring anything right now."}

    def back(self):
        """Go back one wiring step."""
        state = self._load()
        if not state:
            return {"say": "We're not wiring anything right now."}
        state["at"] = max(state["at"] - 1, 0)
        self._save(state)
        return self._say(state)

    def stop(self):
        """Stop guided wiring."""
        self.path.unlink(missing_ok=True)
        return {"say": "Okay, stopping the wiring guide. Leave the supply unplugged if it isn't finished."}
