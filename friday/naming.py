"""The standard label for a reading, worked out from what he said and what is already on the board.

"voltage across R3" -> V3, "current through the LED" (D1) -> I_D1, "voltage at point A" -> V_A, "supply" -> V_supply.
A component's own value is its refdes (R3, C1, L2). A label is never a row number.
`infer` only decides; the caller stores the label, the component it is linked to, and any new component.
"""
import re

from . import calc, labels

# SI unit -> quantity letter. Ω, F and H are the component's own value, so the label is its refdes.
QUANTITY = {"V": "V", "A": "I", "Ω": "R", "F": "C", "H": "L", "C": "Q", "W": "P"}
OWN = {"R": "R", "C": "C", "L": "L"}  # value quantity -> the refdes letter it belongs to
WORDS = (("V", r"volt(?:age|s)?|potential|drop"), ("I", r"current|amp(?:s|erage)?"),
         ("R", r"resistance|ohms?"), ("C", r"capacitance"), ("L", r"inductance"), ("Q", r"charge"),
         ("P", r"power|watt(?:s|age)?"))
ASKS = {"V": "Voltage across which part, or at which point?", "I": "Current through which part?",
        "R": "Which resistor is that?", "C": "Which capacitor is that?", "L": "Which inductor is that?",
        "Q": "Charge on which capacitor?", "P": "Power in which part?"}
# spoken name -> refdes letter. Longer names first, so "LED" wins over "diode".
KINDS = (("led", "D"), ("zener", "D"), ("diode", "D"), ("resistor", "R"), ("capacitor", "C"), ("cap", "C"),
         ("inductor", "L"), ("coil", "L"), ("transistor", "Q"), ("mosfet", "Q"), ("bjt", "Q"), ("fet", "Q"),
         ("op[- ]?amp", "U"), ("regulator", "U"), ("chip", "U"), ("ic", "U"))
NOUN = {"R": "resistor", "C": "capacitor", "L": "inductor", "D": "diode", "Q": "transistor", "U": "chip"}
REF = re.compile(r"\b([RCLDUQ])\s?(\d{1,3})\b", re.I)
PIN = re.compile(r"\bpin\s*(\d+)\b", re.I)
POINT = re.compile(r"\b(?:point|node|net|test point|rail)\s+([A-Za-z0-9_+]{1,12})\b", re.I)
# Words that don't tell one part from another. Any other word ("load resistor") is his own name for it.
PLAIN = labels.FILLER | {"near", "by", "next", "to", "pin", "a", "an", "this", "that", "same", "red", "green", "blue",
                         "yellow", "white", "supply", "power", "rail", "input", "output"}
RAILS = (("supply", r"supply|power rail"), ("in", r"input|v_?in"),
         ("out", r"output|v_?out"))


def _join(items):
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} or {items[-1]}"


def _order(ref):
    m = re.match(r"([A-Za-z_]+)(\d*)", ref)
    return (m[1], int(m[2] or 0)) if m else (ref, 0)


def components(parts):
    """Any of Friday's part lists (map.json, a netlist, a KiCad spec) -> {ref: {"nets": set, "led": bool}}."""
    out = {}
    for p in parts or []:
        ref = str(p.get("ref") or p.get("name") or "").strip().upper()
        if not re.fullmatch(r"[A-Z]+\d+", ref):
            continue
        pins = p.get("pins")
        if isinstance(pins, dict):
            pins = {str(k): str(v) for k, v in pins.items()}
        elif isinstance(pins, list):  # the dashboard's [{"pin", "net"}]
            pins = {str(x.get("pin")): str(x.get("net")) for x in pins}
        else:
            pins = {end: str(p[end]) for end in ("a", "b") if p.get(end) not in (None, "")}
        about = " ".join(str(p.get(k, "")) for k in ("type", "kind", "symbol", "value")).lower()
        item = out.setdefault(ref, {"pins": {}, "led": False, "other": False})
        item["pins"].update(pins)
        item["led"] = item["led"] or bool(re.search(r"\bled\b|:led", about))
        item["other"] = item["other"] or bool(re.search(r"\bdiode\b|zener|:d\b", about))  # surely not an LED
    return out


