"""Electrical engineering labels for logged readings.

The label comes from what was measured (the unit) and what it was measured on (the name):

    R3 resistance of R3       C1 capacitance of C1       L2 inductance of L2
    V3 voltage across R3      I3 current through R3      Q1 charge on C1
    V_C1, I_D1, V_Q1, P_R3: any other part keeps its reference designator, so it can't clash with a resistor
    V_A, V_pin6, V_supply, V_out, V_U1_pin6: a named node or space

A bare Q<n> is always a charge. Transistor Q1 only ever shows up as V_Q1, I_Q1 and so on.
A second reading with the same label gets the ID V3.2, then V3.3; its Label stays V3.
Calculations are CALC1, CALC2, ... so they can't be mistaken for capacitors.
"""
import re

from . import calc

# SI unit -> quantity letter
QUANTITY = {"V": "V", "A": "I", "Ω": "R", "F": "C", "C": "Q", "H": "L", "W": "P", "Hz": "f", "s": "t",
            "J": "E", "degC": "T", "": "x"}
# The part whose own value this quantity is: resistance of R3 is just "R3".
OWN = {"R": "R", "C": "C", "L": "L"}
# The part a bare numbered quantity belongs to: V3 and I3 are on R3, Q1 is on C1.
BARE = {"V": "R", "I": "R", "Q": "C"}

WORDS = {"resistor": "R", "capacitor": "C", "inductor": "L", "diode": "D", "transistor": "Q"}
PART = re.compile(r"(?<![A-Za-z0-9])(?:(LED|SW|BT|[RCLDUQJ])|([RC]) |(resistor|capacitor|inductor|diode|transistor) ?)"
                  r"(\d{1,3})(?![A-Za-z0-9])", re.I)
FILLER = {"voltage", "volts", "volt", "current", "amps", "resistance", "capacitance", "inductance", "charge",
          "power", "frequency", "temperature", "drop", "across", "through", "into", "at", "on", "of", "the",
          "between", "and", "node", "point", "measured", "measurement", "reading", "value", "my", "is", "dc"}
# Something written like a label, so a calculation input of this shape is an entry ID, not a number.
LABEL_SHAPE = re.compile(r"(CALC\d+|[RCLVIQPfTtEx]\d+|[RCLVIQPfTtEx]_[A-Za-z0-9_]+)(\.\d+)?", re.I)


def _parts(name):
    """Reference designators named in the text, and the text without them."""
    found = []

    def take(m):
        word = m.group(3)
        kind = WORDS[word.lower()] if word else (m.group(1) or m.group(2)).upper()
        found.append(f"{kind}{m.group(4)}")
        return " "

    rest = PART.sub(take, name)
    return list(dict.fromkeys(found)), rest


def _node(text, quantity):
    """'pin 6' -> 'pin6', 'Vout' -> 'out', 'supply voltage' -> 'supply', 'node A' -> 'A'."""
    text = re.sub(r"\bboard \w+", " ", text, flags=re.I)
    text = re.sub(r"\bpin[ #]*(\d+)", r"pin\1", text, flags=re.I)
    words = []
    for word in re.findall(r"[A-Za-z0-9]+", text):
        # "Vout", "VA", "Isupply": the leading letter is the quantity, not part of the node's name.
        if len(word) > 1 and word[0].upper() == quantity.upper() and word.lower() not in FILLER \
                and (word[0].isupper() and len(word) <= 7):
            word = word[1:]
        elif word.upper() == quantity.upper() and len(word) == 1:
            continue
        if word.lower() not in FILLER:
            words.append(word)
    return "_".join(words)[:30]


def label_for(name, unit):
    """(label, component) for a reading called `name` in `unit`. component is '' for a node."""
    try:
        quantity = QUANTITY.get(calc.parse_unit(str(unit or ""))[1], "x")
    except ValueError:
        quantity = "x"
    name = " ".join(str(name or "").split())

    # Already a label: "V3", "I3", "Q1", "VR3", "IC1".
    m = re.fullmatch(r"([VIQ])(\d{1,3})", name, re.I)
    if m and m.group(1).upper() == quantity:
        return f"{quantity}{m.group(2)}", f"{BARE[quantity]}{m.group(2)}"
    m = re.fullmatch(r"([VIQP])_?([RCLDQU]\d{1,3})", name, re.I)
    if m and m.group(1).upper() == quantity:
        name = m.group(2)

    parts, rest = _parts(name)
    if len(parts) == 1:
        ref = parts[0]
        kind, number = re.match(r"([A-Z]+)(\d+)", ref).groups()
        pin = re.search(r"\bpin[ #]*(\d+)", rest, re.I)
        if pin:
            return f"{quantity}_{ref}_pin{pin.group(1)}", ref
        if OWN.get(quantity) == kind:
            return ref, ref
        if BARE.get(quantity) == kind:
            return f"{quantity}{number}", ref
        return f"{quantity}_{ref}", ref
    node = _node(name, quantity)  # no part, or between several parts
    return f"{quantity}_{node or 'meas'}", ""


def unique(label, taken):
    """`label`, or label.2, label.3 ... Case is ignored, because Excel's MATCH ignores it."""
    used = {str(i).casefold() for i in taken}
    out, n = label, 1
    while out.casefold() in used:
        n += 1
        out = f"{label}.{n}"
    return out


def assign(row, taken):
    """A new Readings row with its ID, Label and Component filled in.

    A caller that has worked the label out itself (from the board's parts, say) passes Label and Component.
    """
    label, component = label_for(row.get("Name"), row.get("Unit"))
    if row.get("Label"):
        label, component = str(row["Label"]), row.get("Component") or ""
    return {"ID": unique(label, taken), **row, "Label": label, "Component": component}


def canonical(item_id, ids):
    """The ID as it is stored ('v_pin6' -> 'V_pin6'), or the text unchanged if there is none."""
    text = str(item_id).strip()
    return next((i for i in ids if i.casefold() == text.casefold()), text)
