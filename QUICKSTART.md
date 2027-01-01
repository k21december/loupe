# Quickstart: Mac, Xcode, glasses

> **Outdated for setup (Dec 31, 2026):** the phone app and channel now live in this repo and `./install_loupe.sh` sets up
> everything. Where this file says to clone the fork or run its `./setup.sh`, do that instead.

"Fork" below is [nathanbolda/visionclaude-glasses](https://github.com/nathanbolda/visionclaude-glasses), and
"fork README" is [its README](https://github.com/nathanbolda/visionclaude-glasses#readme), read on Dec 30, 2026
(commit 56fa454). Where the two disagree, the fork README wins. Nobody has run these steps on a Mac for this project yet.

## 0. Check this first: Meta verification

The fork README (Setup, "3. Meta AI app and glasses") says that from December 9, 2026 Meta requires a **verified
developer account** (business or ID verification at [wearables.developer.meta.com](https://wearables.developer.meta.com/))
and a designated test account before Developer Mode can be used. Start that now: without it the glasses step cannot
work. Meta's [getting-started page](https://wearables.developer.meta.com/docs/develop/dat/getting-started-toolkit/)
is the place to confirm the current rule.

Also check the fork README's "What you need" table: macOS 26.2+, Xcode 26.4+, Homebrew, Claude Code signed in,
iPhone on iOS 17.2+ with a data cable, glasses firmware V130+ and Meta AI app V292+.

## 1. Friday on the Mac (no glasses needed)

Clone this repo on the Mac and keep it where you put it.

    brew install python poppler
    cd /path/to/loupe
    ./install_mac.sh
    python3 -m friday.demo

The demo prints every spoken reply and says where it wrote the Excel file and report.

## 2. VisionClaude: fork README, Setup "1. Mac"

Do what it says (open Xcode once, sign in under Settings → Accounts, clone, `./setup.sh`). Then, from the `friday` folder:

    ./install_mac.sh --session /path/to/visionclaude-glasses

This copies Friday's instructions to the fork's `session/CLAUDE.md` (an existing one is backed up) and adds
`mcp__friday` to the allowed tools in `session/.claude/settings.local.json`, so Friday's tools run without a
terminal prompt you could not answer from the glasses.

**Run it again after every `./setup.sh`**, which rewrites that permission file. With a free Apple ID the fork README
says the app stops after 7 days and needs `./setup.sh` again.

## 3. iPhone: fork README, Setup "2. iPhone"

## 4. Glasses: fork README, Setup "3. Meta AI app and glasses"

## 5. Connect: fork README, Setup "4. Connect"

After `./start.sh`, type `/mcp` in that terminal: `visionclaude` and `friday` should both be listed.

## 6. First things to say

Fork README, "Using it": press the capture button once to talk, double-press to talk and show the camera.

1. "Board one is a 10 volt divider: R1 1k from in to out, R2 1k from out to ground. Save it."
2. "Log 5 volts as the open circuit voltage on board one." Friday reads it back; say "yes".
3. Double-press, point at a meter: "Log this as the output on board one." Check the number it reads back.

If something fails, see "Troubleshooting" in the fork README.
