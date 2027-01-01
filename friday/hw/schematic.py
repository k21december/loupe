"""Write a .kicad_sch from a spec: real library symbols, one net label on every connected pin."""
import uuid

from . import kilib
from .kilib import Q

FONT = ["effects", ["font", ["size", "1.27", "1.27"]]]
# Label rotation that points away from the symbol, by the pin's own angle.
AWAY = {0: (180, "right"), 180: (0, "left"), 90: (270, "right"), 270: (90, "left")}


def uid(*parts):
    """Stable IDs: the board links back to these symbols."""
    return Q(uuid.uuid5(uuid.NAMESPACE_URL, "loupe/" + "/".join(parts)))


def build(spec):
    """Return (schematic text, {ref: symbol uuid})."""
    name = spec["name"]
    root = uid(name)
    lib, body, ids = {}, [], {}

    def place(ref, symbol, value, footprint, x, y, nets):
        lib.setdefault(symbol, kilib.symbol(symbol))
        ids[ref] = uid(name, ref)
        hidden = ref.startswith("#")
        props = [["property", Q(key), Q(text), ["at", str(x), str(y - dy), "0"],
                  FONT + ([["hide", "yes"]] if hide else [])]
                 for key, text, dy, hide in (("Reference", ref, 17.78, hidden), ("Value", value, 15.24, False),
                                             ("Footprint", footprint, 0, True))]
        body.append(["symbol", ["lib_id", Q(symbol)], ["at", str(x), str(y), "0"], ["unit", "1"],
                     ["in_bom", "no" if hidden else "yes"], ["on_board", "yes"], ["dnp", "no"],
                     ["uuid", ids[ref]], *props,
                     ["instances", ["project", Q(name), ["path", Q("/" + root), ["reference", Q(ref)],
                                                         ["unit", "1"]]]]])
        done = set()
        for pin in kilib.pins(symbol):
            px, py = round(x + pin["x"], 4), round(y - pin["y"], 4)
            net = nets.get(pin["number"])
            if (px, py, net) in done:  # stacked pins share one point
                continue
            done.add((px, py, net))
            if net:
                angle, side = AWAY[pin["angle"]]
                body.append(["label", Q(net), ["at", str(px), str(py), str(angle)],
                             ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", side, "bottom"]],
                             ["uuid", uid(name, ref, pin["number"])]])
            elif pin["type"] != "no_connect" and not any(
                    nets.get(o["number"]) for o in kilib.pins(symbol) if (o["x"], o["y"]) == (pin["x"], pin["y"])):
                body.append(["no_connect", ["at", str(px), str(py)], ["uuid", uid(name, ref, pin["number"])]])

    # A wide grid (multiples of 1.27 mm) so symbols and labels never touch.
    cell = 63.5
    for i, p in enumerate(spec["parts"]):
        place(p["ref"], p["symbol"], str(p.get("value", "")), p["footprint"],
              cell + (i % 4) * cell, cell + (i // 4) * cell, {str(k): v for k, v in (p.get("pins") or {}).items()})
    for i, net in enumerate(spec.get("power_flags", [])):
        place(f"#FLG{i + 1:02d}", "power:PWR_FLAG", "PWR_FLAG", "", cell * 5, cell + i * 25.4, {"1": net})
    sheet = ["kicad_sch", ["version", "20250114"], ["generator", Q("loupe")], ["generator_version", Q("9.0")],
             ["uuid", root], ["paper", Q("A1")], ["lib_symbols", *lib.values()], *body,
             ["sheet_instances", ["path", Q("/"), ["page", Q("1")]]]]
    return kilib.dump(sheet) + "\n", ids
