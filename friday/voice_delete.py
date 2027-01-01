"""Delete by voice: read back what will go, delete only after a spoken yes, into the chat panel's trash.

Two calls, so nothing goes on the first one. The server cannot hear him: Claude passes his words to confirm(),
and only a plain yes, said at least a moment after the read-back was prepared, deletes anything.
"""
import re
import time

from . import chat, events, labels, store

WAIT_SECONDS = 3      # a read-back can't be heard and answered faster than this
EXPIRE_SECONDS = 120  # an old "delete?" must not be answered by a later, unrelated yes
YES = re.compile(r"(?:(?:yes|yeah|yep|yup|confirm(?:ed)?|do it|go ahead|delete (?:it|that|them)|remove (?:it|that|them))"
                 r"(?: (?:please|friday))* ?)+")
KINDS = {"reading": "Readings", "calculation": "Calculations", "part": "Parts", "note": "Notes"}


def said_yes(words):
    clean = " ".join(re.sub(r"[^a-z ]", " ", str(words).lower()).split())
    return bool(YES.fullmatch(clean))


def _board(value):
    return re.sub(r"^board\s*", "", " ".join(str(value or "").split()), flags=re.I).lower()


def _newest(base, sheet, candidates):
    """The most recently logged of these IDs, by when it was first written (a restore doesn't make it new)."""
    order = []
    for op in events.lines(base / "journal.jsonl"):
        if op.get("sheet") == sheet and op.get("type") in ("add", "batch"):
            order += [row["ID"] for row in op.get("rows") or [op.get("row") or {}] if row.get("ID") not in order]
    return max(candidates, key=lambda i: order.index(i) if i in order else -1)


