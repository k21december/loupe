"""Talk to Friday on the laptop, with the glasses (or any headset) as mic and speaker. No phone app.

  python -m friday.talk                 press Enter to start talking, Enter again to send
  python -m friday.talk --tap           also use the headset's play/pause tap (needs pynput; may not arrive)
  python -m friday.talk --mic Ray-Ban   pick the microphone by part of its name

Speech is turned into text on this Mac (faster-whisper). The answer comes from the same Claude Code brain as
the dashboard chat, and macOS `say` speaks it. Needs: pip install faster-whisper sounddevice numpy
"""
import argparse
import os
import queue
import subprocess
import threading
from pathlib import Path

from .bench import Bench
from .chat import Chat

RATE = 16000


def answer(chat, text, project):
    """One turn. Returns what to say aloud."""
    warning, reply, confirm = "", "", False
    for event in chat.send(text, project):
        kind = event.get("type")
        if kind == "hazard":
            warning = event["text"] + " "
        elif kind == "delta":
            reply += event.get("text", "")
        elif kind == "done":
            reply = event.get("text") or reply
        elif kind == "pending":
            confirm = True
        elif kind == "error":
            return warning + str(event.get("text", "Something went wrong."))
    # A delete is read back and needs a spoken yes (voice_delete.py); a Confirm button only shows in typed mode.
    return warning + reply.strip() + (" Press Confirm in the dashboard to do that." if confirm else "")


def current_project(root):
    """The project that's open, if it exists yet."""
    project = Bench(root).project
    return project.name if (project.dir / "journal.jsonl").exists() else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tap", action="store_true")
    parser.add_argument("--mic")
    parser.add_argument("--model", default="base.en")
    args = parser.parse_args()
    try:
        import numpy
        import sounddevice
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise SystemExit(f"Missing {e.name}: .venv/bin/python -m pip install faster-whisper sounddevice numpy")
    root = Path(os.environ.get("FRIDAY_HOME", "~/Friday")).expanduser()
    chat = Chat(root, voice=True)
    print("Loading the speech model (downloaded once)...")
    model = WhisperModel(args.model, compute_type="int8")
    presses = queue.Queue()

    def keyboard():
        while True:
            try:
                input()
            except EOFError:
                presses.put(None)
                return
            presses.put(True)

    threading.Thread(target=keyboard, daemon=True).start()
    if args.tap:
        try:
            from pynput import keyboard as keys
        except ImportError:
            raise SystemExit("--tap needs pynput: .venv/bin/python -m pip install pynput")
        keys.Listener(on_press=lambda k: k == keys.Key.media_play_pause and presses.put(True)).start()

    while True:
        print("Press Enter to talk.")
        if presses.get() is None:
            return
        chunks = []
        with sounddevice.InputStream(samplerate=RATE, channels=1, dtype="float32", device=args.mic,
                                     callback=lambda data, *_: chunks.append(data.copy())):
            print("Listening. Press Enter to send.")
            if presses.get() is None:
                return
        if not chunks:
            continue
        segments, _ = model.transcribe(numpy.concatenate(chunks)[:, 0], language="en")
        text = " ".join(s.text.strip() for s in segments).strip()
        if not text:
            print("I didn't catch that.")
            continue
        print("You:", text)
        try:
            said = answer(chat, text, current_project(root))
        except (ValueError, KeyError, OSError) as e:
            said = f"That didn't work: {e}"
        print("Friday:", said)
        subprocess.run(["say", "--", said], check=False)


if __name__ == "__main__":
    main()
