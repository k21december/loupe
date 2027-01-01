"""All of Friday's arithmetic: units, a safe expression evaluator, and the matching Excel formula."""
import ast
import math

# Dimensions are exponents of (volt, amp, second, kelvin).
NONE = (0, 0, 0, 0)
UNITS = {
    "V": (1, 0, 0, 0), "A": (0, 1, 0, 0), "Ω": (1, -1, 0, 0), "W": (1, 1, 0, 0),
    "F": (-1, 1, 1, 0), "H": (1, -1, 1, 0), "Hz": (0, 0, -1, 0), "s": (0, 0, 1, 0),
    "J": (1, 1, 1, 0), "C": (0, 1, 1, 0), "degC": (0, 0, 0, 1),
}
WORDS = {
    "v": "V", "volt": "V", "volts": "V", "a": "A", "amp": "A", "amps": "A", "ampere": "A",
    "amperes": "A", "ω": "Ω", "ohm": "Ω", "ohms": "Ω", "w": "W", "watt": "W", "watts": "W",
    "f": "F", "farad": "F", "farads": "F", "h": "H", "henry": "H", "henries": "H",
    "hz": "Hz", "hertz": "Hz", "s": "s", "sec": "s", "second": "s", "seconds": "s",
    "j": "J", "joule": "J", "joules": "J", "coulomb": "C", "coulombs": "C",
    "degc": "degC", "°c": "degC", "celsius": "degC",
}
# Symbol prefixes are case sensitive (m = milli, M = mega); spoken words are not.
SYMBOL_PREFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3,
                 "K": 1e3, "M": 1e6, "G": 1e9}
WORD_PREFIX = {"pico": 1e-12, "nano": 1e-9, "micro": 1e-6, "milli": 1e-3, "kilo": 1e3, "kil": 1e3,
               "mega": 1e6, "meg": 1e6, "giga": 1e9}


def parse_unit(text):
    """Return (multiplier to SI, SI unit symbol). Raises ValueError on anything unclear."""
    t = (text or "").strip()
    if t == "":
        return 1.0, ""
    if t.lower() in ("%", "percent"):
        return 0.01, ""
    if t.lower() in WORDS:
        return 1.0, WORDS[t.lower()]
    for word, mult in WORD_PREFIX.items():
        rest = t[len(word):].strip().lower()
        if t.lower().startswith(word) and rest in WORDS:
            return mult, WORDS[rest]
    if len(t) > 1 and t[0] in SYMBOL_PREFIX and t[1:].strip().lower() in WORDS:
        return SYMBOL_PREFIX[t[0]], WORDS[t[1:].strip().lower()]
    if t in ("k", "K", "M"):  # "4.7 k" means kilo-ohms on a bench
        return SYMBOL_PREFIX[t], "Ω"
    raise ValueError(f"I don't know the unit '{text}'")


def parse_quantity(text):
    """'4.7 kohm' -> (4700.0, 'Ω'). A bare number is dimensionless."""
    parts = str(text).strip().split(None, 1)
    if not parts:
        raise ValueError("empty quantity")
    value = float(parts[0])
    mult, unit = parse_unit(parts[1] if len(parts) > 1 else "")
    if not math.isfinite(value):
        raise ValueError("value must be a finite number")
    return value * mult, unit


def dim_of(unit):
    return UNITS.get(unit, NONE)


def unit_of(dim):
    if dim == NONE:
        return ""
    for name, d in UNITS.items():
        if all(abs(x - y) < 1e-9 for x, y in zip(d, dim)):
            return name
    return "·".join(f"{n}^{e:g}" for n, e in zip(("V", "A", "s", "K"), dim) if e)


def pretty(value, unit):
    """Speakable engineering notation with 4 significant figures."""
    if unit in ("", "%", "degC") or unit not in UNITS or value == 0:
        return f"{value:.4g} {unit}".strip()
    for mult, p in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"),
                    (1e-9, "n"), (1e-12, "p")):
        if abs(float(f"{value:.4g}")) >= mult:
            return f"{value / mult:.4g} {p}{unit}"
    return f"{value:.4g} {unit}"


_BIN = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "^"}
_SAME = {"min": ("MIN", min), "max": ("MAX", max),
         "average": ("AVERAGE", lambda *v: sum(v) / len(v)), "sum": ("SUM", lambda *v: sum(v))}
_PURE = {"exp": ("EXP", math.exp), "ln": ("LN", math.log), "log10": ("LOG10", math.log10),
         "sin": ("SIN", math.sin), "cos": ("COS", math.cos), "tan": ("TAN", math.tan),
         "atan": ("ATAN", math.atan)}


def _same_dim(items):
    first = items[0][1]
    for _, d, _ in items[1:]:
        if any(abs(x - y) > 1e-9 for x, y in zip(first, d)):
            raise ValueError(f"unit mismatch: {unit_of(first) or 'number'} with {unit_of(d) or 'number'}")
    return first


