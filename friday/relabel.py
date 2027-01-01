"""Relabel a project logged with the old IDs (readings R1, R2, ... and calculations C1, C2, ...).

    python3 -m friday.relabel "Board 8"             # show what would change
    python3 -m friday.relabel "Board 8" --write     # do it
    python3 -m friday.relabel                       # every project (Friday also does this when she starts)

Close the workbook first. The workbook and journal are copied to backups/ before anything changes.
Every place that points at an old ID (formulas, calculation inputs, sorted sheets, the journal) moves with
it. Running it twice changes nothing.
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
from pathlib import Path

import openpyxl

from . import labels, store

LEGACY = {"Readings": r"R\d+", "Calculations": r"C\d+"}


def _journal_rows(ops, sheet):
    for op in ops:
        if op.get("sheet") == sheet and op.get("type") in ("add", "batch"):
            yield from op["rows"] if op["type"] == "batch" else [op["row"]]


def plan(wb, ops):
    """(old reading ID -> new row fields, old calculation ID -> new ID) for everything still on old IDs."""
    found = {}
    for sheet in LEGACY:
        rows = list(_journal_rows(ops, sheet))
        if sheet in wb.sheetnames:
            rows += [row for _, row in store.rows(wb[sheet])]
        for row in rows:  # the workbook comes last, so his edits to a name or unit win
            old = str(row.get("ID"))
            if re.fullmatch(LEGACY[sheet], old) and not (sheet == "Readings" and row.get("Label")):
                found.setdefault(sheet, {})[old] = row
    old_readings = found.get("Readings", {})
    taken = []
    if "Readings" in wb.sheetnames:
        taken = [str(r["ID"]) for _, r in store.rows(wb["Readings"]) if str(r["ID"]) not in old_readings]
    taken += [str(r["ID"]) for r in _journal_rows(ops, "Readings") if str(r["ID"]) not in old_readings]
    readings = {}
    for old in sorted(old_readings, key=lambda i: int(i[1:])):
        new = labels.assign({"Name": old_readings[old].get("Name"), "Unit": old_readings[old].get("Unit")}, taken)
        taken.append(new["ID"])
        readings[old] = {k: new[k] for k in ("ID", "Label", "Component")}
    calcs = {old: "CALC" + old[1:] for old in found.get("Calculations", {})}
    return readings, calcs


def _rewrite(wb, ops, readings, calcs, renaming=False):
    """renaming: he asked for it, so rows that already have a Label change too."""
    ids = {**{old: new["ID"] for old, new in readings.items()}, **calcs}

    def move(item_id):
        return ids.get(str(item_id), item_id)

    def move_inputs(text):
        try:
            inputs = json.loads(text)
            for item in inputs.values():
                if item.get("ref"):
                    item["ref"] = move(item["ref"])
        except (ValueError, TypeError, AttributeError):
            return text  # he edited the cell; leave it
        return json.dumps(inputs, ensure_ascii=False)

    # One pass over each formula: a new ID ("R2") can be the same text as a different old one.
    match = re.compile(r'MATCH\("([^"]+)"')
    for ws in wb.worksheets:
        for line in ws.iter_rows():
            for cell in line:
                if cell.data_type == "f" and isinstance(cell.value, str):
                    cell.value = match.sub(lambda m: f'MATCH("{move(m.group(1))}"', cell.value)
        if ws.title.startswith(("Sort", "Chart")):
            for r in range(2, ws.max_row + 1):
                if ws.cell(r, 1).value in ids:
                    ws.cell(r, 1).value = move(ws.cell(r, 1).value)
    for sheet, table in (("Readings", readings), ("Calculations", calcs)):
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        cols = store.header(ws)
        for r, row in list(store.rows(ws)):
            old = str(row["ID"])
            if old in table and (renaming or not (sheet == "Readings" and row.get("Label"))):
                for name, value in (table[old] if sheet == "Readings" else {"ID": table[old]}).items():
                    store.put(ws.cell(r, cols[name]), value)
            if sheet == "Calculations" and row.get("Inputs"):
                store.put(ws.cell(r, cols["Inputs"]), move_inputs(row["Inputs"]))

    out = []
    for op in ops:
        op = json.loads(json.dumps(op))
        sheet = op.get("sheet")
        rows = op.get("rows") if op.get("type") == "batch" else [op["row"]] if op.get("type") == "add" else []
        for row in rows:
            if sheet == "Readings" and str(row.get("ID")) in readings and (renaming or not row.get("Label")):
                row.update(readings[str(row["ID"])])
            elif sheet == "Calculations":
                row["ID"] = calcs.get(str(row.get("ID")), row.get("ID"))
                row["Inputs"] = move_inputs(row.get("Inputs"))
        if op.get("type") == "undo" and sheet in LEGACY:
            table = {k: v["ID"] for k, v in readings.items()} if sheet == "Readings" else calcs
            if "id" in op:
                op["id"] = table.get(op["id"], op["id"])
            if "ids" in op:
                op["ids"] = [table.get(i, i) for i in op["ids"]]
        if op.get("type") == "view":
            op["ids"] = [move(i) for i in op["ids"]]
        out.append(op)
    return out


def relabel(root, name, write=False):
    """Returns {old ID: new ID}. Changes nothing unless `write`."""
    base = Path(root).expanduser() / name
    if not (base / f"{base.name}.xlsx").is_file():
        raise ValueError(f"there is no project {name} in {root}")
    project = store.Project(base.parent, base.name)
    if project.flush() or project.open_elsewhere():
        raise ValueError(f"close the workbook first: {project.last_problem or 'it is open'}")
    with project.guard():
        bad = store.lossy_content(project.path)
        if bad:
            raise ValueError(f"the workbook has {', '.join(bad)} that saving would destroy")
        wb = openpyxl.load_workbook(project.path)
        ops = project.ops()
        readings, calcs = plan(wb, ops)
        changes = {**{old: new["ID"] for old, new in readings.items()}, **calcs}
        if not write or not changes:
            return changes
        save(project, wb, ops, readings, calcs)
        return changes


def save(project, wb, ops, readings, calcs, tag="relabel", renaming=False):
    """Move the IDs and write the workbook and journal, copying both to backups/ first. Hold project.guard()."""
    ops = _rewrite(wb, ops, readings, calcs, renaming)
    store.refresh_si(wb)
    project.backups.mkdir(exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    shutil.copy2(project.path, project.backups / f"{project.name}-before-{tag}-{stamp}.xlsx")
    tmp = project.dir / f".{project.name}.tmp.xlsx"
    wb.save(tmp)
    if project.journal.exists():
        shutil.copy2(project.journal, project.backups / f"journal-before-{tag}-{stamp}.jsonl")
        new_journal = project.dir / ".journal.tmp"
        new_journal.write_text("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in ops), encoding="utf-8")
        os.replace(new_journal, project.journal)
    os.replace(tmp, project.path)


def relabel_all(root):
    """Migrate every project in the Friday folder. Returns ({project: changes}, {project: why it was left alone}).

    Friday runs this when she starts. A project that is open or unreadable is left for the next start.
    """
    done, skipped = {}, {}
    root = Path(root).expanduser()
    for base in sorted(root.iterdir()) if root.is_dir() else []:
        if base.name.startswith(".") or not (base / f"{base.name}.xlsx").is_file():
            continue
        try:
            changes = relabel(root, base.name, write=True)
        except Exception as e:  # one bad workbook must not stop Friday from starting
            skipped[base.name] = f"{type(e).__name__}: {e}"
            continue
        if changes:
            done[base.name] = changes
    return done, skipped


def main():
    ap = argparse.ArgumentParser(description="Relabel old R<n> readings to EE notation.")
    ap.add_argument("project", nargs="?", help="leave out to migrate every project (always writes)")
    ap.add_argument("--root", default=os.environ.get("FRIDAY_HOME", "~/Friday"))
    ap.add_argument("--write", action="store_true", help="make the changes (default: only show them)")
    args = ap.parse_args()
    if not args.project:
        done, skipped = relabel_all(args.root)
        for name, changes in done.items():
            print(f"{name}: " + ", ".join(f"{old} -> {new}" for old, new in changes.items()))
        for name, why in skipped.items():
            print(f"{name}: left alone ({why})")
        if not done and not skipped:
            print("Nothing to relabel.")
        return
    changes = relabel(args.root, args.project, args.write)
    for old, new in changes.items():
        print(f"{old} -> {new}")
    if not changes:
        print("Nothing to relabel.")
    elif not args.write:
        print("Nothing changed yet. Run again with --write.")


if __name__ == "__main__":
    main()
