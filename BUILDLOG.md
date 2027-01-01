# Build log

## Phone app vendored into this repo (t1231-162356-e813, Dec 31, 2026)

- `ios/` and `channel/` come from nathanbolda/visionclaude-glasses 56fa454, so there is one clone and one install command.
- Cut: Home Assistant (commands and voice), the trade "modes" (their settings screen was already unreachable),
  the gateway server and the always-on service. The "pointing words turn the camera on" check moved to `Pointing.swift`.
- Kept on purpose: the `claudevision://` link scheme and the channel's internal name `visionclaude`, which pairing,
  Claude Code's tool names and the saved token depend on.
- The phone patches in `patches/` are built into the source now. The files are left in place, unused.
- High-res photos need no phone-app code: they arrive through the Mac-side folder watch (task t1231-161908-af83).
- Swift has not been compiled (no Mac here). `tools/build_ios.sh` compiles it on a Mac.

## 2026-12-30: "log all the data you see"
- Batch logging is a `readings` argument on `stage_reading`, so confirm, cancel and undo work unchanged by name
  and there is no new tool to pick wrongly.
- Confidence threshold 0.9, floor 0.8. The score is the model's own estimate and is not calibrated, so the bar is
  high; a rejected value costs one more look, a wrong one corrupts the log. Revisit after real bench photos.
- A batch is one journal line, so it is logged whole or not at all, and one undo removes it.

## 2026-12-31: natural, lab-partner replies
- Variation comes from Claude wording each `say` line (facts, numbers, warnings and questions kept), not from random
  templates in code, so tool replies stay deterministic and testable.
- One fix at a time, "why" only when asked; rows and pins are named only when seen or told.
- Hazard cases get no "move this lead" fixes; explaining the danger is still allowed.
- Persona ("she", chill bench buddy, used and avoided words) sits first in the instructions so it frames every rule
  after it. `codex/AGENTS.md` is re-synced from `visionclaude/CLAUDE.md`.

## 2026-12-31: free beyond one subscription
- Voice default stays the iPhone's own. The Premium-voice change is a patch for the fork (not copied into this repo, not compiled).
- Codex gets config and instructions only. A glasses bridge for Codex is a new bridge and waits for an OK.

## 2026-12-31: V2 "Loupe" plan (branch friday-v2)
Order: (1) dashboard, (2) one-button start, (3) PCB pipeline with an ESP32 demo board. Tests for each.
- New code goes in new modules (`events.py`, `net.py`, `dashboard/`, `launcher.py`, `hw/`). No V1 code changes, so the email+text feature on the Mac merges cleanly (see MERGE.md).
- Standard library web server, no web framework, no CDN: nothing to pay for and nothing leaves the Mac.
- "Loupe" is the product name; "Friday" stays the persona. Package and repo are not renamed.
- Name check (Dec 31): taken in places. App Store has "Loupe: What Apps Can See" (developer tools), "Loupe - Sports
  Trading Cards" and "Loupe: Live Screen Translator"; GitHub has 1,300+ repos with "loupe" in the name
  (latentflip/loupe, mysk-research/loupe, Aeastr/Loupe). Fine for a private project; before any public release,
  pick a longer name ("Loupe Bench") or check trademarks.

## 2026-12-31: V2 build notes
- Dashboard: split into its own task (t1231-143704-640e). An earlier command from this task that wrote a first
  version was blocked by the box's permission check ("Undermining Oversight") and was not retried here.
- Hardware tools are a second MCP server (`friday-hw`), so V1's server and its 17-tool test are unchanged.
- Start service never answers Claude Code's development-channel prompt: that is the owner's approval to give.
- App Intent leaves the token in the Shortcut, not in the app, to keep the fork patch small.
- PCB: the schematic is generated directly, so `kicad-cli` ERC checks the real file. Freerouting 2.0.1, not 2.1.0.
- DRC limits lowered to 0.15 mm track/space, 0.2 mm hole, 0.19 mm hole clearance, 1 thermal spoke, because KiCad's
  own ESP32 and USB-C footprints need it. Listed in every design's review notes.
- The SHT4x footprint's keep-out blocked the router from its own pads: the router gets short escape stubs and a
  block over the area; the saved board keeps the original keep-out, so DRC still checks it.