def evaluate(expression, variables):
    """variables: name -> (SI value, unit, excel text). Returns (value, unit, excel formula body)."""
    if len(expression) > 500:
        raise ValueError("expression too long")

    def walk(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return float(n.value), NONE, repr(n.value)
        if isinstance(n, ast.Name):
            if n.id in variables:
                v, u, x = variables[n.id]
                return float(v), dim_of(u), x
            if n.id == "pi":
                return math.pi, NONE, "PI()"
            raise ValueError(f"no value given for '{n.id}'")
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v, d, x = walk(n.operand)
            return (-v, d, f"(-{x})") if isinstance(n.op, ast.USub) else (v, d, x)
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            a, b = walk(n.left), walk(n.right)
            x = f"({a[2]}{_BIN[type(n.op)]}{b[2]})"
            if isinstance(n.op, (ast.Add, ast.Sub)):
                d = _same_dim([a, b])
                return (a[0] + b[0] if isinstance(n.op, ast.Add) else a[0] - b[0]), d, x
            if isinstance(n.op, ast.Mult):
                return a[0] * b[0], tuple(p + q for p, q in zip(a[1], b[1])), x
            if isinstance(n.op, ast.Div):
                return a[0] / b[0], tuple(p - q for p, q in zip(a[1], b[1])), x
            if b[1] != NONE or abs(b[0]) > 100:
                raise ValueError("exponent must be a small plain number")
            return math.pow(a[0], b[0]), tuple(p * b[0] for p in a[1]), x
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.args and not n.keywords:
            name = n.func.id
            args = [walk(a) for a in n.args]
            xs = ",".join(a[2] for a in args)
            if name in _SAME:
                d = _same_dim(args)
                return _SAME[name][1](*[a[0] for a in args]), d, f"{_SAME[name][0]}({xs})"
            if name == "parallel":
                d = _same_dim(args)
                total = 1 / sum(1 / a[0] for a in args)
                return total, d, "(1/(" + "+".join(f"1/{a[2]}" for a in args) + "))"
            if len(args) == 1 and name == "sqrt":
                return math.sqrt(args[0][0]), tuple(p / 2 for p in args[0][1]), f"SQRT({xs})"
            if len(args) == 1 and name == "abs":
                return abs(args[0][0]), args[0][1], f"ABS({xs})"
            if len(args) == 1 and name in _PURE:
                if args[0][1] != NONE:
                    raise ValueError(f"{name}() needs a plain number, got {unit_of(args[0][1])}")
                return _PURE[name][1](args[0][0]), NONE, f"{_PURE[name][0]}({xs})"
        raise ValueError("that expression uses something I don't allow")

    try:
        value, dim, excel = walk(ast.parse(expression, mode="eval").body)
    except ZeroDivisionError:
        raise ValueError("that divides by zero; check the readings")
    except (SyntaxError, OverflowError) as e:
        raise ValueError(f"can't evaluate that: {e}")
    if not math.isfinite(value):
        raise ValueError("result is not a finite number")
    return value, unit_of(dim), excel


# name -> (expression, {input: required SI unit, None = any}, result unit override)
FORMULAS = {
    "thevenin_resistance_loaded": ("(voc - vload) / vload * rload", {"voc": "V", "vload": "V", "rload": "Ω"}, None),
    "thevenin_resistance_short": ("voc / isc", {"voc": "V", "isc": "A"}, None),
    "power_vi": ("v * i", {"v": "V", "i": "A"}, None),
    "power_vr": ("v**2 / r", {"v": "V", "r": "Ω"}, None),
    "power_ir": ("i**2 * r", {"i": "A", "r": "Ω"}, None),
    "ohms_voltage": ("i * r", {"i": "A", "r": "Ω"}, None),
    "ohms_current": ("v / r", {"v": "V", "r": "Ω"}, None),
    "ohms_resistance": ("v / i", {"v": "V", "i": "A"}, None),
    "percent_error": ("abs(measured - expected) / abs(expected) * 100",
                      {"measured": None, "expected": None}, "%"),
    "divider_output": ("vin * r2 / (r1 + r2)", {"vin": "V", "r1": "Ω", "r2": "Ω"}, None),
    "series_resistance": ("r1 + r2", {"r1": "Ω", "r2": "Ω"}, None),
    "parallel_resistance": ("parallel(r1, r2)", {"r1": "Ω", "r2": "Ω"}, None),
    "rc_time_constant": ("r * c", {"r": "Ω", "c": "F"}, None),
    "rc_cutoff": ("1 / (2 * pi * r * c)", {"r": "Ω", "c": "F"}, None),
    "led_resistor": ("(vs - vf) / i", {"vs": "V", "vf": "V", "i": "A"}, None),
}


def run(formula, variables):
    """formula is a FORMULAS name or a raw expression. Returns (value, unit, excel, expression)."""
    if formula not in FORMULAS:
        value, unit, excel = evaluate(formula, variables)
        return value, unit, excel, formula
    expression, needs, override = FORMULAS[formula]
    for name, unit in needs.items():
        if name not in variables:
            raise ValueError(f"{formula} needs {', '.join(needs)}")
        if unit is not None and variables[name][1] != unit:
            raise ValueError(f"{name} must be in {unit}, got {variables[name][1] or 'a plain number'}")
    value, unit, excel = evaluate(expression, variables)
    return value, override or unit, excel, expression
