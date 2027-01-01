"""Rename one logged reading ("call R5 I1"), by voice or chat.

The ID moves everywhere it is used (formulas, calculation inputs, sorted sheets, the journal), the same way
the relabel migration does it. The workbook and journal are copied to backups/ first.
"""
import re

import openpyxl

from . import chat, labels, relabel, store


def _find(rows, text):
    """The reading ID he means. 'last' is the most recently logged one."""
    if str(text).strip().lower() in ("last", "the last one", "last reading"):
        if not rows:
            raise ValueError("there are no readings to rename")
        return max(enumerate(rows), key=lambda r: (str(rows[r[1]].get("Time")), r[0]))[1]
    found = labels.canonical(text, rows)
    if found not in rows:
        raise ValueError(f"I don't have a logged reading {str(text).strip()}")
    return found


def _new_fields(to, unit):
    """(label, component) for the new name, refusing a letter that contradicts the unit."""
    to = " ".join(str(to or "").split())
    if not to:
        raise ValueError("what should I call it?")
    typed = re.sub(r"\.\d+$", "", to)
    label, component = labels.label_for(typed, unit)
    if labels.LABEL_SHAPE.fullmatch(typed) and label.casefold() != typed.casefold():
        raise ValueError(f"{typed} doesn't fit a reading in {unit or 'no unit'}; that would be {label}")
    return label, component


def rename(project, item_id, to):
    """Returns (old ID, new ID). The new ID gets .2, .3 ... if another reading already has that label."""
    if project.flush() or project.open_elsewhere():
        raise ValueError(f"close the workbook first: {project.last_problem or 'it is open'}")
    with project.guard():
        bad = store.lossy_content(project.path) if project.path.exists() else []
        if bad:
            raise ValueError(f"the workbook has {', '.join(bad)} that saving would destroy")
        if not project.path.exists():
            raise ValueError("there are no readings to rename")
        wb = openpyxl.load_workbook(project.path)
        rows = {str(row["ID"]): row for _, row in store.rows(wb["Readings"])}
        old = _find(rows, item_id)
        label, component = _new_fields(to, rows[old].get("Unit"))
        others = [i for i in project.used_ids("Readings") if i != old]
        # Already filed under this label ("V3.2" renamed to V3): keep the ID rather than count up.
        keep = re.sub(r"\.\d+$", "", old).casefold() == label.casefold()
        new = old if keep else labels.unique(label, others)
        fields = {"ID": new, "Name": " ".join(str(to).split()), "Label": label, "Component": component}
        relabel.save(project, wb, project.ops(), {old: fields}, {}, tag="rename", renaming=True)
    # A Confirm button made before the rename names the old ID, which a later reading could get.
    for action in chat.pending(project.dir.parent):
        if action.get("project") == project.name and action.get("kind") != "project":
            chat.cancel(project.dir.parent, action["id"])
    return old, new
