"""The voice tools as the glasses session reaches them: over MCP from friday-hw, beside Friday's own server."""
import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from friday import chat, voice, voice_delete
from friday.bench import Bench
from friday.dashboard import data

NAMES = {"propose_delete", "confirm_delete", "restore_deleted", "wiring_start", "wiring_step_done",
         "wiring_status", "wiring_back", "wiring_stop", "draw_schematic"}
PARTS = [{"ref": "BT1", "type": "battery", "value": "9V", "a": "VCC", "b": "GND"},
         {"ref": "R1", "type": "resistor", "value": "10k", "a": "VCC", "b": "GND"}]


class FakeMCP:
    def tool(self):
        return lambda fn: fn


def test_friday_hw_serves_them(tmp_path):
    async def run():
        env = {**os.environ, "FRIDAY_HOME": str(tmp_path), "PYTHONPATH": str(Path(__file__).parents[1])}
        server = StdioServerParameters(command=sys.executable, args=["-m", "friday.hw.tools"], env=env)
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            out = await session.call_tool("propose_delete", {"last": "reading"})
            return {t.name for t in tools}, out.content[0].text

    names, out = asyncio.run(run())
    assert NAMES | {"design_pcb"} <= names
    assert "nothing logged" in json.loads(out)["say"]


def test_both_servers_stay_on_the_same_project(tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(voice_delete.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(voice.VoiceDelete.__init__, "__defaults__", (lambda: clock[0], ""))
    main, extra = Bench(tmp_path), Bench(tmp_path)  # Friday's server, then friday-hw
    tools = voice.register(FakeMCP(), extra)
    main.open_project("xyz")
    main.stage_reading("1", "v", 5, "V")
    main.confirm_reading()
    assert "whole project xyz" in tools["propose_delete"](project="xyz", whole_project=True)["say"]
    clock[0] += 5
    tools["confirm_delete"]("yes")
    main.add_note("", "after the delete")  # Friday's server still had xyz open
    assert main.project.name == "bench" and not (tmp_path / "xyz").exists()


def test_laptop_mode_needs_the_yes_in_a_later_message(tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(voice.VoiceDelete.__init__, "__defaults__", (lambda: clock[0], ""))
    bench = Bench(tmp_path)
    bench.open_project("Amp")
    bench.add_note("", "keep me")

    def message(turn):  # laptop mode starts a fresh tool server for each thing he says
        return voice.register(FakeMCP(), Bench(tmp_path), turn)

    one = message("t1")
    one["propose_delete"](last="note")
    clock[0] += 10
    assert one["confirm_delete"]("yes").get("error") and bench._rows("Notes")
    message("t2")["confirm_delete"]("yes")
    assert not bench._rows("Notes")
    assert "back" in message("t3")["restore_deleted"]()["say"] and bench._rows("Notes")


def test_only_laptop_mode_adds_them_to_the_chat_tools(tmp_path):
    def names(**kwargs):
        return {t.name for t in asyncio.run(chat.build(tmp_path, **kwargs).list_tools())}

    typed, spoken = names(), names(voice=True)
    assert "propose_remove" in typed and not NAMES & typed
    assert NAMES <= spoken and "propose_remove" not in spoken
    assert chat.Chat(tmp_path, voice=True).voice and not chat.Chat(tmp_path).voice


def test_wiring_hazard_is_flagged_in_the_feed(tmp_path):
    bench = Bench(tmp_path)
    tools = voice.register(FakeMCP(), bench)
    bench.save_board("9", netlist=[{"name": "V1", "type": "V", "a": "in", "b": "0", "value": 120},
                                   {"name": "R1", "type": "R", "a": "in", "b": "0", "value": 1000}])
    assert tools["wiring_start"]()["hazard"]
    assert any(e["kind"] == "flagged" for e in data.project(tmp_path, "bench")["feed"])


@pytest.mark.skipif(not (os.environ.get("LOUPE_KICAD_CLI") or shutil.which("kicad-cli")), reason="needs KiCad")
def test_drawn_schematic_reaches_the_map(tmp_path):
    bench = Bench(tmp_path)
    tools = voice.register(FakeMCP(), bench)
    assert "on the Map" in tools["draw_schematic"]("nine volt", PARTS)["say"]
    shown = data.project(tmp_path, "bench")["map"]
    assert {c["ref"] for c in shown["components"]} == {"BT1", "R1"}
    assert "step" in tools["wiring_start"]()
