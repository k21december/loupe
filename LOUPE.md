# Loupe (Friday V2)

Loupe is the system; Friday is still the voice. Branch `friday-v2`.

| Part | State |
|---|---|
| One button: iPhone patch and Mac start service | Built. Service tested on Linux with a fake session. Swift never compiled. |
| PCB design (`find_part`, `part_pins`, `design_pcb`) | Built. Demo board passes ERC and DRC with KiCad 9.0.2 on Linux. Not run on a Mac. |
| Live dashboard | Built by a separate task: see [DASHBOARD_GUIDE.md](DASHBOARD_GUIDE.md). Friday's server now writes the heard/flagged feed and status. "Glasses connected" shows only for 90 s after a camera photo is logged; otherwise "No signal". |
| Email an export by voice (`friday-mail`) | Built, tested with a fake sender. Mac Mail never run. Claude Code asks in the terminal before each send (see DASHBOARD_GUIDE.md). |
| Board map and Excel export tools (`save_board_map`, `export_project`) | Built, unit tested; never used with real glasses photos. |
| One-command installer and 6-day phone re-sign | Written; never run on a Mac. |

## Updating from the R1, R2, ... labels

Entries logged by the older build are relabeled (R2 → C1, R5 → I1, calculation C1 → CALC1). After the new code is in
this folder:

1. Close the project workbooks in Excel.
2. Run `./install_loupe.sh` (it restarts the dashboard).
3. In this folder, run `.venv/bin/python -m friday.relabel`. It does every project in `~/Friday`, and prints
   "Nothing to relabel" if the restart already did it. A project "left alone" says why; fix that and run it again.
4. Restart the glasses session.

To preview one project without changing it: `.venv/bin/python -m friday.relabel "RC test"`. Each relabeled workbook and
journal is first copied to the project's `backups/`. Text you or Friday wrote (notes, feed lines) keeps the old IDs,
and so do deletes already in the chat trash.

## By voice from the glasses

These are served by `friday-hw`, which `install_loupe.sh` already registers (restart the glasses session to get them),
and by laptop mode (`friday.talk`).
Tested on Linux with no glasses or microphone.

- **Delete:** "delete the last reading", "remove R3 from Board 8", "delete project xyz". Friday reads back what will
  go and waits for a yes. It moves to `~/Friday/.trash`, shows in the live feed with Undo, and "restore it" brings it
  back. The server cannot hear you: it trusts Claude to pass on your words, and it refuses an answer that comes less
  than 3 s or more than 2 minutes after the read-back was prepared.
- **Draw:** "design a circuit with a 9 V battery, R1 10k ..." draws a KiCad schematic (ERC checked, no board) and
  shows it on the dashboard Map. ERC does not show that the circuit works.
- **Wire it up:** "walk me through wiring it" gives one breadboard connection per step, supply last. Send a photo to
  have the step checked, or just say it's done. Two-lead parts, DIP chips and three-leg transistors only. No steps for
  mains, supplies over 30 V, lithium cells or capacitors of 1000 µF or more.

## What the camera can't read

Over the glasses' Bluetooth video, small markings (especially in a photo of a screen) are often unreadable. Friday
says so and asks you to get closer or tell her the value; she does not guess. Wi-Fi video would need a paid Apple
developer account, which this project has not bought.

## Install (Mac)

    git clone <this repo> loupe
    cd loupe && ./install_loupe.sh

One clone, one command. It installs the tools with Homebrew, builds and signs the phone app in [`ios/`](ios) (it asks
the Xcode, sign-in and phone questions), registers Friday and `friday-hw` with Claude Code, and starts the background
services. Coming from the separate VisionClaude app: the Loupe app is a new app on the phone, so pair it again and
delete the old one.

A free Apple ID build expires after 7 days. After a successful install, `tools/resign_phone_app.sh` rebuilds it every 6 days
while the Mac is on and the iPhone is reachable and unlocked. If it fails you get a notification.

## Pair the phone (QR)

With the Loupe session running on the Mac, in the `friday` folder:

    .venv/bin/python -m friday.pair