class VoiceDelete:
    def __init__(self, bench, clock=time.monotonic, turn=""):
        self.bench = bench
        self.clock = clock
        self.turn = turn  # laptop mode: one message of his. A delete can't be asked and confirmed inside it.

    # Kept in the bench's state file: laptop mode starts a new tool server for every message.
    @property
    def waiting(self):
        """[action id, when it was prepared, the turn], or None."""
        return self.bench._state().get("delete_waiting")

    @waiting.setter
    def waiting(self, value):
        self.bench._save_state(delete_waiting=value)

    @property
    def last_change(self):
        return self.bench._state().get("delete_done")

    @last_change.setter
    def last_change(self, value):
        self.bench._save_state(delete_done=value)

    def drop(self):
        """Something else is now waiting for a yes, so the delete no longer is."""
        if self.waiting:
            try:
                chat.cancel(self.bench.root, self.waiting[0])
            except ValueError:
                pass  # he already used the button in the chat panel
            self.waiting = None

    def propose(self, ids: list[str] | None = None, last: str = "", board: str = "", project: str = "",
                whole_project: bool = False):
        """Step 1 of any delete or remove he asks for. Nothing is deleted by this call.

        ids: entry IDs he named (V3, I3, R3, V_out, CALC1, P2, N1). last: "reading", "calculation", "part" or "note" for
        "delete the last ...". board: only if he named one. project: the project he named, else the open one.
        whole_project=true only for "delete project X". Read `say` to him, then call confirm_delete with his reply.
        """
        self.drop()
        # A yes from here on answers the delete, so nothing waiting to be logged may take it.
        self.bench._save_state(staged={}, batch=None)
        root = self.bench.root
        name = project or self.bench.project.name
        if whole_project:
            if not project:
                return {"say": "Which project do you want deleted?"}
            action = chat.propose_project(root, name)
            holds = ", ".join(action["details"])
            return self._ask(action, f"That's the whole project {action['project']}: {holds}.")
        try:
            base = chat.existing_project(root, name)
        except ValueError:
            if project:
                raise
            return {"say": f"There's nothing logged in {name} yet, so there's no reading or entry to delete."}
        rows = chat._rows_by_id(store.Project(root, base.name))
        ids = [labels.canonical(i, rows) for i in ids or []]
        where = _board(board)
        if last:
            sheet = KINDS.get(str(last).strip().lower().rstrip("s"))
            if not sheet:
                raise ValueError("I can delete the last reading, calculation, part or note")
            found = [i for i, (s, row) in rows.items()
                     if s == sheet and (not where or _board(row.get("Board")) == where)]
            if not found:
                return {"say": f"There's no {str(last).rstrip('s')} to delete, so nothing changed."}
            # Labels aren't numbered in logging order, so go by the journal.
            ids = [_newest(base, sheet, found)]
        if not ids:
            return {"say": "Which one do you want removed? Give me the ID, like V3."}
        for item_id in ids:
            # "R3" can also be a resistor on the parts list, so ask rather than pick the reading.
            twins = [i for i, (s, row) in rows.items() if s == "Parts" and i != item_id and not last
                     and re.search(rf"\b{re.escape(item_id)}\b", str(row.get("Part")), re.I)
                     and (not where or _board(row.get("Board")) == where)]
            here = item_id in rows and (not where or _board(rows[item_id][1].get("Board")) == where)
            if here and twins:
                return {"say": f"Do you mean entry {item_id}, or the part {item_id} on the parts list, "
                               f"which is entry {twins[0]}?"}
            if not here and twins:
                return self.propose(ids=twins, board=board, project=base.name)
            if item_id not in rows:
                return {"say": f"I don't have a logged entry {item_id} in {base.name}, so nothing changed."}
            row = rows[item_id][1]
            if where and _board(row.get("Board")) != where:
                return {"say": f"{item_id} is on board {row.get('Board')}, not board {where}, "
                               "so I haven't touched it."}
        action = chat.propose_remove(root, base.name, ids)
        spoken = []
        for item_id in ids:
            sheet, row = rows[item_id]
            kind = sheet[:-1].lower()
            spoken.append(f"{kind} {item_id}, {events._describe(sheet, row).replace(' · ', ', ')}, "
                          f"on board {row.get('Board') or 'none'}")
        heads = " ".join(d for d in action["details"] if d.startswith("Heads up"))
        heads = f" {heads.rstrip('.')};" if heads else ""
        return self._ask(action, f"I'll remove {'; '.join(spoken)} from {base.name}.{heads}")

    def _ask(self, action, readback):
        self.waiting = [action["id"], self.clock(), self.turn]
        return {"say": f"{readback} Say yes to delete it.", "waiting_for_yes": True, "holds": action["details"]}

    def confirm(self, his_words: str):
        """Step 2: pass exactly what he said after the read-back. Only a plain yes deletes."""
        if not self.waiting:
            return {"say": "I'm not holding a delete, so nothing changed. Tell me what to remove."}
        action_id, asked, turn = self.waiting
        age = self.clock() - asked
        if (self.turn and turn == self.turn) or 0 <= age < WAIT_SECONDS:
            return {"say": "Nothing is deleted yet. Read it back to him and wait for his answer.", "error": True}
        if not 0 <= age <= EXPIRE_SECONDS or not said_yes(his_words):
            self.drop()
            return {"say": "Okay, I didn't delete anything. Ask again if you still want it gone."}
        if self.bench._staged() or self.bench._batch():  # a reading was read out since: which "yes" is this?
            self.drop()
            return {"say": "A reading is waiting too, so I didn't delete anything. Ask me to delete it again."}
        self.waiting = None
        root = self.bench.root
        action = next((a for a in chat.pending(root) if a["id"] == action_id), None)
        if not action:
            return {"say": "That delete was already handled on the dashboard, so I did nothing."}
        out = chat.confirm(root, action_id)
        self.last_change = out["change"]
        if action["kind"] == "project" and action["project"] == self.bench.project.name:
            self.bench.project = store.Project(root, "bench")  # or the next write would bring it back
        return {"say": "Done, it's in the trash. Say restore it if you want it back.", "detail": out["text"]}

    def restore(self):
        """Bring back what the last voice delete moved to the trash. Use after a delete, not `undo`."""
        if not self.last_change:
            return {"say": "I haven't deleted anything by voice this session; the dashboard feed has Undo."}
        text = chat.undo_change(self.bench.root, self.last_change)
        self.last_change = None
        return {"say": "Okay, it's back.", "detail": text}
