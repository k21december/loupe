# What Friday costs

> **Outdated for setup (Dec 31, 2026):** the phone app and channel now live in this repo and `./install_loupe.sh` sets up
> everything. Where this file says to clone the fork or run its `./setup.sh`, do that instead.

Goal: nothing to pay beyond **one** subscription. Checked Dec 31, 2026; prices are US and can change.

**Result: the glasses setup needs a Claude subscription and no other paid service.** With ChatGPT instead, only typed
sessions work today. You still need hardware: the glasses, an iPhone, a data cable, internet, and a Mac to build the app.

## The one subscription

| Choice | Price | What you get | Source |
|---|---|---|---|
| Claude Pro or Max | Pro $20/month | Glasses and Friday. Shares the plan's 5-hour and weekly limits | [Claude Pro](https://support.claude.com/en/articles/8325606-what-is-the-pro-plan), [channels](https://code.claude.com/docs/en/channels) |
| ChatGPT Plus or Pro | Plus $20/month | Friday in Codex CLI, typed. No glasses. Free and Go are not listed for Codex CLI | [Codex pricing](https://learn.chatgpt.com/docs/pricing) |

Avoid surprise charges:

- Leave `ANTHROPIC_API_KEY` unset. If set, Claude Code [bills the API instead of your plan](https://support.claude.com/en/articles/12304248-managing-api-key-environment-variables-in-claude-code). Check with `/status`.
- Leave Claude's [usage credits](https://support.claude.com/en/articles/8325606-what-is-the-pro-plan) off. They charge for use past the plan limits.
- In Codex, sign in with ChatGPT, [not an API key](https://learn.chatgpt.com/docs/auth).
- Do not run the fork's `ClaudeVision/server/` ("Gateway Mode"). It needs a paid Anthropic API key. `./start.sh` does not use it.

Channels, which carry the glasses messages into Claude Code, are a
[research preview](https://code.claude.com/docs/en/channels) and could change.

## Every other piece

"Fork" is [nathanbolda/visionclaude-glasses](https://github.com/nathanbolda/visionclaude-glasses), read at commit 56fa454.

| Piece | Cost | Could cost money if | Free way |
|---|---|---|---|
| Friday, Python, `mcp`, openpyxl, Pillow, pytest, poppler | Free, open source | - | - |
| Homebrew, Bun, XcodeGen, the fork (MIT) | Free, open source | - | - |
| Xcode and Apple ID | [Free Personal Team](https://developer.apple.com/support/compare-memberships) | Apple Developer Program, [$99/year per the fork README](https://github.com/nathanbolda/visionclaude-glasses#free-vs-paid-apple-account) (Wi-Fi video, 1-year signing) | Stay free: Bluetooth video, reinstall with `./setup.sh` every 7 days |
| Meta developer account and verification | No fee listed on [Meta's page](https://wearables.developer.meta.com/docs/develop/verification/) | - | Needs age 18+ and, for an individual, a government photo ID and live selfie |
| Meta Wearables toolkit, Meta AI app | No fee listed | - | - |
| Speech recognition (Apple, in the app) | Free | - | - |
| Spoken replies | Free iPhone voice by default | ElevenLabs or a paid Home Assistant engine | See Voice below |
| Tailscale (only away from home) | [Personal plan $0](https://tailscale.com/pricing), non-commercial use only | Work use | Stay on home Wi-Fi |
| Home Assistant (optional) | Free software, needs something to run it on | Buying a box, or a paid cloud add-on | Skip it |
| Excel file | Free to open and edit, see below | Microsoft 365 | Excel for the web, LibreOffice |

## Voice

**Default: the iPhone's own voice. Free, no key.** Leave these empty: the ElevenLabs key in the app's Settings, and
`ELEVENLABS_API_KEY` on the Mac (environment or the channel server's `.env`). With the Mac key set, the server sends
ElevenLabs audio to the phone. The [channel server](https://github.com/nathanbolda/visionclaude-glasses/blob/main/ClaudeVision/channel/server.ts) only calls ElevenLabs when it has a key.

**Sound better, free:** download an Enhanced or Premium English (US) voice. Apple's
[guide](https://support.apple.com/en-us/111798): Settings → Accessibility → VoiceOver → Speech → pick the language and
voice. It lists no price; Enhanced voices can be 100 MB or more.

The app asks for `AVSpeechSynthesisVoice(language: "en-US")`, then switches to the first **Enhanced** en-US voice.
It **never picks a Premium one**. [`patches/visionclaude-premium-voice.patch`](patches/visionclaude-premium-voice.patch)
makes it prefer Premium, then Enhanced. In the fork folder:

    git apply /path/to/friday/patches/visionclaude-premium-voice.patch
    ./setup.sh

The patch applies cleanly to 56fa454. It has **not been compiled or heard on a phone**.

**Local alternative: [Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL-3.0) in Home Assistant.** Set up
[Piper in Home Assistant](https://www.home-assistant.io/voice_control/voice_remote_local_assistant/), then choose it as
the voice engine in the app's Home Assistant settings. Individual Piper voices can have their own licenses. Not tried.

**Paid, optional:** ElevenLabs. It has a [free tier of 10,000 credits a month](https://elevenlabs.io/pricing) without a
commercial license; Starter is $6/month. A comment in the app's code names Fish Audio as a Home
Assistant voice; it is a third-party service, so check its price before using it.

## Excel

Friday writes a normal `.xlsx` with openpyxl; Microsoft Excel is not needed.

- **LibreOffice (tested):** the demo workbook recalculated headless with all 69 formulas giving values, no errors;
  the chart rendered.
- **[Excel for the web](https://www.microsoft.com/en-us/microsoft-365/free-office-online-for-the-web):** free with a Microsoft account. Not tested.
- **Excel mobile:** [free editing only on screens of 10.1 inches or smaller](https://support.microsoft.com/office/9ef8b63a-05fd-4f9c-bac5-29da046833ea); larger iPads can view. Not tested.
- **Numbers:** [imports and edits `.xlsx`](https://support.apple.com/guide/numbers-iphone/tan753033f43/ios). Apple's pages I checked do not state a price. Not tested.

The formulas are ordinary ones (IF, INDEX, MATCH, AVERAGE and the like). Friday keeps the file on the Mac. If you edit a
copy elsewhere, Friday does not see those edits.

## ChatGPT / Codex: how feasible

| Part | Works with Codex? |
|---|---|
| Friday's tools (local MCP server) | **Yes.** Codex [runs local stdio MCP servers](https://learn.chatgpt.com/docs/extend/mcp). Config is in [`codex/`](codex/README.md) |
| Session instructions | **Yes**, as [`codex/AGENTS.md`](codex/AGENTS.md) |
| Glasses bridge | **No.** The fork pushes each phone message with a Claude Code channel notification. Codex's MCP docs describe no such push |

`codex mcp add` accepted Friday's server with Codex CLI 0.174.0. No signed-in Codex session was run.

**Making the glasses work:** Codex CLI 0.174.0 has `codex queue --thread ... --message ... --image ... --resume`, which
could replace the one notification call in the fork's `channel/server.ts`; the `reply` tool is ordinary MCP. This is my
reading of the command help, not a tested design. It is a new bridge, so it was **not built**. Unknowns: whether a
queued message starts a turn reliably, the delay, approvals without a keyboard, and testing on real glasses.
