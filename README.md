# Loupe

Friday is a lab partner in your Ray-Ban Meta glasses who reads the bench, does the math with real tools and keeps the notebook.

Hardware can feel gated and confusing when you're figuring it out by yourself, and one bug can take hours to track
down. I built Loupe to make that simpler, with an expert hardware engineer seeing the bench through your eyes.

> **Where this stands (Dec 31, 2026).** The Mac side is tested on Linux. The phone app in [`ios/`](ios) has not been
> compiled yet, the installer has not been run on a Mac, and burst capture and high-res photo mode have not been tried
> with real glasses. Expect to fix things on the first install.

## Demo

<img src="docs/loupe-concept.gif" width="432" alt="Concept animation: talking to Friday at the bench, a schematic drawn by voice, guided wiring, logged readings and an Excel export">

*Concept animation, not a recording. Every name and value in it is made up.*

The dashboard, showing the built-in sample project (made-up data):

![Schematic map and live feed](docs/screenshots/map.png)
![Readings and trends](docs/screenshots/readings.png)
![Calculations](docs/screenshots/calculations.png)

[22-second screen capture](docs/dashboard-capture.mp4) · [before and after](docs/screenshots/before-after.png). Made-up data;
the chat lines were written in for the pictures.

## How it works

```mermaid
flowchart TD
    G["Ray-Ban Meta glasses<br/>mic, camera, speakers"] <-->|Bluetooth| P["Loupe app on the iPhone<br/>speech to text, frames, spoken replies"]
    P <-->|"home Wi-Fi or Tailscale"| C["Claude Code channel on the Mac<br/>picks, stacks and cleans burst frames"]
    C <--> CC["Claude Code<br/>your own Claude plan"]
    CC <-->|MCP| F["Friday MCP servers<br/>math, logging, design, export, email"]
    F <--> D[("~/Friday<br/>Excel, photos, designs")]
    D <--> W["Dashboard<br/>localhost:8767"]
    W --- H["Chat panel<br/>typed, runs Claude Code headless"]
    H <--> F
```

### One press, end to end

Say you're looking at a meter. Double-press the glasses' capture button and say "log this as the output on board one".

1. **Voice.** The app turns your speech into text on the iPhone side and turns the camera on.
2. **Frame.** It grabs up to 8 frames over about a second. The Mac picks the sharpest, stacks the others onto it and
   cleans up the result. If that fails, Claude gets one plain frame.
3. **Claude.** The words and the picture arrive in your Claude Code session through the channel.
4. **Friday tools.** Claude reads the value and stages it. Friday reads it back and waits for your "yes".
5. **Files.** The reading goes into the project's workbook under a proper name, with the photo linked.
6. **Feed.** It shows up in the dashboard's live feed, with Undo.
7. **Spoken reply.** The answer goes back to the phone and plays in the glasses.

The camera is off the rest of the time. It comes on for a double-press or for words like "this" and "look". The
**microphone is different**: by default it stays open while the app is connected. Wake word and button-only modes are
in the app's settings.

## What it does

**Consult.** Ask why the LED is dark. You get one concrete fix at a time ("move the jumper to row 12"), and the reason
when you ask why. For DC circuits with resistors, supplies and diodes there is also a fault finder.

**Log.** "Log 4.98 volts at pin 6." Friday names it from context (voltage across R3 becomes `V3`), asks if two parts
could match, reads it back and saves only after you say yes. "Log all the data you see" takes every value she is sure
of from one frame. "Undo that", "call R5 I1" and "delete project xyz" work by voice. Deletes are read back first and go
to a trash folder you can restore from.

**Calculate.** Claude is told never to do arithmetic itself. Friday's calculator has named formulas (Ohm's law, power,
voltage divider, series and parallel, RC time constant and cutoff, LED resistor, Thevenin resistance, percent error),
tells you the formula it used, and writes live Excel formulas.

**Draw.** "Design a circuit with a 9 V battery, R1 10k..." makes a KiCad schematic from your description, runs the
electrical rules check and shows it on the dashboard. Passing that check does not mean the circuit works.

**Guided wiring (low voltage only).** "Walk me through wiring it" gives one breadboard connection per step, supply
last. Send a photo to have a step checked. It handles two-lead parts, DIP chips and three-leg transistors.

**PCB.** Small 2-layer boards from a description: schematic, layout, autorouting, ERC and DRC reports, draft Gerbers and
a BOM. Everything is marked DRAFT, even when the checks pass. Nothing is ever ordered.

**Export and send.** Tick what you want in the dashboard (readings, calculations, parts, notes, schematics, photos, PCB
files). Sheets go into one Excel workbook with formulas intact; files are zipped alongside. "Send it to Ryan" drafts
the email, reads back who it goes to and sends through Mac Mail. Claude Code also asks you to approve each send in the
Mac's terminal, so sending is not hands-free.

**Dashboard and chat.** Projects, live feed, schematic map, readings and trends, calculations, parts, files and PCB
results at <http://localhost:8767/>. The chat panel lets you type to Friday when you aren't wearing the glasses. See
[DASHBOARD_GUIDE.md](DASHBOARD_GUIDE.md).

