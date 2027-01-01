"""Run a whole design. A design only "passes" if KiCad's ERC and DRC say so; it is always a draft for review."""
import csv
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from .. import store
from ..bench import hazard
from . import kilib, schematic
from .spec import check

MAC = "/Applications/KiCad/KiCad.app/Contents"
# KiCad's defaults are stricter than some of KiCad's own footprints (0.2 mm thermal vias under ESP32 modules,
# 0.19 mm pad-to-peg on USB-C). Still ordinary 2-layer fab limits, and the review list says so.
RULES = {"min_through_hole_diameter": 0.2, "min_hole_clearance": 0.19, "min_resolved_spokes": 1,
         "min_track_width": 0.15, "min_clearance": 0.15}
REVIEW = ["DRC ran with 0.15 mm track/space, 0.2 mm holes and 0.19 mm hole clearance: confirm your fab does that, and the price.",
          "ERC and DRC do not check that the circuit does its job: check pinouts, values and ratings against datasheets.",
          "Check footprints against the exact parts you would buy, and the layout around power and antennas.",
          "Do not order until you have reviewed it. Loupe never orders anything."]


def tool(env, default, what):
    path = os.environ.get(env) or (default if default and Path(default).exists() else None)
    if not path:
        raise ValueError(f"{what} not found (set {env}); see LOUPE.md")
    return path


def kicad_env(scratch):
    """KiCad insists on writing settings; keep that out of his real setup."""
    env = {**os.environ, "HOME": scratch, "KICAD_CONFIG_HOME": scratch}
    env["KICAD9_SYMBOL_DIR"] = str(kilib.library_dir("SYMBOL"))
    env["KICAD9_FOOTPRINT_DIR"] = str(kilib.library_dir("FOOTPRINT"))
    return env


def run(command, env, cwd, timeout=300):
    done = subprocess.run([str(c) for c in command], env=env, cwd=cwd, capture_output=True, text=True,
                          timeout=timeout)
    if done.returncode:
        tail = (done.stderr or done.stdout).strip().splitlines()[-4:]
        raise ValueError(f"{Path(str(command[0])).name} failed: {' | '.join(tail)}")
    return done.stdout


def violations(report):
    """Every violation in a KiCad JSON report (ERC nests them by sheet)."""
    found = list(report.get("violations", []))
    for sheet in report.get("sheets", []):
        found += sheet.get("violations", [])
    return found + report.get("unconnected_items", []) + report.get("schematic_parity", [])


def verdict(name, report):
    found = violations(report)
    errors = [v for v in found if v.get("severity") == "error"]
    detail = f"{len(errors)} errors, {len(found) - len(errors)} warnings"
    kinds = sorted({v.get("description", v.get("type", "?")) for v in found})
    if kinds:
        detail += ": " + "; ".join(kinds[:6])
    return {"name": name, "ok": not errors, "detail": detail}


def netlist_pads(text):
    """{"R1.2": "/GND"} from KiCad's exported netlist."""
    tree = kilib.parse(text)
    out = {}
    for net in kilib.children(kilib.children(tree, "nets")[0], "net"):
        name = str(kilib.children(net, "name")[0][1])
        for node in kilib.children(net, "node"):
            out[f"{kilib.children(node, 'ref')[0][1]}.{kilib.children(node, 'pin')[0][1]}"] = name
    return out


def matches(spec, pads):
    """Does the schematic KiCad read connect exactly what the spec asked for?"""
    return all(pads.get(f"{p['ref']}.{n}") == f"/{net}" for p in spec["parts"]
               for n, net in (p.get("pins") or {}).items())


def new_folder(parent, name):
    """Never write over an earlier design."""
    for i in range(1, 1000):
        folder = parent / (name if i == 1 else f"{name}-{i}")
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            continue
    raise ValueError("too many designs with that name")


def bom(spec, path):
    groups = {}
    for p in spec["parts"]:
        groups.setdefault((str(p.get("value", "")), p["footprint"], str(p.get("lcsc", ""))), []).append(p["ref"])

    def cell(text):  # a value starting with = must not become a spreadsheet formula
        return "'" + text if text[:1] in "=+-@" else text

    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Value", "Footprint", "LCSC", "Qty", "References"])
        for (value, footprint, lcsc), refs in groups.items():
            w.writerow([cell(value), footprint, cell(lcsc), len(refs), " ".join(refs)])


