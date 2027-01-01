"""The glasses session's extra tools: delete by voice, guided wiring, a schematic from a description.

They are served by friday-hw (friday.hw.tools), its own process beside Friday's server, so they read which
project is open from state.json on every call.
"""
import contextlib
import functools

from . import events, store, wiring
from .bench import HAZARD
from .hw import draw
from .voice_delete import VoiceDelete

INSTRUCTIONS = """
Deleting by voice: when he says delete or remove, call propose_delete ("delete the last reading": last="reading";
"remove R3 from Board 8": ids=["R3"], board="8"; "delete project xyz": project="xyz", whole_project=true). Read its
`say` to him word for word on what will go, then stop. Only after he answers, call confirm_delete with exactly his
words. Never answer for him. Use restore_deleted to bring it back, not undo.
Renaming: you can rename entries. When he wants one renamed or relabeled ("call R5 I1", "that last one is V_A"),
call rename_entry; never say entry numbers can't be changed.
Wiring help: when he wants to wire a schematic on a breadboard, call wiring_start and give him one step at a time.
When he says it's done or sends a photo, call wiring_step_done. With a photo, look at it first and set matches
honestly: null if you can't see the holes or row numbers. Never make up wiring steps yourself.
Drawing: "design a circuit with ..." is draw_schematic. Use only the parts and connections he gave; ask about any
you're missing. design_pcb is only for when he asks for a board layout.
Camera: small markings, and photos of screens, are often unreadable over the glasses' Bluetooth video. When you can't
read something, say so plainly and ask him to get closer or tell you the value. Never guess it.
"""


def draw_tool(bench):
    def draw_schematic(name: str, parts: list[dict], description: str = "") -> dict:
        """Draw a schematic from his description and show it on the dashboard Map. No board layout.

        parts: [{"ref": "BT1", "type": "battery", "value": "9V", "a": "VCC", "b": "GND"}, {"ref": "R1",
        "type": "resistor", "value": "10k", "a": "VCC", "b": "OUT"}, ...]. a and b are net names; a is + for
        battery and polarized_capacitor, the anode for led and diode. Ground is "GND". Every net needs two ends.
        types: resistor, capacitor, polarized_capacitor, led, diode, battery, switch. Anything else: give
        "symbol", "footprint" and "pins" {number: net}, looked up with find_part and part_pins.
        """
        spec = draw.to_spec(name, parts, description)
        report = draw.draw(spec, bench.project.dir)
        head = f"{report['hazard']} " if report["hazard"] else ""
        if not report["passed"]:
            say = f"{head}I couldn't get a clean schematic for {report['name']}, so it's not on the Map."
        else:
            offer = "Want me to walk you through wiring it?"
            try:
                wiring.check_low_voltage(wiring.from_spec(spec), f"{spec['name']} {spec['description']}")
            except wiring.Unsafe as e:
                head, offer = wiring.NO_STEPS.format(why=e) + " ", "It's a drawing only."
            except ValueError:
                pass  # an unknown value: wiring_start will ask for it
            say = (f"{head}The {report['name']} schematic is on the Map and passes KiCad's electrical check, "
                   f"which doesn't prove it works. {offer}")
        return {"say": say, **{k: report[k] for k in ("passed", "status", "checks", "folder")}}

    return draw_schematic


def register(mcp, bench, turn=""):
    """Add the tools to an MCP server. Returns them by name."""
    delete, guide = VoiceDelete(bench, turn=turn), wiring.Guide(bench)

    def add(name, fn):
        @functools.wraps(fn)
        def run(*args, **kwargs):
            bench.project = store.Project(bench.root, bench._state().get("project") or "bench")
            try:
                out = fn(*args, **kwargs)
            except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
                out = {"say": f"Sorry, that didn't work: {e}", "error": True}
            with contextlib.suppress(OSError, ValueError):  # the dashboard feed must never break a tool call
                if HAZARD in str(out.get("say", "")):
                    events.log(bench.project.dir, "flagged", out["say"])
            return out

        run.__name__ = name
        mcp.tool()(run)
        return run

    return {name: add(name, fn) for name, fn in (
        ("propose_delete", delete.propose), ("confirm_delete", delete.confirm), ("restore_deleted", delete.restore),
        ("rename_entry", bench.rename_entry),
        ("wiring_start", guide.start), ("wiring_step_done", guide.step_done), ("wiring_status", guide.status),
        ("wiring_back", guide.back), ("wiring_stop", guide.stop), ("draw_schematic", draw_tool(bench)))}