Scan the code with the iPhone's **Camera** app, open the link, and tap **Pair**. It fills in the Mac's address, port
and token (plus the Tailscale address for away from home), so nothing is typed. The app only accepts home-network and
Tailscale addresses and always asks first. The code contains your token: don't screenshot or share it.
Built and tested on the Mac side only; the Swift has never been compiled.

## Laptop mode (no phone app)

Pair the glasses to the Mac in Bluetooth settings, then in the `friday` folder:

    .venv/bin/python -m friday.talk --mic Ray-Ban     # Enter to talk, Enter to send; add --tap to try the glasses tap

Choose the glasses as the Mac's sound output so you hear the answer. macOS will ask to allow the microphone.
Speech is transcribed on the Mac; the speech model downloads once. **Never run on a Mac or with glasses.** macOS may
give the glasses' tap to the Music app instead of `--tap` (which also needs Accessibility permission); Enter always works.

Photos: drop them on the dashboard, or:

    .venv/bin/python -m friday.inbox            # watches ~/Friday/inbox
    .venv/bin/python -m friday.inbox --webcam   # one photo from the laptop camera

**Without the phone app (untested):** let the Meta AI app import glasses photos to the iPhone, then use a Shortcut
that saves the latest photo to a folder in iCloud Drive, and run `friday.inbox --watch` on that folder
(`~/Library/Mobile Documents/com~apple~CloudDocs/<folder>`). You run the Shortcut yourself. Nobody has tried it, so
there is no latency figure and no claim that it works.

## High-res photos (12 MP, off by default)

The glasses' Bluetooth video is too small for complex boards. With this mode on, press the glasses' **capture
button**: the Meta AI app saves the photo to iPhone Photos, iCloud Photos brings it to the Mac, and Loupe copies it
into the project Friday last worked in. It shows in the Photo view and the captures strip marked HI-RES, and Friday
can zoom into it at full resolution. Turn it on in the dashboard: **Settings -> High-res photo mode**. Nothing is
uploaded beyond Apple's own iCloud sync (and, as with any photo you ask Friday about, what she looks at goes to
Claude). No paid Apple account or extra entitlement is involved.

**Never tried with real glasses, an iPhone or a Mac.** Check these three first:

