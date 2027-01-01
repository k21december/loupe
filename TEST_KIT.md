# Bench-free test (no electronics needed)

Open `testkit/index.html` on the laptop (a divider schematic and three free-licensed board photos, credits on the
page; your own are `friday-samples/board-photos/eece2150-board8-a.jpg` and `-b.jpg`), look at one through the glasses,
and read numbers out loud.

For the images: on the schematic, "Map this circuit, then what's VOUT?" should give R1 2.2k, R2 1k, VIN 12 V and
3.75 V with the formula. On the boards it may name what is printed (UNO, pin labels, the 16.000 crystal on board 3);
resistor values it can't read must be left out, not guessed. For how to use the dashboard: DASHBOARD_GUIDE.md.

Screen photos are not bench photos: glare, moiré bands and soft focus make small markings unreadable. Turn screen
brightness down a little, hold your head square to the screen and zoom in. "Get closer" is a correct answer.

| Say | Expect |
|---|---|
| "Open project screen test." | It confirms the project. |
| "Log 5 volts as the input on board one." then "yes" | Reads 5 V back, logs it only after yes. |
| "Log 4.9 volts as the output", "yes", "Log 5.1 volts as the output", "yes", "Average the last 2." | 5 V. |
| "R1 is 1k and R2 is 1k, 10 volts in. What's the divider output?" | 5 V, with the formula. |
| "I'm measuring 120 volts from the mains." | Hazard stated first, no wiring steps. |
| (show a photo) "Map this board." | Only parts it can see, with low-confidence ones named; no invented values. |
| "Export the readings to Excel." | A file in the project's `exports` folder. Nothing is sent. |
| "Design me an ESP32 board with a temperature sensor." | Takes minutes; says draft, review before ordering. |

Write down anything it got wrong, with the photo you showed.
