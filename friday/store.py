"""One .xlsx per project. Every change is journaled to disk first, then applied to the workbook.

If the workbook is open or locked, the change stays in the journal and is applied later, so a
confirmed reading cannot be lost. The workbook is reloaded before every write, so his edits stay.
"""
import contextlib
import datetime as dt
import fcntl
import json
import os
import re
import shutil
import uuid
import zipfile
from pathlib import Path

import openpyxl
from openpyxl.chart import LineChart, Reference
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from . import calc, labels

SHEETS = {
    "Boards": ["Board", "Description", "Left off", "Netlist", "Updated"],
    "Readings": ["ID", "Board", "Name", "Value", "Unit", "SI value", "SI unit", "Time", "Photo",
                 "Source", "Confidence", "Label", "Component"],
    "Calculations": ["ID", "Board", "Label", "Expression", "Inputs", "Result", "Unit", "Time"],
    "Parts": ["ID", "Board", "Part", "Value", "Qty", "Notes", "Time"],
    "Notes": ["ID", "Board", "Note", "Time"],
}
PREFIX = {"Readings": "R", "Calculations": "CALC", "Parts": "P", "Notes": "N"}


def sheet_of(item_id):
    """Which sheet an entry ID lives on. Everything that isn't a calculation, part or note is a reading."""
    text = str(item_id)
    for sheet in ("Calculations", "Parts", "Notes"):
        if re.fullmatch(PREFIX[sheet] + r"\d+", text):
            return sheet
    return "Readings"


def now():
    return dt.datetime.now().isoformat(sep=" ", timespec="seconds")


class Formula(str):
    """A formula Friday wrote. Any other text starting with '=' is stored as plain text."""


def put(cell, value):
    if isinstance(value, str) and not isinstance(value, Formula):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)[:32000]
        cell.value = value
        if value.startswith("="):
            cell.data_type = "s"
    else:
        cell.value = str(value) if isinstance(value, Formula) else value


def header(ws, create=True):
    cols = {c.value: c.column for c in ws[1] if c.value is not None}
    for name in SHEETS.get(ws.title, []):
        if name not in cols and create:
            col = max(cols.values(), default=0) + 1
            ws.cell(1, col, name)
            cols[name] = col
    return cols


def rows(ws):
    """Yield (row number, {header: value}) for rows that have an ID or board in them."""
    cols = header(ws, create=False)
    key = SHEETS[ws.title][0]
    if key not in cols:
        return
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, cols[key]).value not in (None, ""):
            yield r, {name: ws.cell(r, c).value for name, c in cols.items()}


def find_row(ws, key_value):
    for r, row in rows(ws):
        if str(row[SHEETS[ws.title][0]]) == str(key_value):
            return r
    return None


def next_free_row(ws):
    for r in range(ws.max_row, 1, -1):
        if any(c.value not in (None, "") for c in ws[r]):
            return r + 1
    return 2


def new_workbook():
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, cols in SHEETS.items():
        ws = wb.create_sheet(name)
        ws.append(cols)
        ws.freeze_panes = "A2"
        for i, col in enumerate(cols):
            letter = openpyxl.utils.get_column_letter(i + 1)
            ws.column_dimensions[letter].width = 40 if col in ("Description", "Note", "Inputs") else 16
    return wb


def lookup(sheet, ws, column, item_id):
    """Formula body that finds a row by ID, so sorting or inserting rows never breaks a result."""
    cols = header(ws)
    value = openpyxl.utils.get_column_letter(cols[column])
    key = openpyxl.utils.get_column_letter(cols["ID"])
    return f'INDEX({sheet}!${value}:${value},MATCH("{item_id}",{sheet}!${key}:${key},0))'


def apply(wb, op):
    kind = op["type"]
    if kind == "batch":
        for row in op["rows"]:
            apply(wb, {"type": "add", "sheet": op["sheet"], "row": row})
        return
    if kind == "add":
        sheet, data = op["sheet"], dict(op["row"])
        ws = wb[sheet] if sheet in wb.sheetnames else wb.create_sheet(sheet)
        cols = header(ws)
        if find_row(ws, data["ID"]):
            return  # already written, e.g. a crash between saving and marking it applied
        r = next_free_row(ws)
        if sheet == "Calculations":
            data["Result"] = Formula(build_formula(wb, data["Expression"], json.loads(data["Inputs"])))
        for name, value in data.items():
            put(ws.cell(r, cols[name]), value)
    elif kind == "undo":
        ws = wb[op["sheet"]]
        for item_id in op.get("ids", [op.get("id")]):  # "id": journals written before batches
            r = find_row(ws, item_id)
            if r:
                for name, c in header(ws).items():
                    if name in SHEETS[op["sheet"]]:
                        ws.cell(r, c).value = None
    elif kind == "board":
        ws = wb["Boards"] if "Boards" in wb.sheetnames else wb.create_sheet("Boards")
        cols = header(ws)
        r = find_row(ws, op["row"]["Board"]) or next_free_row(ws)
        for name, value in op["row"].items():
            if value is not None:
                put(ws.cell(r, cols[name]), value)
    elif kind == "view":
        apply_view(wb, op)
    refresh_si(wb)