def design(spec, project_dir):
    """Build the design under <project_dir>/hardware/ and return its report."""
    check(spec)
    cli = (os.environ.get("LOUPE_KICAD_CLI") or shutil.which("kicad-cli")
           or (f"{MAC}/MacOS/kicad-cli" if Path(MAC).exists() else None))
    if not cli:
        raise ValueError("KiCad 9 is not installed (see INSTALL_ON_MAC.md)")
    python = tool("LOUPE_KICAD_PYTHON", f"{MAC}/Frameworks/Python.framework/Versions/Current/bin/python3",
                  "KiCad's Python")
    brew = "/opt/homebrew/opt/openjdk@21/bin/java"  # macOS's own /usr/bin/java is only a placeholder
    java = os.environ.get("LOUPE_JAVA") or (brew if Path(brew).exists() else shutil.which("java"))
    router = tool("LOUPE_FREEROUTING", str(Path("~/.config/loupe/freerouting.jar").expanduser()), "Freerouting")
    if not java:
        raise ValueError("Java 21 is not installed (brew install openjdk@21)")

    name = spec["name"]
    out = new_folder(Path(project_dir) / "hardware", name)
    checks, report = [], {"name": out.name, "created": store.now(), "description": spec.get("description", ""),
                          "passed": False, "checks": []}
    files = {k: out / f"{name}.{k}" for k in ("kicad_sch", "kicad_pcb", "kicad_pro", "dsn", "ses", "net")}
    with tempfile.TemporaryDirectory() as scratch:
        env = kicad_env(scratch)
        try:
            (out / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
            text, ids = schematic.build(spec)
            files["kicad_sch"].write_text(text, encoding="utf-8")
            files["kicad_pro"].write_text(json.dumps({"meta": {"filename": files["kicad_pro"].name, "version": 3}}))
            for table, var, ext, key in (("sym", "SYMBOL", ".kicad_sym", "symbol"),
                                         ("fp", "FOOTPRINT", ".pretty", "footprint")):
                libs = {p[key].split(":")[0] for p in spec["parts"]} | ({"power"} if table == "sym" else set())
                rows = "".join(f'  (lib (name "{n}")(type "KiCad")(uri "${{KICAD9_{var}_DIR}}/{n}{ext}")'
                               f'(options "")(descr ""))\n' for n in sorted(libs))
                (out / f"{table}-lib-table").write_text(f"({table}_lib_table\n  (version 7)\n{rows})\n")

            def kicad(*args):
                return run([cli, *args], env, out)

            def rule_check(kind, label, *extra):
                result = out / f"{kind[0]}-{label.lower()}.json"
                kicad(kind[0], kind[1], "--format", "json", "--severity-all", *extra, "-o", result,
                      files["kicad_sch" if kind[0] == "sch" else "kicad_pcb"])
                checks.append(verdict(label, json.loads(result.read_text(encoding="utf-8"))))
                return checks[-1]["ok"]

            erc_ok = rule_check(("sch", "erc"), "ERC")
            kicad("sch", "export", "netlist", "-o", files["net"], files["kicad_sch"])
            pads = netlist_pads(files["net"].read_text(encoding="utf-8"))
            checks.append({"name": "Netlist", "ok": matches(spec, pads),
                           "detail": "schematic connections compared with the request"})
            kicad("sch", "export", "pdf", "-o", out / "schematic.pdf", files["kicad_sch"])
            bom(spec, out / "bom.csv")
            if not (erc_ok and checks[-1]["ok"]):
                raise ValueError("fix the schematic checks before a board is laid out")

            job = {"pcb": str(files["kicad_pcb"]), "dsn": str(files["dsn"]), "ses": str(files["ses"]),
                   "width": spec["board"]["width"], "height": spec["board"]["height"], "pads": pads,
                   "ground": "/GND" if "/GND" in pads.values() else None,
                   "parts": [{"ref": p["ref"], "footprint": p["footprint"], "value": str(p.get("value", "")),
                              "footprint_dir": str(kilib.footprint_path(p["footprint"]).parent),
                              "uuid": str(ids[p["ref"]]), "at": p["at"]} for p in spec["parts"]]}
            job_file = Path(scratch) / "job.json"
            job_file.write_text(json.dumps(job), encoding="utf-8")
            script = Path(__file__).with_name("board.py")
            run([python, script, "place", job_file], env, out)
            for _ in range(6):  # a later pass often completes what an earlier one gave up on
                run([java, "-Djava.awt.headless=true", f"-Duser.home={scratch}", "-jar", router, "--gui.enabled=false",
                     "--usage_and_diagnostic_data.disable_analytics=true", "-de", files["dsn"], "-do", files["ses"],
                     "-mp", "20", "-mt", "1"], env, scratch, timeout=600)
                if run([python, script, "routes", job_file], env, out).split()[-1] == "0":
                    break
            run([python, script, "finish", job_file], env, out)
            project = json.loads(files["kicad_pro"].read_text(encoding="utf-8"))
            project.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rules", {}).update(RULES)
            files["kicad_pro"].write_text(json.dumps(project, indent=2), encoding="utf-8")
            rule_check(("pcb", "drc"), "DRC", "--schematic-parity")

            fab = out / "gerbers"
            fab.mkdir()
            kicad("pcb", "export", "gerbers", "-l", "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts",
                  "-o", f"{fab}/", files["kicad_pcb"])
            kicad("pcb", "export", "drill", "-o", f"{fab}/", files["kicad_pcb"])
            with zipfile.ZipFile(out / "gerbers-DRAFT.zip", "w", zipfile.ZIP_DEFLATED) as z:
                for f in sorted(fab.iterdir()):
                    z.write(f, f.name)
            (out / "renders").mkdir()
            for side in ("top", "bottom"):
                kicad("pcb", "render", "--side", side, "-o", out / "renders" / f"{side}.png", files["kicad_pcb"])
        except (ValueError, OSError, subprocess.TimeoutExpired) as e:
            report["problem"] = str(e)
    report["checks"] = checks
    report["passed"] = not report.get("problem") and len(checks) == 3 and all(c["ok"] for c in checks)
    report["status"] = ("DRAFT for your review: ERC and DRC pass. Not ready to order until you have checked it."
                        if report["passed"] else "NOT DONE: " + report.get("problem", "a check failed."))
    report["hazard"] = hazard(f"{name} {spec.get('description', '')}").strip()
    report["review"] = REVIEW + [str(n) for n in spec.get("review_notes", [])]
    report["folder"] = str(out)
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
