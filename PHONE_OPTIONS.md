# Keeping the phone app alive without paying Apple

A free Apple ID build stops opening after 7 days. Nothing below has been tried here; the SideStore and AltStore notes
come from a web search on Dec 31, 2026 that mostly found blogs, so check the projects' own pages first.

| Option | How it refreshes | Catch |
|---|---|---|
| `tools/resign_phone_app.sh --every 6` (what Loupe ships) | The Mac rebuilds and reinstalls with Xcode | Mac on, iPhone reachable and unlocked |
| AltStore | AltServer on a computer, same Wi-Fi | Third-party software gets your Apple ID sign-in |
| SideStore | On the phone itself after one-time setup, through a local VPN profile | Same trust issue; more setup; 3-app limit still applies |

Recommendation: stay with the Xcode script. It adds no third party to your Apple ID.

## Later options

- **Android:** Meta's glasses toolkit also has an Android version, and a sideloaded APK doesn't expire. It needs an
  Android port of the VisionClaude app, which this project has not looked at.
- **No custom app** (Meta AI imports photos, iCloud syncs them, Loupe watches a folder): **not tested and not built**,
  so no claim that it works or how slow it is.

Sources: https://github.com/SideStore/SideStore , https://livecontainer.github.io/docs/guides/refresh-verification ,
https://sourceforge.net/projects/altstore.mirror/