def next_free(letter, known):
    used = {int(m[1]) for ref in known if (m := re.fullmatch(letter + r"(\d+)", ref))}
    n = 1
    while n in used:
        n += 1
    return f"{letter}{n}"


def _quantity(text, unit):
    if str(unit or "").strip():
        try:
            si = calc.parse_unit(str(unit))[1]
        except ValueError:
            si = {"c": "C", "uc": "C", "µc": "C", "nc": "C", "pc": "C", "mc": "C"}.get(str(unit).strip().lower(), "")
        if si:
            return QUANTITY.get(si)
        return None
    for letter, words in WORDS:
        if re.search(rf"\b(?:{words})\b", text, re.I):
            return letter
    bare = re.match(r"\s*([VI])(?=_|in\b|out\b|cc\b|dd\b|[A-Z0-9]\b)", text)
    return bare[1] if bare else None


def _net_of(pin, known, only=None):
    """The nets that "pin 6" can mean: a net called that, else pin 6 of a chip (or of the part he named)."""
    named = {net for part in known.values() for net in part["pins"].values()
             if re.fullmatch(rf"(?:pin[ _-]?)?{pin}", net, re.I)}
    if named:
        return named
    return {part["pins"][pin] for ref, part in known.items()
            if pin in part["pins"] and (ref == only if only else ref.startswith("U"))}


def _node(text):
    """'point A' -> 'A', 'pin 6' -> 'pin6', 'VA' -> 'A', 'supply' -> 'supply'. None if no place is named."""
    between = re.search(r"\b(?:between|across)\s+(?:points?\s+|nodes?\s+)?([A-Z])\s+(?:and|to)\s+([A-Z])\b", text)
    if between:
        return between[1] + between[2]
    if m := POINT.search(text):
        return m[1].upper() if len(m[1]) == 1 else m[1]
    if m := PIN.search(text):
        return f"pin{m[1]}"
    for label, words in RAILS:
        if re.search(rf"\b(?:{words})\b", text, re.I):
            return label
    if m := re.match(r"\s*V_?([A-Z0-9]|cc|dd|pin\d+)\b", text):
        return m[1]
    return None


def _label(quantity, ref, known):
    letter, number = re.match(r"([A-Z]+)(\d+)", ref).groups()
    if OWN.get(quantity) == letter:
        return ref
    if letter == "R" and quantity in ("V", "I"):
        return f"{quantity}{number}"
    if quantity == "Q" and letter == "C" and f"Q{number}" not in known:  # Q<n> could be a transistor
        return f"Q{number}"
    return f"{quantity}_{ref}"


