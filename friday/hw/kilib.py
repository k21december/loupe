"""Read KiCad's own symbol and footprint libraries, so pin numbers are looked up and never guessed."""
import os
import re
from functools import lru_cache
from pathlib import Path

NAME = re.compile(r"[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+")


class Q(str):
    """A quoted string in KiCad's s-expression files."""


def parse(text):
    stack = [[]]
    for m in re.finditer(r'\(|\)|"((?:[^"\\]|\\.)*)"|[^\s()"]+', text):
        token = m.group(0)
        if token == "(":
            stack.append([])
        elif token == ")":
            node = stack.pop()
            stack[-1].append(node)
        elif m.group(1) is not None:
            stack[-1].append(Q(re.sub(r"\\(.)", lambda e: "\n" if e[1] == "n" else e[1], m.group(1))))
        else:
            stack[-1].append(token)
    return stack[0][0]


def dump(node):
    if isinstance(node, list):
        return "(" + " ".join(dump(n) for n in node) + ")"
    if isinstance(node, Q):
        return '"' + node.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return str(node)


def children(node, tag):
    return [c for c in node if isinstance(c, list) and c and c[0] == tag]


def library_dir(kind):
    env = f"KICAD9_{kind}_DIR"
    sub = kind.lower() + "s"
    for path in (os.environ.get(env), f"/Applications/KiCad/KiCad.app/Contents/SharedSupport/{sub}",
                 f"/usr/share/kicad/{sub}"):
        if path and Path(path).is_dir():
            return Path(path)
    raise ValueError(f"KiCad {sub} not found; install KiCad 9 or set {env}")


def split(name):
    if not NAME.fullmatch(name or ""):
        raise ValueError(f"'{name}' is not a Library:Name")
    return name.split(":")


@lru_cache(maxsize=16)
def _library(lib):
    path = library_dir("SYMBOL") / f"{lib}.kicad_sym"
    if not path.is_file():
        raise ValueError(f"there is no symbol library '{lib}'")
    return {s[1]: s for s in children(parse(path.read_text(encoding="utf-8")), "symbol")}


def symbol(name):
    """The symbol, with any 'extends' parent merged in, renamed to Library:Name for a schematic."""
    lib, part = split(name)
    library = _library(lib)
    if part not in library:
        raise ValueError(f"there is no symbol '{name}'")
    node = library[part]
    parent = children(node, "extends")
    if parent:
        base_name = parent[0][1]
        own = {p[1]: p for p in children(node, "property")}
        merged = []
        for item in library[base_name][2:]:
            if isinstance(item, list) and item[0] == "property":
                merged.append(own.get(item[1], item))
            elif isinstance(item, list) and item[0] == "symbol":
                merged.append(["symbol", Q(item[1].replace(base_name, part, 1)), *item[2:]])
            else:
                merged.append(item)
        node = ["symbol", node[1], *merged]
    return ["symbol", Q(name), *node[2:]]


def pins(name):
    """[{number, name, type, x, y, angle}] in symbol coordinates."""
    out = []
    for unit in children(symbol(name), "symbol"):
        if unit[1].endswith("_2"):  # the De Morgan drawing of the same pins
            continue
        for pin in children(unit, "pin"):
            at = children(pin, "at")[0]
            out.append({"number": str(children(pin, "number")[0][1]), "name": str(children(pin, "name")[0][1]),
                        "type": pin[1], "x": float(at[1]), "y": float(at[2]), "angle": int(float(at[3]))})
    return out


def footprint_path(name):
    lib, part = split(name)
    path = library_dir("FOOTPRINT") / f"{lib}.pretty" / f"{part}.kicad_mod"
    if not path.is_file():
        raise ValueError(f"there is no footprint '{name}'")
    return path


def pads(name):
    text = footprint_path(name).read_text(encoding="utf-8")
    return {str(p[1]) for p in children(parse(text), "pad") if p[1] != ""}


def search(text, limit=20):
    """Symbol names containing the text, for picking a part."""
    needle = text.lower()
    out = []
    for path in sorted(library_dir("SYMBOL").glob("*.kicad_sym")):
        for m in re.finditer(r'^\t\(symbol "([^"]+)"', path.read_text(encoding="utf-8"), re.M):
            if needle in m[1].lower():
                out.append(f"{path.stem}:{m[1]}")
                if len(out) >= limit:
                    return out
    return out
