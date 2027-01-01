"""friday-hw: the hardware design tools, as their own MCP server so V1's server stays as it was.

  python -m friday.hw.tools
"""
from .. import export, highres, sight, store, voice
from ..bench import Bench
from . import boardmap, kilib, pipeline
from . import spec as spec_module


def current_project():
    """The project Friday has open right now (read fresh: the main server changes it)."""
    bench = Bench()
    return store.Project(bench.root, bench.project.name).dir


def register(mcp):
    @mcp.tool()
    def find_part(text: str) -> dict:
        """Search KiCad's symbol libraries for a part. Use before design_pcb."""
        try:
            return {"symbols": kilib.search(text)}
        except ValueError as e:
            return {"say": str(e), "error": True}

    @mcp.tool()
    def part_pins(symbol: str) -> dict:
        """Real pin numbers and names of a KiCad symbol ('Library:Name'). Never guess a pinout."""
        try:
            return {"pins": [{k: p[k] for k in ("number", "name", "type")} for p in kilib.pins(symbol)]}
        except ValueError as e:
            return {"say": str(e), "error": True}

    def design_pcb(spec: dict) -> dict:
        """Design a small 2-layer board and run ERC, autoroute, DRC and exports into the open project.

        Only when he asks for a design. spec format:
        """
        try:
            report = pipeline.design(spec, current_project())
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
            return {"say": f"I couldn't design that: {e}", "error": True}
        head = f"{report['hazard']} " if report["hazard"] else ""
        say = (f"{head}The {report['name']} draft passes ERC and DRC; please review it before ordering anything."
               if report["passed"] else f"{head}The {report['name']} design is not done yet; a check failed.")
        return {"say": say, **{k: report[k] for k in ("passed", "status", "checks", "review", "folder")}}

    @mcp.tool()
    def save_board_map(components: list[dict], highlight: str = "") -> dict:
        """Record the parts and connections seen on a real board in photos, for the dashboard.

        components: [{"ref": "R1", "type": "resistor", "value": "1k", "confidence": 0.95,
        "pins": {"1": "IN", "2": "OUT"}, "photo": "<file_path from the channel>", "box": [x, y, w, h]}]
        Only include what you can actually see. Leave out unknown pins and values; never guess.
        box is the part's place in the photo as fractions 0 to 1. highlight: the ref being talked about.
        """
        try:
            unsure = boardmap.save(current_project(), components, highlight)
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
            return {"say": f"I couldn't save that map: {e}", "error": True}
        if unsure:
            return {"say": f"I've mapped it, but I'm not sure about {', '.join(unsure[:3])}; can you get closer?",
                    "unsure": unsure}
        return {"say": f"I've put {len(components)} parts on the board map."}

    @mcp.tool()
    def export_project(include: list[str] | None = None) -> dict:
        """Export to Excel (plus a zip if files are included). Choose from readings, calculations, parts,
        notes, schematics, photos, pcb. Default: readings and calculations. This does not send anything.
        """
        try:
            bench = Bench()
            done = export.export(store.Project(bench.root, bench.project.name), include or export.DEFAULT)
        except (ValueError, KeyError, TypeError, OSError) as e:
            return {"say": f"I couldn't export that: {e}", "error": True}
        return {k: str(v) if k == "file" else v for k, v in done.items()}

    design_pcb.__doc__ += spec_module.__doc__
    mcp.tool()(design_pcb)


def main():
    try:
        from mcp.server.mcpserver import MCPServer as FastMCP
    except ImportError:
        from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("friday-hw", instructions="Friday's hardware design tools. Look pins up with part_pins; never "
                  "guess. Spoken replies are at most 2 sentences. A design is a draft until the user reviews it."
                  "State mains, high-voltage, lithium or large-capacitor hazards first." + voice.INSTRUCTIONS
                  + highres.GUIDANCE + sight.GUIDANCE)
    register(mcp)
    mcp.tool()(highres.photo_tool(current_project, Bench().root))
    sight.register(mcp, current_project, Bench().root)
    voice.register(mcp, Bench())  # not in register(): the typed chat panel keeps its Confirm button
    mcp.run()


if __name__ == "__main__":
    main()
