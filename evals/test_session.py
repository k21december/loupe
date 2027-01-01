"""The 'done means' session, driven through the real MCP protocol (a script plays Claude)."""
import asyncio
import json
import sys
from pathlib import Path

import openpyxl
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from test_calcs import recalculated

ROOT = Path(__file__).resolve().parents[1]


async def session(home):
    params = StdioServerParameters(command=sys.executable, args=["-m", "friday.server"], cwd=str(ROOT),
                                   env={"FRIDAY_HOME": str(home), "PYTHONPATH": str(ROOT)})
    async with stdio_client(params) as (read, write), ClientSession(read, write) as s:
        await s.initialize()
        tools = [t.name for t in (await s.list_tools()).tools]

        async def call(tool, **args):
            result = await s.call_tool(tool, args)
            out = json.loads(result.content[0].text)
            assert not out.get("error"), out
            return out

        net = [dict(name="V1", type="V", a="in", b="gnd", value=10),
               dict(name="R1", type="R", a="in", b="out", value=1000),
               dict(name="R2", type="R", a="out", b="gnd", value=1000)]
        await call("save_board", board="1", description="10 V divider, two 1k", netlist=net)
        log = [("supply", 10.01, "V"), ("open circuit", 5.0, "V"), ("loaded", 2.5, "V"), ("load", 500, "ohm"),
               ("output again", 4.99, "V"), ("supply again", 10.0, "V"), ("current through R1", 5, "mA"),
               ("r1 check", 0.998, "kohm"), ("r2 check", 1.002, "kohm"), ("output bad", 9.98, "V")]
        for name, value, unit in log:
            await call("stage_reading", board="1", name=name, value=value, unit=unit)
            await call("confirm_reading")
        rth = await call("calculate", formula="thevenin_resistance_loaded", board="1",
                         inputs={"voc": "V_open_circuit", "vload": "V_loaded", "rload": "R_load"})
        why = await call("diagnose", board="1", measurements={"in": "V_supply_again", "out": "V_output_bad"})
        report = await call("make_report", board="1", discussion="Output read high once; check R2.")
        return tools, rth, why, report


def test_full_session(tmp_path):
    tools, rth, why, report = asyncio.run(session(tmp_path))
    assert len(tools) == 17
    assert rth["value"] == 500
    assert set(why["faults_that_fit"]) == {"R1 shorted", "R2 open"}
    text = Path(report["file"]).read_text()
    assert "V_output_bad" in text and "500 Ω" in text and " safe" not in text.lower()
    book = Path(report["workbook"])
    wb = openpyxl.load_workbook(book)
    assert wb.sheetnames == ["Boards", "Readings", "Calculations", "Parts", "Notes"]
    assert wb["Readings"].max_row == 11
    done = recalculated(book, tmp_path)
    errors = [c.value for ws in done for row in ws.iter_rows() for c in row
              if isinstance(c.value, str) and c.value.startswith(("#", "Err:"))]
    assert not errors
    assert done["Calculations"]["F2"].value == 500
    assert len((tmp_path / "usage.jsonl").read_text().splitlines()) == 24