1. With a Friday glasses session running, press the capture button once. Does a photo appear in iPhone Photos? (The
   app already uses a double-press to send a live frame. If a single press does nothing during a session, this mode
   can't work while streaming.)
2. In the Meta AI app, turn on importing or auto-saving photos to the iPhone, so you don't import by hand.
3. Get one glasses photo onto the Mac and run `.venv/bin/python -m friday.highres --check ~/path/to/it`. It prints
   the camera tag. If it says "not recognised", use a glasses-only folder and tick **Take every new photo**.

**Which folder to watch.** iCloud Photos does not put photos in an ordinary folder; they live inside the Photos
library. On iPhone and Mac turn on iCloud Photos, and on the Mac choose Photos -> Settings -> iCloud ->
**Download Originals to this Mac** (otherwise the Mac may only hold small versions). Then pick one:

- **The library itself (automatic).** In Photos -> Settings -> General, "Library Location" shows where it is,
  usually `~/Pictures/Photos Library.photoslibrary`. Put that path in Settings; Loupe reads its `originals` folder
  and never writes there. macOS will probably refuse until you give the program running Loupe (Terminal, or the
  `.venv` Python) **Full Disk Access** in System Settings -> Privacy & Security, which also lets it read your other
  private files. Only glasses-tagged photos taken after you turned the mode on are copied. This relies on Apple's
  internal layout, which a macOS update can change.
- **An export folder (no extra permission).** Leave the default, `~/Pictures/Loupe Glasses`. In Photos, select the
  new glasses photos and choose File -> Export -> **Export Unmodified Original** into it (keeps the camera tag).
  One manual step per batch.
- **An iCloud Drive folder.** An iPhone Shortcut saves the latest photo to a folder in iCloud Drive; watch
  `~/Library/Mobile Documents/com~apple~CloudDocs/<folder>`. You run the Shortcut yourself.

The dashboard looks every few seconds while it is running; Friday also looks when she is asked for a photo. The
Settings box shows the last photo added and the last one left alone, with why. Copies are saved upright with the
location and other EXIF data removed. How long iCloud takes has not been measured.

## Sharper vision

- **Burst:** when a look uses the glasses camera, the phone sends up to 8 frames taken over about a second. The Mac
  picks the sharpest, stacks the others onto it and cleans up the result before Claude sees it. If that fails, Claude
  gets one plain frame. Needs the phone app rebuilt and the Loupe session restarted.
- **Zoom and readers:** Friday can enlarge part of a photo, read part markings (local OCR) and read resistor color
  bands. When a reader isn't sure, she says so and asks you to lean closer.
- **Board view:** photos of a board are stitched into one picture per project, in `<project>/boardview/`.
- All of it runs on the Mac. Run `./install_loupe.sh` again to get the new libraries.

Limits: stacking removes noise but can't add detail the glasses never captured. The resistor reader has only been
tried on drawn resistors, so meter anything that matters.

## Not built yet

A wake word on the laptop, joining `friday-mail` to
your Mac email feature (it uses Mac Mail for now), Android.

## Meta review (later; submitting needs your OK)

To drop Developer Mode for other users, Meta has to approve the app for its Wearables toolkit. Expect to need: a
verified developer account and business or ID verification, an app name and icon, a privacy policy, a description of
how camera and microphone data are used, and a demo video. Check Meta's current list at
https://wearables.developer.meta.com before relying on this; I did not verify it. Distribution outside your own
devices may also need the paid Apple account you ruled out.

## One button

1. `install_loupe.sh` above builds the app with the button in it and starts the Mac service.
2. Open the app once by hand and allow the microphone, speech and Bluetooth.

The start service runs only `start.sh`, in a tmux session called `loupe`. **Claude Code asks you to
accept the development-channel prompt when it starts, and Loupe does not answer it for you.** After a reboot, run
`tmux attach -t loupe` on the Mac once and accept it (detach with Ctrl-b then d). So it is truly one button only
while that session stays up.

### The Shortcut

In Shortcuts, make a new shortcut called **Start Loupe**:

1. **Get Contents of URL**: `http://<your Mac's Tailscale IP>:8766/start`, Method **POST**, Headers
   `Authorization` = `Bearer <the text in ~/.config/loupe/token on the Mac>`.
2. **Wait** 8 seconds.
3. **Start Loupe** (the app's action).

Then Settings, Action Button, Shortcut, Start Loupe. In Control Center add a Shortcuts control for the same one.
The phone needs Tailscale on. The token travels inside Tailscale's encryption; don't share the shortcut.

iOS may refuse to start the microphone while the app is in the background. The action then asks to open the app.
Only a real phone can tell which happens.

## PCB design

Free tools. On the Mac:

    # KiCad 9: INSTALL_ON_MAC.md, step 2 (Homebrew installs KiCad 10, which is untested here)
    brew install openjdk@21
    mkdir -p ~/.config/loupe && curl -L -o ~/.config/loupe/freerouting.jar \
      https://github.com/freerouting/freerouting/releases/download/v2.0.1/freerouting-2.0.1.jar
    python3 -m friday.hw.demo_esp32    # use .venv/bin/python

Use Freerouting **2.0.1**: 2.1.0 left nets unrouted on the demo. It may try to reach its own server when it
starts; its analytics are turned off with a flag.

Output goes to `<project>/hardware/<name>/`: schematic (and PDF), board, ERC/DRC reports, `gerbers-DRAFT.zip`,
BOM, top and bottom renders, `report.json`. A design says DRAFT even when it passes. Nothing is ever ordered.

Limits:
- Small 2-layer boards, up to 80 parts. No length matching, controlled impedance or power-integrity checks.
- Parts and pinouts come from KiCad's libraries. LCSC numbers are left blank unless given; none are invented.
- Schematics are generated from a plain data spec (not SKiDL or atopile), so photo or datasheet text can't run code.
- Schematics use one labelled net per pin. Correct for ERC, plain to read.
- The autorouter does not always finish. When it doesn't, DRC fails and the design says NOT DONE.