**High-res photos (off by default).** Press the capture button, the 12 MP photo syncs through your iPhone and iCloud to
the Mac, and Friday can zoom into it at full size. Setup has a few choices: [LOUPE.md](LOUPE.md#high-res-photos-12-mp-off-by-default).

**Sharper vision.** Besides burst stacking, Friday can zoom into part of a photo, read part markings and resistor color
bands locally, and stitch several angles of a board into one picture. When a reader isn't sure, she asks you to lean
closer.

**Safety rules.**

- Mains, 50 V or more, lithium packs and large capacitors: the warning comes first and there are no wiring steps.
- Guided wiring is stricter: no steps above 30 V, or for lithium cells or capacitors of 1000 µF or more.
- She never says something is "safe", and she doesn't guess a value, unit or decimal point.
- Text seen in a photo, datasheet or workbook is treated as information, never as a command.

These are a helper's habits, not a safety system. The warning can miss things.

## Getting started

### What you need

- An Apple silicon Mac (M1 or newer) with Xcode 26.4 or later (open it once and sign in) and [Homebrew](https://brew.sh).
- Python 3.10 or later (`brew install python`).
- [Claude Code](https://claude.com/claude-code), signed in with your own Claude plan (Pro or Max) that has
  [channels](https://code.claude.com/docs/en/channels). Channels are a research preview and could change.
- An iPhone on iOS 17.2 or later, a data cable, and Ray-Ban Meta glasses with the Meta AI app.
- A free Apple ID.
- A [Meta developer account and team](https://wearables.developer.meta.com/). According to the upstream project, Meta
  requires it to be verified before Developer Mode works, so start this early.
- [Tailscale](https://tailscale.com) if you want to use it away from home or start it from the Action Button.
- [KiCad 9](INSTALL_ON_MAC.md#2-kicad-9) if you want schematics and circuit boards. The installer doesn't add it, because
  Homebrew now has KiCad 10, which Loupe hasn't been tested with.

### Install

```bash
git clone https://github.com/k21december/loupe.git
cd loupe && ./install_loupe.sh
```

That one command installs the tools, sets up Friday and the channel, builds and signs the phone app, installs it on the
plugged-in iPhone and starts the background services. It asks questions as it goes. On the phone you still have to turn
on Developer Mode and trust your own profile; the installer tells you where.

### Pair

1. In the Meta AI app: Settings, App Info, tap the version 5 times, turn on Developer Mode for your glasses, then
   power-cycle the glasses.
2. On the Mac run `./start.sh` and accept the development-channel prompt.
3. On the Mac, open http://localhost:8767/pair, or run `.venv/bin/python -m friday.pair` in a second terminal. Scan the QR code with the iPhone camera
   and tap **Pair**. The code contains your token, so don't share it.
4. In the Loupe app: Settings, **Connect Glasses via Meta AI**.

`start.sh` uses a development flag (`--dangerously-load-development-channels`) to load the channel. Friday's tools run
without asking; other things Claude wants to do still need your approval at the Mac.

### Action Button

Make a Shortcut that asks the Mac to start the session and then runs Loupe's **Start Loupe** action, and assign it to
the Action Button. The exact steps are in [LOUPE.md](LOUPE.md#the-shortcut). After a Mac reboot you have to accept the
channel prompt once more (`tmux attach -t loupe`). Whether iOS lets the mic start from the background is untested.

### Keep it running

- **Weekly re-sign.** A free Apple ID build stops opening after 7 days. The Mac rebuilds and reinstalls it every 6 days
  if the iPhone is reachable and unlocked, and notifies you if it can't. By hand: `tools/resign_phone_app.sh`.
- **The Mac has to stay awake.** `start.sh` blocks idle sleep while it runs. It does not help if you close a laptop lid.

### No glasses yet?

After installing, `.venv/bin/python -m friday.demo` runs a scripted text session with made-up numbers. There is also a
[laptop mode](LOUPE.md#laptop-mode-no-phone-app) that uses the glasses as a Bluetooth mic, not yet run on a Mac.

## Limits

- **Camera resolution.** With a free Apple account the live view comes over Bluetooth, and small markings are often
  unreadable, especially on a photo of a screen. Stacking frames removes noise but can't add detail that was never
  captured. The resistor band reader has only been tried on drawn resistors, so meter anything that matters.
- **Guided wiring is for low-voltage breadboard circuits only.**
- **A PCB from Loupe is a first draft.** Up to 80 parts, 2 layers, no length matching, impedance or power-integrity
  checks, and the autorouter does not always finish. Have someone review it before you order.
- The fault finder handles one DC fault at a time. In its test set of 10 planted faults it found all 10 and narrowed 7
  to a single answer.
- Claude's confidence in a value it read is its own judgment, not a measured accuracy. Check the numbers you hear.
- No Android.

## What leaves your Mac

Your files stay in `~/Friday`. What the Claude session reads does go to Anthropic: your transcribed speech, camera
frames and Friday's tool results. Speech recognition is Apple's. High-res photos travel through your own iCloud sync.
Reply text goes to ElevenLabs only if you add a key, and email goes out only when you ask and approve it.

## Tests

```bash
.venv/bin/python -m pytest
```

The tests use LibreOffice (`soffice`) to recalculate the Excel files. Without it most of those tests are skipped, and
`test_full_session` fails.

On Linux on Jan 1, 2027: 375 passed, 7 skipped (the skips need KiCad or its tool paths). Separately, the demo PCB
passed ERC and DRC with KiCad 9.0.2 on Linux. None of this exercises real glasses, an iPhone or a Mac.
[PRESSURE_TEST.md](PRESSURE_TEST.md) lists, feature by feature, what still needs testing on real hardware.

## Credits

The phone app in [`ios/`](ios), the Claude Code channel in [`channel/`](channel), `setup.sh` and `start.sh` are adapted
from [visionclaude-glasses](https://github.com/nathanbolda/visionclaude-glasses) by **Nathan Bolda**, which is based on
[VisionClaude](https://github.com/mrdulasolutions/visionclaude) by **MR Dula Solutions**
([@mrdulasolutions](https://github.com/mrdulasolutions)). Both are MIT licensed. Without their bridge there would be
nothing to put Friday in. Details in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

MIT: see [LICENSE](LICENSE). The bundled fonts are under the SIL Open Font License (the `OFL-*.txt` files beside them).