def infer(text, unit="", parts=None):
    """What to call this reading.

    Returns one of:
      {"label", "ref" (linked component or None), "node", "new" (refdes just invented, or None), "say"}
      {"question": one short question}   - store nothing, ask him
      {"label": None}                    - not an electrical quantity; keep the name he gave
    """
    text = " ".join(str(text or "").split())
    known = components(parts)
    quantity = _quantity(text, unit)
    refs = list(dict.fromkeys(f"{a.upper()}{b}" for a, b in REF.findall(text)))
    kind = next(((w, letter) for w, letter in KINDS if re.search(rf"\b{w}s?\b", text, re.I)), None)
    if re.search(r"\b(?:op|dc) amps?\b|\bop-amps?\b", text, re.I) and not str(unit or "").strip():
        quantity = _quantity(re.sub(r"\bop[- ]?amps?\b", "", text, flags=re.I), "")
    if quantity is None:
        # "R1 measured" with no unit says which part, not what was measured.
        return {"label": None}

    def done(label, ref=None, node=None, new=None):
        say = f"I've added {new} as a new {'LED' if kind and kind[0] == 'led' else NOUN[new[0]]}." if new else ""
        return {"label": label, "ref": ref, "node": node, "new": new, "say": say}

    if len(refs) > 1:
        return {"question": f"Which one is it, {_join(refs)}?"}
    pin = PIN.search(text)
    if refs and not (pin and refs[0].startswith("U")):
        ref = refs[0]
        if quantity in OWN and ref[0] in NOUN and OWN[quantity] != ref[0] and ref[0] in "RCL":
            return done(f"{quantity}_{ref}", ref, new=None if ref in known else ref)
        return done(_label(quantity, ref, known), ref, new=None if ref in known else ref)

    # A part named by kind, or the kind that a value quantity implies ("the resistance is 4.7k").
    letter = kind[1] if kind else OWN.get(quantity) or ("C" if quantity == "Q" else None)
    place = _node(text)
    near = bool(re.search(r"\b(?:near|by|next to|at|on)\b", text, re.I))
    if refs:  # "U1 pin 6"
        place = f"{refs[0]}_pin{pin[1]}"
    rail = place in ("supply", "in", "out") and not re.search(r"\b(?:across|through)\b", text, re.I)
    if (kind and not rail) or (letter and not place) or (quantity in OWN and near):
        led = bool(kind and kind[0] == "led")
        found = sorted((r for r, p in known.items() if re.fullmatch(("(?:D|LED)" if led else letter) + r"\d+", r)
                        and (not led or p["led"] or r.startswith("LED"))), key=_order)
        unsure = sorted((r for r, p in known.items() if led and re.fullmatch(r"D\d+", r)
                         and not p["led"] and not p["other"]), key=_order)
        if not found and unsure:
            return {"question": f"Is the LED {_join(unsure)}?"}
        if pin and near:
            nets = _net_of(pin[1], known, refs[0] if refs else None)
            found = [r for r in found if nets & set(known[r]["pins"].values())]
            if not found:
                return {"question": f"Which {NOUN[letter]} is that, by its label?"}
        if len(found) > 1:
            return {"question": f"Which one, {_join(found)}?"}
        if found:
            return done(_label(quantity, found[0], known), found[0])
        new = next_free(letter, known)
        return done(_label(quantity, new, {*known, new}), new, new=new)

    if place:
        if quantity == "I" and pin:
            nets = _net_of(pin[1], known, refs[0] if refs else None)
            on = sorted((r for r, p in known.items() if r[0] in "RCLDQ" and nets & set(p["pins"].values())), key=_order)
            if len(on) > 1:
                return {"question": f"Current through which one, {_join(on)}?"}
            if on:
                return done(_label(quantity, on[0], known), on[0])
        return done(f"{quantity}_{place}", node=place)

    return {"question": ASKS[quantity]}


def _own_words(name):
    """The words in `name` that are neither filler nor the kind of part."""
    text = re.sub(r"\bboard \w+|\bpin[ #]*\d+|\b[RCLDUQ]\d+\b", " ", name, flags=re.I)
    for word, _ in KINDS:
        text = re.sub(rf"\b{word}s?\b", " ", text, flags=re.I)
    return [w for w in re.findall(r"[A-Za-z0-9_]+", text) if w.lower() not in PLAIN]


def resolve(name, unit, parts):
    """What `infer` adds to labels.label_for when a reading is logged.

    Returns {} (the name already says it), {"question": ...}, or {"Label", "Component", "new", "say"}.
    """
    name = " ".join(str(name or "").split())
    if labels.LABEL_SHAPE.fullmatch(name):  # "R_load", "V_A", "I3": he already gave the label
        return {}
    refs, _ = labels._parts(name)
    pin = PIN.search(name)
    if refs and not (pin and refs[0].startswith("U") and re.search(r"\bnear\b|\bresistor\b", name, re.I)):
        return {}
    if _own_words(name) and not pin:  # "load resistor", "gate voltage", "open": keep what he called it
        return {}
    out = infer(name, unit, parts)
    plain = labels.label_for(name, unit)[0]
    has_kind = any(re.search(rf"\b{word}s?\b", name, re.I) for word, _ in KINDS)
    if "question" in out:
        # "supply current" already names the place; only ask when nothing does.
        nameless = plain.endswith("_meas") and not re.search(r"\b(?:node|point|net)\b", name, re.I)
        return out if has_kind or pin or nameless else {}
    if out["label"] is None or not (out["ref"] or out["node"] in ("supply", "in", "out")):
        return {}
    if not out["ref"] and out["label"] == plain:
        return {}
    return {"Label": out["label"], "Component": out["ref"] or "", "new": out["new"], "say": out["say"]}