def refresh_si(wb):
    """SI value = Value * unit multiplier, as a live formula that shows #N/A rather than a wrong number.

    A blank Value would otherwise count as 0, and AVERAGE/MAX skip text, so the flag has to be an error.
    A unit he changes also shows #N/A until the next write rebuilds the multiplier.
    """
    if "Readings" not in wb.sheetnames:
        return
    ws = wb["Readings"]
    cols = header(ws)
    value_col = openpyxl.utils.get_column_letter(cols["Value"])
    unit_col = openpyxl.utils.get_column_letter(cols["Unit"])
    for r, row in rows(ws):
        text = str(row.get("Unit") or "")
        try:
            mult, unit = calc.parse_unit(text)
        except ValueError:
            mult, unit = None, ""
        value = row.get("Value")
        if mult is None or isinstance(value, (dt.date, dt.time)):  # Excel counts a date as a number
            formula = "=NA()"
        else:
            quoted = text.replace('"', '""')
            formula = (f'=IF(AND(ISNUMBER({value_col}{r}),NOT(ISLOGICAL({value_col}{r})),EXACT({unit_col}{r},"{quoted}")),'
                       f'{value_col}{r}*{mult!r},NA())')
        put(ws.cell(r, cols["SI value"]), Formula(formula))
        put(ws.cell(r, cols["SI unit"]), unit)


def build_formula(wb, expression, inputs):
    """inputs: name -> {'ref': 'R1'} or {'si': 4700.0, 'unit': 'Ω'}."""
    variables = {}
    for name, item in inputs.items():
        ref = item.get("ref")
        if not ref:
            x = repr(float(item["si"]))
        elif "Calculations" not in wb.sheetnames or not find_row(wb["Calculations"], ref):
            x = lookup("Readings", wb["Readings"], "SI value", ref)
        else:
            x = lookup("Calculations", wb["Calculations"], "Result", ref)
            if item.get("percent"):
                x = f"({x}*0.01)"
        variables[name] = (item["si"], item["unit"], x)
    return "=" + calc.evaluate(expression, variables)[2]


def apply_view(wb, op):
    """A sorted table or chart on a new sheet that points back at Readings. His data never moves."""
    base = "Chart" if op["chart"] else "Sort"
    title = op["title"]
    if title in wb.sheetnames:
        if wb[title]["Z1"].value == op["op_id"]:
            return
        n = 1
        while f"{base} {n}" in wb.sheetnames:
            n += 1
        title = f"{base} {n}"
    ws = wb.create_sheet(title)
    ws.append(["ID", "Board", "Name", f"Value ({op['unit'] or 'SI'})"])
    put(ws["Z1"], op["op_id"])  # lets a retry recognise this sheet
    ws.column_dimensions["Z"].hidden = True
    src = wb["Readings"]
    for i, item_id in enumerate(op["ids"], start=2):
        ws.cell(i, 1, item_id)
        for col, name in ((2, "Board"), (3, "Name"), (4, "SI value")):
            put(ws.cell(i, col), Formula("=" + lookup("Readings", src, name, item_id)))
    ws.column_dimensions["C"].width = 24
    if op["chart"]:
        chart = LineChart()
        chart.title = op["label"]
        chart.y_axis.title = op["unit"]
        chart.x_axis.delete = False
        chart.y_axis.delete = False
        end = len(op["ids"]) + 1
        chart.add_data(Reference(ws, min_col=4, min_row=1, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=end))
        for series in chart.series:  # straight lines and dots: never draw values nobody measured
            series.smooth = False
            series.marker.symbol = "circle"
        ws.add_chart(chart, "F3")


def lossy_content(path):
    """Things openpyxl would silently drop on save. If any exist, we don't write."""
    found = set()
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.startswith(("xl/slicers/", "xl/threadedComments/", "xl/timelines/")):
                found.add(n.split("/")[1])
            elif n.startswith("xl/drawings/drawing") and n.endswith(".xml"):
                if re.search(rb"<(xdr:)?(sp|cxnSp|grpSp)[ >]", z.read(n)):
                    found.add("shapes or text boxes")
            elif n.startswith("xl/worksheets/sheet"):
                if re.search(rb"<x14:(sparklineGroups|dataValidations|conditionalFormattings)", z.read(n)):
                    found.add("sparklines or extended formatting")
            elif n.startswith("xl/media/"):
                try:
                    import PIL  # noqa: F401
                except ImportError:
                    found.add("pictures")
    return sorted(found)


