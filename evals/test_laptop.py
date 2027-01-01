from friday import events, inbox, talk


class FakeChat:
    def __init__(self, *events_):
        self.events = events_

    def send(self, text, project):
        return iter(self.events)


def test_hazard_is_said_first_and_removal_needs_the_button():
    said = talk.answer(FakeChat({"type": "hazard", "text": "Mains can kill."}, {"type": "delta", "text": "Okay."},
                                {"type": "pending", "action": {}}), "delete it", None)
    assert said.startswith("Mains can kill. Okay.") and "Confirm" in said


def test_inbox_takes_only_new_settled_images(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "old.jpg").write_bytes(b"old")
    done = inbox.images(folder)
    last = dict(done)
    (folder / "new.png").write_bytes(b"new")
    (folder / "notes.txt").write_text("no")
    home = tmp_path / "home"
    last = inbox.step(home, folder, done, last)  # first sight: may still be copying
    assert not list(home.rglob("*.png"))
    for _ in range(2):
        last = inbox.step(home, folder, done, last)
    added = [p.name for p in home.rglob("photos/*")]
    assert len(added) == 1 and added[0].startswith("new-")
    assert (folder / "new.png").exists()
    assert events.lines(next(home.rglob("feed.jsonl")))[0]["kind"] == "note"
