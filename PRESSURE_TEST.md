# Pressure test, v0.1.1

A pass is three passes in a row. The "Here" column is the build machine: a clean checkout on Linux with a fresh Python,
Chrome and KiCad 9.0.2, on 2026-12-31. It runs the real code with recorded or made-up inputs. It has no glasses, iPhone,
Mac or real email, so those parts are **NOT TESTED** until you do the last column, three times each.

| # | Feature | Tests (`evals/test_*.py`) | Here | On your Mac: do this | You |
|---|---|---|---|---|---|
| 1 | Glasses voice | spoken, voice_server, laptop, tone | PASS 3/3 for the voice tools and replies; no real audio, a script plays Claude | Say "Friday, what am I looking at?" | NOT TESTED |
| 2 | Camera, live look | batch, meter | PASS 3/3 for the logging logic; reading a real meter photo has never been tested | Look at a meter and ask for the reading | NOT TESTED |
| 3 | Camera, high-res photo | highres | PASS 3/3, made-up photos | Turn it on in Settings, press the capture button | NOT TESTED |
| 4 | Sharper vision | sight | PASS 3/3, generated frames | Read a small chip marking, then a resistor | NOT TESTED |
| 5 | Logging, naming, rename, delete | session, naming, labels, rename, voice_delete, removed | PASS 3/3, a script plays Claude | "Log that voltage", rename it, delete it, Undo | NOT TESTED |
| 6 | Calculations | calcs, bad_cells | PASS 3/3 | "What current should R1 carry?" | NOT TESTED |
| 7 | Schematic from a description | draw, boardmap | PASS 3/3, real KiCad 9 | "Draw it: 5 volts, 330 ohms, one LED" | NOT TESTED |
| 8 | Guided wiring | wiring | PASS 3/3 | "Walk me through wiring it" | NOT TESTED |
| 9 | PCB | hw | PASS 3/3, real ERC, routing and DRC | "Make a board for it" | NOT TESTED |
| 10 | Excel export and send to yourself | excel, dashboard | PASS 3/3, nothing was sent | Export, open in Excel, email it to yourself | NOT TESTED |
| 11 | Dashboard and chat | dashboard, dashboard_ui, look, chat | PASS 3/3, Chrome, Claude stood in for | Type "what's the voltage on R1?" | NOT TESTED |
| 12 | Fresh install | install, launcher | PASS 3/3, stand-ins for the Mac tools | `INSTALL_ON_MAC.md` | NOT TESTED |
| 13 | Merge with your email+text copy | merge | PASS 3/3, plus one full-size trial | `INSTALL_ON_MAC.md`, step 3 | NOT TESTED |
| 14 | Away from home | pair, launcher | PASS 3/3, no real network | Wi-Fi off on the phone, Tailscale on, ask something | NOT TESTED |

No failures here. Full suite each time: 375 passed and 7 skipped, and the 7 skipped tests (they need KiCad) passed in a
separate run with KiCad on.

If one fails on the Mac, write down what you said, what happened and the time. The logs are
`~/Library/Logs/loupe.log` and `~/Library/Logs/loupe-dashboard.log`.
