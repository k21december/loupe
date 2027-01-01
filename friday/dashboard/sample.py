"""The "Load sample project" button. Made-up practice data, labeled SAMPLE, removable in one click."""
import json
import shutil
from pathlib import Path

from .. import chat, events, store
from ..bench import Bench

NAME = "SAMPLE Board 8"
MARKER = ".loupe-sample"
PHOTOS = Path(__file__).with_name("sample")


def load(root):
    base = Path(root) / NAME
    if (base / MARKER).exists():
        return NAME
    if base.exists():
        raise ValueError(f"a folder called {NAME} already exists and isn't the sample")
    base.mkdir(parents=True)
    (base / MARKER).write_text("Made by Loupe's 'Load sample project'. Safe to delete.\n", encoding="utf-8")
    bench = Bench(root)
    bench.project = store.Project(root, NAME)  # leaves the user's current project alone
    (base / "photos").mkdir()
    for photo in sorted(PHOTOS.glob("*.jpg")):
        shutil.copy2(photo, base / "photos" / photo.name)
    netlist = [{"name": "V1", "type": "V", "a": "VA", "b": "0", "value": 5},
               {"name": "R1", "type": "R", "a": "VA", "b": "VOUT", "value": 10000},
               {"name": "R2", "type": "R", "a": "VOUT", "b": "0", "value": 4700}]
    bench.save_board(8, "SAMPLE: 5 V divider, R1 10k over R2 4.7k", netlist=netlist)
    for name, value, unit, conf in (("V_A", 5.02, "V", 0.98), ("Vout", 1.62, "V", 0.97), ("Vout", 1.61, "V", 0.96),
                                    ("R1 measured", 9.81, "kohm", 0.95), ("R2 measured", 4.66, "kohm", 0.94),
                                    ("Vout", 1.60, "V", 0.97)):
        bench.project.submit({"type": "add", "sheet": "Readings", "row": {
            "Board": "8", "Name": name, "Value": value, "Unit": unit, "Time": store.now(), "Source": "sample",
            "Confidence": conf}})
    bench.calculate("vin*r2/(r1+r2)", {"vin": "V_A", "r1": "R1", "r2": "R2"}, board=8, label="SAMPLE expected Vout")
    bench.add_part(8, "Resistor", "10 kohm", 1, "SAMPLE: R1")
    bench.add_part(8, "Resistor", "4.7 kohm", 1, "SAMPLE: R2")
    bench.add_note(8, "SAMPLE: check that the ground clip is on the ground rail")
    photo = "photos/SAMPLE-board-a.jpg"
    parts = [("V1", "V", "5 V", 0.93, {"a": "VA", "b": "0"}, [0.44, 0.22, 0.07, 0.24]),
             ("R1", "R", "10 kΩ", 0.91, {"a": "VA", "b": "VOUT"}, [0.355, 0.355, 0.055, 0.075]),
             ("R2", "R", "4.7 kΩ", 0.62, {"a": "VOUT", "b": "0"}, [0.275, 0.54, 0.055, 0.065])]
    (base / "map.json").write_text(json.dumps({"highlight": "R2", "components": [
        {"ref": r, "type": t, "value": v, "confidence": c, "pins": p, "photo": photo, "box": b}
        for r, t, v, c, p, b in parts]}), encoding="utf-8")
    events.log(base, "heard", "SAMPLE: what should Vout be?")
    events.log(base, "flagged", "SAMPLE: R2 color bands are hard to read; get closer")
    return NAME


def remove(root):
    """Moves only the folder this module made to the trash (he may have added to it from the chat)."""
    base = Path(root) / NAME
    if base.is_symlink() or not (base / MARKER).is_file():
        raise ValueError("there is no sample project to remove")
    shutil.move(str(base), str(chat._trash_folder(root, "sample") / NAME))
