"""The README "done means" session as text: python3 -m friday.demo

No glasses, speech or Claude: a fixed script calls the same code the MCP tools call, against a new
temporary folder (never ~/Friday). The numbers are made up for the demo.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _use_venv():
    """Plain `python3` lacks the dependencies after install_mac.sh: switch to the venv."""
    try:
        import openpyxl  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        python = ROOT / ".venv" / "bin" / "python"
        if Path(sys.prefix) != ROOT / ".venv" and python.exists():
            os.chdir(ROOT)
            os.execv(python, [str(python), "-m", "friday.demo"])
        sys.exit("Dependencies are missing. Run ./install_mac.sh first.")


def run(home):
    from PIL import Image, ImageDraw

    from .bench import Bench

    bench = Bench(home)
    replies = []

    def you(text):
        print(f"\nYou:    {text}")

    def friday(text):
        replies.append(text)
        print(f"Friday: {text}")

    def say(out):
        if out.get("error"):
            raise RuntimeError(out["say"])
        friday(out["say"])
        return out

    def log(name, value, unit, **photo):
        you(f"Log {value:g} {unit} as {name} on board one.")
        say(bench.stage_reading(1, name, value, unit, **photo))
        you("Yes.")
        return say(bench.confirm_reading())["id"]

    meter = Path(home) / "stand-in-photo.png"
    picture = Image.new("RGB", (320, 120), "white")
    ImageDraw.Draw(picture).text((20, 50), "DEMO STAND-IN - not a real meter photo", fill="black")
    picture.save(meter)

    print("1. Save the board")
    you("Friday, board one is a 10 volt divider: R1 1k from in to out, R2 1k from out to ground. Save it.")
    say(bench.save_board(1, "10 V divider: R1 1k in to out, R2 1k out to ground", netlist=[
        dict(name="V1", type="V", a="in", b="gnd", value=10),
        dict(name="R1", type="R", a="in", b="out", value=1000),
        dict(name="R2", type="R", a="out", b="gnd", value=1000)]))

    print("\n2. Ten readings (the first carries a stand-in picture where the meter photo would go)")
    for i in range(10):
        photo = dict(photo_path=str(meter), source="camera") if i == 0 else {}
        voc = log("open circuit voltage", 5, "V", **photo)
        if i == 8:
            kept = voc  # the tenth reading is undone next

    print("\n3. Undo, average, sort, chart")
    you("Undo that.")
    say(bench.undo())
    you("Average the last five voltages.")
    say(bench.average_last(5, "V", board=1))
    you("Sort by voltage.")
    say(bench.view("V", board=1))
    you("Chart this.")
    say(bench.view("V", board=1, chart=True))

    print("\n4. Thevenin resistance (needs a loaded voltage and the load resistor)")
    loaded = log("loaded voltage", 2.5, "V")
    load = log("load resistor", 500, "ohm")
    you("What's the Thevenin resistance?")
    out = say(bench.calculate("thevenin_resistance_loaded", {"voc": kept, "vload": loaded, "rload": load},
                              board=1))
    print(f"        (work: {out['show_your_work']})")

    print("\n5. A wrong output reading")
    supply = log("supply", 10.01, "V")
    bad = log("output", 9.98, "V")
    you("Why does that output reading look wrong?")
    why = say(bench.diagnose(1, {"in": supply, "out": bad}))
    print(f"        (faults that fit: {', '.join(why['faults_that_fit'])}; confidence {why['confidence']})")

    print("\n6. Report")
    you("Make me the report.")
    report = say(bench.make_report(1, discussion="The output read 9.98 V against 5 V expected. "
                                   f"Faults that fit: {', '.join(why['faults_that_fit'])}."))

    print("\n7. Later, in a new session (live, Claude words these two answers from `recall`)")
    you("Note where I left off: check R2 with power off.")
    say(bench.save_board(1, left_off="check R2 with power off"))
    bench = Bench(home)  # restart: everything below comes from disk
    you("What was the circuit on board one?")
    friday(f"Board one is a {bench.recall(1)['boards'][0]['Description']}.")
    you("Where did I leave off?")
    friday(f"You left off here: {bench.recall(1)['boards'][0]['Left off']}.")

    return {"replies": replies, "workbook": report["workbook"], "report": report["file"]}


def main():
    _use_venv()
    home = Path(tempfile.mkdtemp(prefix="friday-demo-"))
    print("Friday text demo: scripted, no glasses or Claude, made-up numbers.\n")
    out = run(home)
    print(f"\nExcel:  {out['workbook']}\nReport: {out['report']}")
    if sys.platform == "darwin":
        print(f'Open the folder:  open "{home}"')


if __name__ == "__main__":
    main()
