"""Score meter-photo readings. A missing, unreadable or wrong answer is a miss.

photos/labels.csv       file,value,unit   (what the meter really shows; written by you)
photos/predictions.csv  file,value,unit   (what Friday read; blank value = "I can't read it")

Works with any number of photos and reports X of N, where N is the number of rows in labels.csv.
Photos in the folder that have no label are listed, so none drops out of the score unnoticed.

Usage: python3 tools/meter_eval.py photos/
"""
import csv
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from friday import calc  # noqa: E402
from friday.bench import IMAGE_TYPES  # noqa: E402


def load(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    out = {r["file"].strip(): r for r in rows}
    if len(out) != len(rows):
        raise SystemExit(f"{path.name} lists the same file twice")
    return out


def score(folder):
    folder = Path(folder)
    labels, got = load(folder / "labels.csv"), load(folder / "predictions.csv")
    right, asked, wrong = [], [], []
    for name, truth in labels.items():
        guess = got.get(name)
        if not guess or not (guess.get("value") or "").strip():
            asked.append(name)
            continue
        try:
            a = calc.parse_quantity(f"{truth['value']} {truth['unit']}")
            b = calc.parse_quantity(f"{guess['value']} {guess['unit']}")
            ok = a[1] == b[1] and math.isclose(a[0], b[0], rel_tol=1e-9, abs_tol=1e-15)
        except ValueError:
            ok = False
        (right if ok else wrong).append(name)
    unlabeled = sorted(p.name for p in folder.iterdir()
                       if p.suffix.lower() in IMAGE_TYPES and p.name not in labels)
    return {"total": len(labels), "unlabeled": unlabeled, "right": right, "asked_or_missing": asked, "wrong": wrong}


if __name__ == "__main__":
    r = score(sys.argv[1])
    if not r["total"]:
        raise SystemExit("labels.csv has no photos listed")
    print(f"read right: {len(r['right'])} of {r['total']}; could not read: {len(r['asked_or_missing'])}; "
          f"WRONG: {len(r['wrong'])}")
    for name in r["unlabeled"]:
        print(f"  not scored (no label): {name}")
    for kind in ("asked_or_missing", "wrong"):
        for name in r[kind]:
            print(f"  miss ({kind}): {name}")
