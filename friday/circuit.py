"""DC fault finder: simulate each single fault and see which ones explain the measurements.

Handles resistors, DC voltage sources and diodes/LEDs. No AC, transistors or ICs.
"""

GROUND = ("0", "gnd", "GND")


def _solve(matrix, rhs):
    n = len(rhs)
    m = [row + [b] for row, b in zip(matrix, rhs)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-15:
            raise ValueError("circuit can't be solved (check for shorted sources)")
        m[c], m[p] = m[p], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][k] * x[k] for k in range(r + 1, n))) / m[r][r]
    return x


def _linear(parts, nodes, diode_on):
    """Modified nodal analysis. A conducting diode is its forward drop plus 1 ohm."""
    idx = {n: i for i, n in enumerate(nodes)}
    sources = [p for p in parts if p["type"] == "V" or (p["type"] == "D" and diode_on.get(p["name"]))]
    size = len(nodes) + len(sources)
    a = [[0.0] * size for _ in range(size)]
    z = [0.0] * size
    for i in range(len(nodes)):
        a[i][i] += 1e-9  # leak so floating nodes read 0 V
    for p in parts:
        if p["type"] == "R":
            g = 1.0 / p["value"]
            ends = [idx.get(p["a"]), idx.get(p["b"])]
            for i in ends:
                if i is not None:
                    a[i][i] += g
            if None not in ends:
                a[ends[0]][ends[1]] -= g
                a[ends[1]][ends[0]] -= g
    for k, p in enumerate(sources):
        row = len(nodes) + k
        for node, sign in ((p["a"], 1), (p["b"], -1)):
            if node in idx:
                a[idx[node]][row] += sign
                a[row][idx[node]] += sign
        z[row] = p["value"]
        if p["type"] == "D":
            a[row][row] = -1.0
    x = _solve(a, z)
    volts = {n: x[i] for n, i in idx.items()}
    currents = {p["name"]: x[len(nodes) + k] for k, p in enumerate(sources)}
    return volts, currents


def simulate(parts):
    nodes = sorted({p[e] for p in parts for e in ("a", "b")} - set(GROUND))
    diodes = [p for p in parts if p["type"] == "D"]
    if len(diodes) > 8:
        raise ValueError("too many diodes")
    for mask in range(2 ** len(diodes)):
        on = {d["name"]: bool(mask >> i & 1) for i, d in enumerate(diodes)}
        volts, currents = _linear(parts, nodes, on)
        def v(n):
            return volts.get(n, 0.0)
        if all(currents[d["name"]] >= -1e-9 if on[d["name"]]
               else v(d["a"]) - v(d["b"]) <= d["value"] + 1e-6 for d in diodes):
            return volts
    raise ValueError("no consistent diode state")


def normalise(netlist):
    """netlist items: {name, type: R|V|D, a, b, value}. a is + / anode. Values in ohms or volts."""
    parts = []
    for p in netlist:
        q = {"name": str(p["name"]), "type": str(p["type"]).upper(), "value": float(p["value"])}
        for end in ("a", "b"):
            q[end] = "0" if str(p[end]) in GROUND else str(p[end])
        if q["type"] not in ("R", "V", "D"):
            raise ValueError(f"I can only simulate R, V and D parts, not {q['type']}")
        if q["type"] == "R" and q["value"] <= 0:
            raise ValueError(f"{q['name']} needs a resistance above zero")
        parts.append(q)
    if not parts:
        raise ValueError("empty netlist")
    return parts


def variants(parts):
    """Yield (description, parts with that one fault)."""
    for i, p in enumerate(parts):
        rest = parts[:i] + parts[i + 1:]
        short = rest + [dict(p, type="R", value=1e-3)]
        name = p["name"]
        if p["type"] == "R":
            yield f"{name} open", rest
            yield f"{name} shorted", short
            yield f"{name} is 10x too big", rest + [dict(p, value=p["value"] * 10)]
            yield f"{name} is 10x too small", rest + [dict(p, value=p["value"] / 10)]
        elif p["type"] == "D":
            yield f"{name} open", rest
            yield f"{name} shorted", short
            yield f"{name} installed backwards", rest + [dict(p, a=p["b"], b=p["a"])]
        else:
            yield f"{name} supply dead or unplugged", rest + [dict(p, value=0.0)]


def diagnose(netlist, measured, rel_tol=0.05, abs_tol=0.05):
    """measured: node -> volts to ground. Returns expected values and every fault that fits."""
    parts = normalise(netlist)
    expected = simulate(parts)
    unknown = [n for n in measured if n not in expected and n not in GROUND]
    if unknown or not measured:
        raise ValueError(f"measure one of these nodes: {', '.join(expected)}")

    def fit(volts):
        worst = total = 0.0
        for node, m in measured.items():
            off = abs(volts.get(node, 0.0) - m) / max(abs_tol, rel_tol * abs(m))
            worst, total = max(worst, off), total + off * off
        return worst, (total / len(measured)) ** 0.5

    healthy = fit(expected)[0] <= 1
    results = []
    for label, p in variants(parts):
        try:
            volts = simulate(p)
        except ValueError:
            continue
        worst, rms = fit(volts)
        results.append({"fault": label, "worst": worst, "rms": rms, "volts": volts})
    results.sort(key=lambda r: r["rms"])
    matches = [r for r in results if r["worst"] <= 1]
    if matches:  # keep only those about as good as the best one
        matches = [r for r in matches if r["rms"] <= matches[0]["rms"] + 0.5]
    next_test = None
    if len(matches) > 1:
        spread = {n: max(r["volts"].get(n, 0) for r in matches) - min(r["volts"].get(n, 0) for r in matches)
                  for n in expected if n not in measured}
        if spread and max(spread.values()) > abs_tol:
            next_test = max(spread, key=spread.get)
    return {
        "expected_volts": {n: round(v, 4) for n, v in expected.items()},
        "matches_design": healthy,
        "faults_that_fit": [] if healthy else [r["fault"] for r in matches],
        "measure_next": next_test,
    }