- Supply nets (VBUS, 3V3, ...) are 0.3 mm.
- Renders on the build box have no 3D part models (not installed there); KiCad on the Mac includes them.

## 2026-12-31: Loupe dashboard (dashboard/, events.py, export.py)
- Run: `python3 -m friday.dashboard [--tailscale]` (port 8767). Tests: `evals/test_dashboard.py`.
- Schematic view is a ladder drawing (one rail per net, one row per part), so it draws only the connections in the
  data. It is not a hand-laid schematic like the mockup. Designs over 6 parts scroll at full width.
- Map source order: `<project>/map.json`, then a saved netlist, then the newest `hardware/*/spec.json`.
- Phone access is opt-in and needs the Loupe token; localhost needs none.
- Geist and Geist Mono are bundled (SIL OFL 1.1, Copyright 2024 The Geist Project Authors,
  https://github.com/vercel/geist-font). Add the full OFL.txt from there before any public release.
- Sample photos are downscaled, metadata-stripped copies of two EECE 2150 board photos. Checked on 2027-01-01, see the
  last entry.
- UI audit: applied the free heydamir/unslop checklist by hand (read from GitHub, not installed; unslop.live not
  used). Fixed: dead space in empty states, same empty text on every tab, off-scale spacing and corner radii.
  No gradients as color, glows or emoji. Direction: "Jeweler's bench at night", as given.

### Hooks needed in server.py / bench.py (not edited here)
1. Feed: call `events.log(bench.project.dir, "heard" | "flagged" | "fix", text)`. Logged rows already show.
2. Status strip: call `events.set_status(bench.root, glasses=..., friday="listening"|"thinking"|"speaking"|"idle")`,
   repeated at least every 90 s. Until then it reads "No signal".
3. Board map: a tool that writes `<project>/map.json`: {"highlight": "R2", "components": [{"ref", "type", "value",
   "confidence" 0-1, "pins": {pin: net}, "photo": "photos/x.jpg", "box": [x, y, w, h] as fractions}]}.
   Without it, real projects have no photo overlay.
4. Voice export and send: tools over `export.export`, `export.prepare_send`, `export.confirm_send` (pass the user's
   own words as `user_said`). Pass the Mac copy's email feature as `sender=`; Mac Mail is the default and is
   untested. Change the "drafts only" line in the instructions to match.
5. LOUPE.md still says the dashboard is "Not built"; update it and point to DASHBOARD_GUIDE.md.
6. The installer should start `python3 -m friday.dashboard` in the background.

## 2026-12-31: follow-up to the dashboard run's hooks (t1231-140221-292d)
- Done: `save_board_map` and `export_project` in `friday-hw` (hook 3, export half of 4), LOUPE.md (5), installer
  starts the dashboard (6).
- Not done: feed and status hooks (1, 2): a `server.py` feed hook was in the command the permission check blocked,
  so it waits for the owner's OK. Voice send (4): needs a tool that is not auto-approved, joined to the Mac email feature.

## 2026-12-31: hooks and email wired (the owner approved the server.py hooks)
- `server.py` writes `feed.jsonl` (heard, flagged) and `status.json` (thinking/idle; glasses only on a camera photo).
  It cannot hear speech or see the Bluetooth link, so "listening", "speaking" and a steady "connected" are never claimed.
- Email is a third server, `friday-mail`. `send_email` is not pre-approved: the yes is relayed by the model, so the
  terminal prompt is the real gate. the owner can allow it for hands-free sending.
- PCB demo re-run: 0 ERC, 0 DRC errors. 3 warnings left: module silk past the top edge (antenna overhang) and a
  library-copy mismatch on U1, cause not traced.

## 2026-12-31: Loupe chat panel (friday/chat.py, dashboard/)
- Each message runs his own `claude -p` with `--tools ""`, `--strict-mcp-config`, `--setting-sources ""` and
  `--permission-mode dontAsk`: it can only use Friday's tools. `ANTHROPIC_API_KEY` is removed so it bills the
  subscription. `LOUPE_CHAT_MODEL` and `LOUPE_CLAUDE` override the model and the binary.
- Tools are served by `python -m friday.chat` (same Bench methods and hardware tools), so server.py was not edited.
- Delete and remove are two steps: the model can only ask; the Confirm button acts, in the dashboard process.
  Data moves to `~/Friday/.trash`. Voice `undo` is not offered in chat for that reason.
- The chat keeps its own open project and waiting reading (`~/Friday/.chat/state.json`), apart from the glasses.
- A reading staged by one message can only be confirmed by a later one (enforced in code, not only in the prompt).
- Not in chat: email (friday-mail asks in the terminal before sending, which a headless run can't do).
- "Remove sample" now moves the sample to the trash instead of deleting it.

### Hooks needed outside dashboard/ and chat.py (not edited here)
1. `events.feed` and `Bench.undo` treat a row as removed forever once undone. A row restored from chat is handled
   in `chat.feed`/`chat.undo_row`; voice "undo" would still skip it.
2. server.py holds its open project from startup: if chat moves that project to the trash while a glasses session
   is running, the session should re-read state.json.
3. The installer's Mac service needs `claude` findable (chat.py also looks in ~/.local/bin and Homebrew).

## Glasses follow-ups: delete by voice, guided wiring, schematic from a description (Dec 31)
- New tools live in `friday/voice.py` and are served by friday-hw, not server.py: V1's server keeps its 17 tools,
  friday-hw is already installed and allowed, and the typed chat keeps its Confirm button.
- A delete reuses the chat panel's propose/confirm/trash code. Yes-only, 3 s minimum, 120 s expiry, and a reading
  staged in between cancels it.
- Wiring layout: one row per net, ground to the blue rail, supply to the red rail and connected last. 30 V and
  1000 uF limits are deliberately stricter than the 50 V hazard line.
- A drawn schematic takes the Map over an older photo mapping (`drawn` flag in spec.json).
- Bench.project now follows state.json if its folder is gone, so one process can't recreate what another trashed.

## 2026-12-31: EE labels instead of R<n> (t1231-152421-f1c7)
- `friday/labels.py` names each reading from its unit and name: R3, C1, L1, V3, I3, Q1; other parts `V_C1`,
  `I_D1`, `V_Q1`, `P_R3`; nodes `V_A`, `V_pin6`, `V_supply`. A bare `Q<n>` is always a charge, so `Q_C1` is
  not needed. Repeats are `V3.2` with Label `V3`. Calculations are `CALC<n>` (`C<n>` is now capacitance).
- Readings gained `Label` and `Component` columns. A calculation input `V3` means the newest V3 (on the
  given board first). IDs match without case, because Excel's MATCH does.
- A row that arrives with `Label`/`Component` set keeps them: the hook for `naming.infer`.
- Old projects: `python3 -m friday.relabel "<project>"` shows the mapping, `--write` applies it (backs up first).
  Deletes already in the chat trash still carry the old IDs.
- Merges with running tasks: small edits in `bench.py`, `chat.py`, `voice_delete.py` (uncommitted, theirs),
  `dashboard/data.py` (`component` field), `dashboard/static/app.js` (Label and Part columns).
- Expected IDs in the older tests were renamed to the new labels; no check was removed.

## 2026-12-31: rename entries, and migration on start (t1231-153002-305a)
- `rename_entry` (Bench method; voice through friday-hw, so V1's server keeps its 17 tools, and the typed chat) renames
  a reading: "R5" -> "I1". The tool-count failure noted below is fixed.
  Formulas, calculation inputs, sorted sheets and the journal move with it (`friday/rename.py`, reusing relabel).
  No yes/no step, because renaming back undoes it; workbook and journal are backed up first. A label that
  contradicts the unit (V1 for mA) is refused. A taken label gets `.2`.
- Friday's server and the dashboard now run `relabel.relabel_all` on start, so old R<n> entries in every
  ~/Friday project are migrated. Open or unreadable workbooks are left for the next start.
- `test_full_session` logged a bare "current", which naming now asks about. the owner approved
  (Dec 31, 4:10 PM) changing that one input to "current through R1"; every check is unchanged. Naming still asks.
- Not covered: parts, notes and calculation IDs can't be renamed; a calculation already in the chat trash keeps
  the old ID of a reading renamed after it was deleted.

## 2026-12-31: naming from context
- `friday/naming.py`, called from `stage_reading` (single and batch): a part named by kind ("the LED", "the
  resistor near pin 6") is matched to the board's netlist, photo map, design and already-linked parts. One match is
  reused, several ask one question, none creates the next free R/C/L/D/U/Q and says so. "input" is V_in.
- Choice: names with their own words ("load resistor", "gate voltage", "battery voltage") keep the label.py name,
  so calculations that use `R_load` keep working and nothing is guessed.
- A new part is remembered through the reading's `Component` column; there is no separate parts list for it.
- A plain "LED" with only an unmarked diode on the board asks "Is the LED D1?".
- Open: `test_full_session` expects 17 tools on V1's server; `rename_entry` (t1231-153002-305a) made it 18.

## 2026-12-31: dashboard design pass (t1231-154528-55b8)
- Geist was bundled and loading; the look was the typeface, not a fallback. Now Fraunces (name, project, symbols,
  headings) with IBM Plex Sans and Plex Mono, bundled in `static/fonts` with their OFL licences. Fraunces was picked
  for an engraved feel next to Plex's instrument-like figures. The Geist files are unused now but still there.
- Live feed: time, symbol and value, then the name in small muted text; tags only for non-readings; icon Undo (shown
  on hover where there is a mouse); confidence only below 1, also in the Readings table.
- `events.feed` adds a `reading` field (value, unit, name, confidence) so the page doesn't parse the text.

## 2026-12-31: high-res photo mode (t1231-161908-af83)
- `friday/highres.py`: off by default; Settings in the dashboard. Reads a configurable folder (a Photos library means
  its `originals`), copies new photos into the last-used project as `hires-*.jpg`, upright, EXIF removed.
- Choice: because the folder may be the whole library, only photos tagged Meta/Ray-Ban/Oakley and taken after the
  mode was turned on are copied. The exact tag the glasses write is unverified, hence `--check` and "Take every new
  photo" for a glasses-only folder.
- Claude shrinks large images, so `highres_photo(box=...)` crops at full resolution. It returns the image itself,
  because the dashboard chat has no file-reading tool. It is in friday-hw and the chat server, not V1's server.
- While the mode is on, camera readings say "from the high-res photo" or "from the live stream", and an unreadable
  live frame asks for a capture.
- Not tested with glasses, iPhone, iCloud or macOS (`sips`, Full Disk Access). Unknown whether the capture button
  saves a photo while a glasses streaming session is running.

## 2026-12-31: sharper vision (t1231-163018-b68c)
- `friday/vision.py`: sharpest frame by Laplacian variance; ORB homography per frame onto a 2x grid, weighted mean that
  drops pixels disagreeing with the sharpest frame (motion) and skips frames under 40% of its sharpness; bilateral only
  when fewer than 3 frames stacked, then CLAHE on lightness and a mild unsharp mask. 8 frames of 720x960: 1.3 s on the box.
- `friday/readers.py`: rapidocr (models ship in the package, offline; chosen over tesseract because pip installs it)
  and a classical band reader. Below 0.85 OCR score or 0.6 band confidence is "low_confidence".
- `friday/mosaic.py`: SIFT + homography board view; refuses weak matches; keeps the sharper pixels; assumes a flat board.
- `friday/sight.py`: friday-hw tools zoom_photo, read_markings, read_resistor, board_picture. Not in V1's server or
  the dashboard chat. Fallback order: zoom, high-res photo if on, ask him to lean closer.
- Phone app and channel (branch task/t1231-162356-e813 worktree): glasses looks upload a burst to `/upload`; the
  channel runs `python -m friday.sight burst`. Needs that branch merged with this code to work.
- Not tested: real glasses frames, the Swift changes (no Swift compiler on the box), macOS.

## 2026-12-31: ship-ready pass

- Versions pinned in requirements.txt. Apple silicon only: the pinned onnxruntime has no Intel Mac build, and pinning an
  older one for Intel would be a second, untested set of versions. The installer says so before doing anything.

## 2026-12-31: the product looks like the concept video (t1231-172735-a89f)

- One set of tokens: `static/tokens.css` has the video's colors, fonts and easing. `ios/Loupe/Views/Theme.swift` repeats the
  colors, and `evals/test_look.py` fails if the dashboard, the phone app or the video (`media/video/src/lib.jsx`) drift.
  The video source is ignored by git, so that part of the test is skipped in a checkout without it.
- Schematic lines are now amber like the video, so the part being talked about gets a pool of light instead of a color, and
  the picked part gets corner marks. Dashed still means low confidence.
- Motion: entrance once per tab or project, schematic draw-in once per project (new parts only after that), feed items slide
  in while the rest glide down, a loupe ring opens a project. Data updates never replay an entrance. No library: CSS plus
  one `element.animate`. `prefers-reduced-motion` turns all of it off, in the phone app too.
- The start-up code drew the page twice, which cut every entrance short. The second draw is gone.
- ERC and DRC results are rows with a tick or a cross and the detail text, which used to be hidden in a tooltip.
- Formulas are shown with × and spaces. The stored expression is unchanged.
- `/pair`: the pairing code as a page, on 127.0.0.1 only. The token is only inside the QR code, never in the page text, the
  address or a file. The terminal code still works.
- Phone app: Loupe colors, Fraunces and Plex (copied from the dashboard by project.yml), the mark on the waiting screen, an
  outline mic button that turns solid while active, and "Friday" instead of "Claude" in the transcript. The Swift parses
  (tree-sitter), but it has not been compiled or run: there is no Swift compiler on the box.
- `tools/dashboard_shots.py` makes the screenshots and the capture. `evals/test_dashboard_ui.py` drives the page in Chrome
  and is skipped where playwright or Chrome is missing.

## 2026-12-31: master run list (t1231-172838-74d5)

- Deslop pass with the free `deslop` skill (MIT, bhavnicksm/skills 8f423c4), used from outside the repo so it doesn't ship
  to users. 14,352 lines of code before, 14,102 after, 17 files. 353 passed and 10 skipped both times.
- Cut: phone-app code nothing calls (the old camera picker and voice picker screens and their helpers), comments that only
  narrate, divider banners, one unused variable. Kept: every "why" comment, the token and localhost checks, the
  de-energize rules, the broad `except`s that keep a bad workbook from stopping Friday, and all of `evals/`.
- The Swift still parses (tree-sitter). It has not been compiled: there is no Swift compiler on the box.
- `tools/merge_into_mac.py`: his copy may be any older zip with no git history, so each file he changed is merged against
  the released version it is closest to. Backup, then merge, then his and our tests; any failure restores the folder.
- Homebrew's `kicad` is now KiCad 10. The generated files and the board script are tested with 9, so the installer no
  longer installs KiCad; INSTALL_ON_MAC.md has the 9.0.8 download.
- The concept video draws the dashboard like the real one now (header, tabs, tables, Settings, Export, feed, chat). Its
  "wiring steps" table was never in the product, so that shot shows the Map with the light on the current part. The video
  source is now in git (`media/video`, 170 KB, no renders) so it can't drift from the dashboard unnoticed.
- `v0.1.1` moved from the polish commit to the end of this list. The old spot is tagged `v0.1.1-polish`. Nothing is pushed.
- The merge rolls back only on failures that are new since the merge. A trial on the last zip with a made-up texting tool
  showed why: two tests count tools and compare the two instruction files, so they fail in any folder with an extra tool.
- Checks: full suite three times in a row on a clean checkout (375 passed, 7 skipped, and the 7 with real KiCad 9 in a
  second run), and `install_loupe.sh` start to finish in a throwaway home with stand-ins for the Mac-only commands. The
  Python packages and the channel install were real. See PRESSURE_TEST.md for what still needs the Mac, phone and glasses.

## 2027-01-01: getting ready to go public (t0101-011502-bb40)

- Checked every file version in the history, the commit details, and all pictures by eye. Handwriting on the lab board's
  tape is painted out in `SAMPLE-board-a.jpg` and the two phone screenshots.
- The public repo is a copy of this history with GitHub's noreply address on the commits and the painted-out pictures in the
  old commits too, so its commit ids differ from the local ones. Update it from a fresh copy, not by pushing this branch.
- README: concept GIF, clone address, test count.
