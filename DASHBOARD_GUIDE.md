# Loupe dashboard guide

## Open it
In the Friday folder: `python3 -m friday.dashboard`, then open http://localhost:8767/.

It reads and writes only `~/Friday/` (or `FRIDAY_HOME`). Nothing is uploaded.

### On your phone (optional, Tailscale)
1. Run `python3 -m friday.dashboard --tailscale`.
2. On the phone, open the printed address once, with the text of `~/.config/loupe/token` after `?k=`.
   That sets a cookie, so later visits need only the address. Don't share the link.

### Pair the iPhone app
With the Loupe session running, open http://localhost:8767/pair on the Mac, or **Settings > Show pairing code**. The page
opens on the Mac only, because the code holds your Loupe token. Don't screenshot or share it.

## Look around with the sample
1. Press **Load sample project** (bottom left). Everything in it is made up and labeled SAMPLE. The two photos are
   copies of your EECE 2150 board photos, and the part boxes on them were placed by hand.
2. Press **Remove sample** to delete it. Only the sample folder is deleted.

## The page
- **Top:** glasses and Friday status, project, Export, Open in Excel. "No signal" means nothing reported in the last
  90 seconds.
- **Left:** your projects, newest first. On a phone, use the menu at the top.
- **Right (bottom on a phone):** live feed. **Undo** removes that one logged row from the workbook.

Something new slides in and glows for two seconds; everything else stays put. If your system is set to reduce motion,
nothing moves. The arrow keys switch tabs.

## The tabs
- **Map:** the schematic drawn from the board mapping, a saved circuit, or a KiCad design. Move over it for the loupe.
  Click a part for its pins and confidence. Dashed means confidence under 0.80. **Photo** shows the capture with the
  mapped parts. Add a photo with **Add photo** or drag it onto the page.
- **Readings:** trends and the full table.
- **Calculations:** formula, inputs, result.
- **Parts:** parts list, design BOMs, notes.
- **Files:** workbook, schematics, datasheets (put them in `<project>/datasheets/`), photos, PCB files.
- **PCB:** each design with its ERC/DRC results, renders, schematic PDF, BOM and draft Gerbers. A pass is not the same
  as ready to order: review it first.

## Export
Press **Export**, tick what you want, press **Make export**, then **Download**. Sheets go into one workbook with its
formulas. Adding schematics, photos or PCB files makes a zip. Copies are kept in `<project>/exports/`.
Home-folder paths are removed from text, and location and other metadata is removed from photos. What is **in** a
photo or PDF is not checked, so look before you share.

## Sending by voice
Say "export the readings and send it to Ryan". Friday (`friday-mail`) reads back who it goes to and sends only after
"yes, send it", through Mac Mail. Saved recipients go in `~/Friday/contacts.json`: `{"Ryan Lee": "ryan@example.com"}`.

Claude Code also asks for approval in the Mac's terminal before each send, so it is **not yet hands-free**. That is
deliberate: the "yes" is passed on by the model, and text in a photo or datasheet could try to fool it. If you accept
that risk, add `"mcp__friday-mail__send_email"` to the allow list in `session/.claude/settings.local.json`.

## Testing by photographing a screen
You can point the glasses at a board photo or schematic on a laptop screen. Expect worse results than with a real
board: glare, moiré stripes, tilted angles and small text all hurt. Turn brightness to medium, zoom the image large,
and hold your head square to the screen. A good result on a screen does not show it will work on a bench, or the
reverse. None of this has been tested with real glasses yet.

## Back up (optional)
Copy `~/Friday/` anywhere: iCloud Drive, Dropbox or a private git repo. Close Excel first. To move the folder, set
`FRIDAY_HOME` to the new place.

## Chat

Type to Friday at the bottom of the dashboard when you aren't wearing the glasses. It runs Claude Code on this
computer under your own subscription, so `claude` must be installed and signed in.

- "add a 10k resistor to project xyz", "log 4.98 V at pin 6 on board 8", "what's the current through R3".
- Readings are read back first; answer "yes" to save.
- Deleting a project or removing entries shows a Confirm button. Nothing moves until you press it, and it goes to
  `~/Friday/.trash`, not away.
- Changes appear in the live feed with Undo.
- Enter sends, Shift+Enter adds a line. Stop ends a long reply. New chat starts over.
- Email isn't available from the chat.
