"""A schematic from a spoken description: KiCad symbols, ERC and a netlist check. No board layout.

The result sits in <project>/hardware/<name>/ like any design, and the dashboard's Map shows it.
"""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .. import store
from ..bench import hazard
from . import pipeline, schematic
from .spec import check

PINHEADER = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
# type: (symbol, through-hole footprint, KiCad pin numbers for ("a", "b")). a is + or anode.
TYPES = {
    "resistor": ("Device:R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", ("1", "2")),
    "capacitor": ("Device:C", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", ("1", "2")),
    "polarized_capacitor": ("Device:C_Polarized", "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm", ("1", "2")),
    "led": ("Device:LED", "LED_THT:LED_D5.0mm", ("2", "1")),
    "diode": ("Device:D", "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal", ("2", "1")),
    "battery": ("Device:Battery", PINHEADER, ("1", "2")),
    "switch": ("Switch:SW_SPST", PINHEADER, ("1", "2")),
}


def to_spec(name, parts, description=""):
    """Friday's simple part list -> a KiCad design spec. Anything else gives symbol, footprint and pins."""
    out = []
    for i, p in enumerate(parts):
        if not isinstance(p, dict):
            raise ValueError("each part is an object with ref, type, value, a and b")
        ref = str(p.get("ref", "")).strip().upper()
        kind = str(p.get("type", "")).strip().lower()
        if p.get("symbol"):
            symbol, footprint, pins = p["symbol"], p.get("footprint", ""), p.get("pins") or {}
        elif kind in TYPES:
            symbol, footprint, numbers = TYPES[kind]
            if p.get("a") in (None, "") or p.get("b") in (None, ""):
                raise ValueError(f"tell me what both ends of {ref} connect to")
            pins = dict(zip(numbers, (str(p["a"]), str(p["b"]))))
        else:
            raise ValueError(f"for {ref or 'that part'} give a type ({', '.join(TYPES)}) or a symbol and footprint")
        out.append({"ref": ref, "symbol": symbol, "footprint": footprint, "value": str(p.get("value", "")),
                    "pins": pins, "at": [10, 10 + 2 * i, 0]})
    clean = re.sub(r"[^A-Za-z0-9 _-]", "", str(name)).strip()[:40] or "circuit"
    return {"name": clean, "description": str(description)[:500], "drawn": True,
            "board": {"width": 100, "height": 100}, "parts": out}


def draw(spec, project_dir):
    check(spec)
    cli = pipeline.os.environ.get("LOUPE_KICAD_CLI") or shutil.which("kicad-cli") or (
        f"{pipeline.MAC}/MacOS/kicad-cli" if Path(pipeline.MAC).exists() else None)
    if not cli:
        raise ValueError("KiCad 9 is not installed (see INSTALL_ON_MAC.md)")
    name = spec["name"]
    out = pipeline.new_folder(Path(project_dir) / "hardware", name)
    sch, checks, problem = out / f"{name}.kicad_sch", [], ""
    with tempfile.TemporaryDirectory() as scratch:
        try:
            env = pipeline.kicad_env(scratch)
            text, _ = schematic.build(spec)
            sch.write_text(text, encoding="utf-8")
            libs = sorted({p["symbol"].split(":")[0] for p in spec["parts"]})
            rows = "".join(f'  (lib (name "{n}")(type "KiCad")(uri "${{KICAD9_SYMBOL_DIR}}/{n}.kicad_sym")'
                           f'(options "")(descr ""))\n' for n in libs)
            (out / "sym-lib-table").write_text(f"(sym_lib_table\n  (version 7)\n{rows})\n", encoding="utf-8")

            def kicad(*args):
                return pipeline.run([cli, *args], env, out)

            result = out / "sch-erc.json"
            kicad("sch", "erc", "--format", "json", "--severity-all", "-o", result, sch)
            checks.append(pipeline.verdict("ERC", json.loads(result.read_text(encoding="utf-8"))))
            net = out / f"{name}.net"
            kicad("sch", "export", "netlist", "-o", net, sch)
            checks.append({"name": "Netlist", "ok": pipeline.matches(spec, pipeline.netlist_pads(
                net.read_text(encoding="utf-8"))), "detail": "schematic connections compared with the request"})
            kicad("sch", "export", "pdf", "-o", out / "schematic.pdf", sch)
            pipeline.bom(spec, out / "bom.csv")
        except (ValueError, OSError, subprocess.TimeoutExpired) as e:
            problem = str(e)
    passed = not problem and len(checks) == 2 and all(c["ok"] for c in checks)
    words = f"{name} {spec.get('description', '')} " + " ".join(p["value"] for p in spec["parts"])
    report = {"name": out.name, "created": store.now(), "description": spec.get("description", ""),
              "passed": passed, "checks": checks, "folder": str(out), "hazard": hazard(words).strip(),
              "status": ("DRAFT schematic only, no board: ERC passes. Check values and ratings yourself."
                         if passed else "NOT DONE: " + (problem or "a check failed.")),
              "review": ["ERC does not check that the circuit does its job. No board was laid out."]}
    # spec.json goes last: the Map picks it up, so a half-made drawing is never shown.
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if passed:
        (out / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    return report