class Project:
    def __init__(self, root, name):
        safe = re.sub(r"[^A-Za-z0-9 _-]", "", name).strip() or "bench"
        self.name = safe
        self.dir = Path(root) / safe
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / f"{safe}.xlsx"
        self.journal = self.dir / "journal.jsonl"
        self.applied = self.dir / "applied.jsonl"
        self.backups = self.dir / "backups"
        self.last_problem = ""

    @contextlib.contextmanager
    def guard(self):
        with open(self.dir / ".friday.lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield

    def _lines(self, path):
        if not path.exists():
            return []
        out = []
        for line in path.read_text(encoding="utf-8").split("\n"):
            with contextlib.suppress(json.JSONDecodeError):  # a torn last line after a crash
                out.append(json.loads(line))
        return out

    def _append(self, path, record):
        text = json.dumps(record, ensure_ascii=False) + "\n"
        if path.exists() and path.stat().st_size and not path.read_bytes().endswith(b"\n"):
            text = "\n" + text
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())

    def ops(self):
        return self._lines(self.journal)

    def pending(self):
        done = {a["op_id"] for a in self._lines(self.applied)}
        return [o for o in self.ops() if o["op_id"] not in done]

    def open_elsewhere(self):
        """Excel and LibreOffice leave a lock file beside a workbook that is open."""
        return any((self.dir / n).exists() for n in
                   (f"~${self.path.name}", f"~${self.path.name[2:]}", f".~lock.{self.path.name}#"))

    def load(self, data_only=False):
        """The workbook as it will be once everything pending is saved."""
        wb = openpyxl.load_workbook(self.path, data_only=data_only) if self.path.exists() else new_workbook()
        if not data_only:
            for op in self.pending():
                with contextlib.suppress(Exception):
                    apply(wb, op)
        return wb

    def used_ids(self, sheet):
        """Every ID ever given out on a sheet, removed ones included, so none is reused."""
        seen = [row["ID"] for o in self.ops() if o["type"] in ("add", "batch") and o["sheet"] == sheet
                for row in (o["rows"] if o["type"] == "batch" else [o["row"]])]
        wb = self.load()
        if sheet in wb.sheetnames:
            seen += [row["ID"] for _, row in rows(wb[sheet])]
        return [str(i) for i in seen]

    def next_id(self, sheet):
        prefix, seen = PREFIX[sheet], self.used_ids(sheet)
        nums = [int(str(i)[len(prefix):]) for i in seen if re.fullmatch(prefix + r"\d+", str(i))]
        return f"{prefix}{max(nums, default=0) + 1}"

    def submit(self, op):
        """Journal first (that is the point where it can't be lost), then try to save."""
        with self.guard():
            op = {"op_id": uuid.uuid4().hex, **op}
            if op.get("sheet") == "Readings" and op["type"] in ("add", "batch"):
                taken = self.used_ids("Readings")
                named = []
                for row in op["rows"] if op["type"] == "batch" else [op["row"]]:
                    named.append(row if "ID" in row else labels.assign(row, taken))
                    taken.append(named[-1]["ID"])
                op = {**op, "rows": named} if op["type"] == "batch" else {**op, "row": named[0]}
            if op["type"] == "add" and "ID" not in op["row"]:
                op["row"] = {"ID": self.next_id(op["sheet"]), **op["row"]}
            if op["type"] == "batch" and op["sheet"] != "Readings":
                first = self.next_id(op["sheet"])
                prefix, n = first[0], int(first[1:])
                op["rows"] = [{"ID": f"{prefix}{n + i}", **row} for i, row in enumerate(op["rows"])]
            self._append(self.journal, op)
        self.flush()
        return op

    def flush(self):
        """Write pending changes. Returns how many are still waiting."""
        with self.guard():
            for _ in range(3):
                pending = self.pending()
                if not pending:
                    self.last_problem = ""
                    return 0
                if self.open_elsewhere():
                    self.last_problem = "the workbook is open"
                    break
                tmp = self.dir / f".{self.name}.tmp.xlsx"
                try:
                    before = None
                    if self.path.exists():
                        st = self.path.stat()
                        before = (st.st_mtime_ns, st.st_size)
                        bad = lossy_content(self.path)
                        if bad:
                            self.last_problem = f"the workbook has {', '.join(bad)} that saving would destroy"
                            break
                        wb = openpyxl.load_workbook(self.path)
                    else:
                        wb = new_workbook()
                    done, failed = [], []
                    for op in pending:
                        try:
                            apply(wb, op)
                            done.append(op)
                        except Exception as e:  # keep it queued; don't block the others
                            failed.append(f"{type(e).__name__}: {e}")
                    wb.save(tmp)
                    if before:
                        self.backups.mkdir(exist_ok=True)
                        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                        shutil.copy2(self.path, self.backups / f"{self.name}-{stamp}.xlsx")
                        st = self.path.stat()
                        if (st.st_mtime_ns, st.st_size) != before:
                            continue  # he saved while we were working: start over from his version
                    if self.open_elsewhere():
                        continue
                    os.replace(tmp, self.path)
                    for op in done:
                        self._append(self.applied, {"op_id": op["op_id"], "time": now()})
                    self.last_problem = "; ".join(failed)
                    break
                except Exception as e:  # locked, permission denied, or unreadable file
                    self.last_problem = f"{type(e).__name__}: {e}"
                    break
            return len(self.pending())
