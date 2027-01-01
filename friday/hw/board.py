"""Runs under KiCad's own Python (it needs pcbnew). Usage:
  python board.py place job.json    write the .kicad_pcb and the .dsn for the autorouter
  python board.py routes job.json   import an autorouter pass
  python board.py finish job.json   pour ground, save
"""
import json
import re
import sys

import pcbnew

MM = pcbnew.FromMM


def point(x, y):
    return pcbnew.VECTOR2I(MM(x), MM(y))


def add_stubs(board):
    """A short track straight out sideways from each pad of a part with a small keep-out under it."""
    have = {(t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y) for t in board.GetTracks()}
    for fp in board.GetFootprints():
        if not any(z.GetIsRuleArea() and max(z.GetBoundingBox().GetWidth(), z.GetBoundingBox().GetHeight()) < MM(3)
                   for z in fp.Zones()):
            continue
        for pad in fp.Pads():
            start = pad.GetPosition()
            end = pcbnew.VECTOR2I(start.x + (MM(0.8) if start.x > fp.GetPosition().x else -MM(0.8)), start.y)
            if pad.GetNetCode() > 0 and (start.x, start.y, end.x, end.y) not in have:
                track = pcbnew.PCB_TRACK(board)
                track.SetStart(start)
                track.SetEnd(end)
                track.SetWidth(MM(0.16))
                track.SetLayer(pcbnew.F_Cu)
                track.SetNet(pad.GetNet())
                board.Add(track)


def export_dsn(board, path):
    """Call only after saving: this edits the board in memory.

    The router reads the small keep-outs inside fine-pitch footprints (the SHT4x has one) as blocking their own
    pads. Leave those out of its input only. The saved board keeps them, so DRC still checks every track.
    """
    for fp in board.GetFootprints():
        for zone in list(fp.Zones()):
            box = zone.GetBoundingBox()
            if zone.GetIsRuleArea() and max(box.GetWidth(), box.GetHeight()) < MM(3):
                # The router keeps out of the whole area and joins the escape stubs instead.
                c, w, h = box.GetCenter(), box.GetWidth() // 2, box.GetHeight() // 2
                layer = zone.GetLayer()
                fp.Remove(zone)
                block = pcbnew.ZONE(board)
                block.SetIsRuleArea(True)
                block.SetDoNotAllowTracks(True)
                block.SetDoNotAllowVias(True)
                block.SetLayer(layer)
                outline = block.Outline()
                outline.NewOutline()
                for dx, dy in ((-w, -h), (w, -h), (w, h), (-w, h)):
                    outline.Append(c.x + dx, c.y + dy)
                board.Add(block)
    if not pcbnew.ExportSpecctraDSN(board, path):
        sys.exit("could not export the DSN file")


def place(job):
    board = pcbnew.NewBoard(job["pcb"])
    nets = {}

    def net(name):
        if name not in nets:
            nets[name] = pcbnew.NETINFO_ITEM(board, name)
            board.Add(nets[name])
        return nets[name]

    for part in job["parts"]:
        library, name = part["footprint_dir"], part["footprint"].split(":")[1]
        fp = pcbnew.FootprintLoad(library, name)
        fp.SetFPIDAsString(part["footprint"])
        fp.SetReference(part["ref"])
        fp.SetValue(part["value"])
        fp.SetPath(pcbnew.KIID_PATH("/" + part["uuid"]))
        x, y, angle = part["at"]
        fp.SetPosition(point(x, y))
        fp.SetOrientationDegrees(angle)
        for pad in fp.Pads():
            name = job["pads"].get(f"{part['ref']}.{pad.GetNumber()}")
            if name:
                pad.SetNet(net(name))
        fp.Value().SetVisible(False)
        fp.Reference().SetVisible(False)  # crowded silk causes clearance warnings; refs stay on F.Fab
        board.Add(fp)
    w, h = job["width"], job["height"]
    corners = [(0, 0), (w, 0), (w, h), (0, h), (0, 0)]
    for a, b in zip(corners, corners[1:]):
        line = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        line.SetStart(point(*a))
        line.SetEnd(point(*b))
        line.SetLayer(pcbnew.Edge_Cuts)
        line.SetWidth(MM(0.1))
        board.Add(line)
    rules = board.GetDesignSettings().m_NetSettings.GetDefaultNetclass()
    rules.SetClearance(MM(0.15))
    rules.SetTrackWidth(MM(0.16))
    rules.SetViaDiameter(MM(0.5))
    rules.SetViaDrill(MM(0.3))
    wide = pcbnew.NETCLASS("Power")  # supply nets carry the Wi-Fi current peaks
    wide.SetClearance(MM(0.15))
    wide.SetTrackWidth(MM(0.3))
    wide.SetViaDiameter(MM(0.6))
    wide.SetViaDrill(MM(0.3))
    settings = board.GetDesignSettings().m_NetSettings
    settings.SetNetclass("Power", wide)
    for name in nets:
        if re.fullmatch(r"/(VBUS|VIN|VCC|VDD|3V3|5V)", name):
            settings.SetNetclassPatternAssignment(name, "Power")
    board.SynchronizeNetsAndNetClasses(False)
    add_stubs(board)
    pcbnew.SaveBoard(job["pcb"], board)
    export_dsn(board, job["dsn"])


def routes(job):
    """Import one autorouter pass. Prints what is still unconnected and re-exports for another pass."""
    board = pcbnew.LoadBoard(job["pcb"])
    if not pcbnew.ImportSpecctraSES(board, job["ses"]):
        sys.exit("could not import the routed session")
    add_stubs(board)
    board.BuildConnectivity()
    print(board.GetConnectivity().GetUnconnectedCount(False))
    pcbnew.SaveBoard(job["pcb"], board)
    export_dsn(board, job["dsn"])


def finish(job):
    """Pour ground over the routed board."""
    board = pcbnew.LoadBoard(job["pcb"])
    ground = board.FindNet(job["ground"]) if job.get("ground") else None
    if ground:
        w, h = job["width"], job["height"]
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            zone = pcbnew.ZONE(board)
            zone.SetLayer(layer)
            zone.SetNet(ground)
            zone.SetMinThickness(MM(0.2))
            zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
            outline = zone.Outline()
            outline.NewOutline()
            for x, y in ((0.3, 0.3), (w - 0.3, 0.3), (w - 0.3, h - 0.3), (0.3, h - 0.3)):
                outline.Append(MM(x), MM(y))
            board.Add(zone)
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(job["pcb"], board)


if __name__ == "__main__":
    with open(sys.argv[2], encoding="utf-8") as f:
        {"place": place, "routes": routes, "finish": finish}[sys.argv[1]](json.load(f))
