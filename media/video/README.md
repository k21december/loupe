# Loupe concept video

86 s, 1080x1350, 30 fps, built with Remotion. An animated concept: no screen recording, and every value and name in it
is an invented example.

    npm install
    npm run build      # -> out/loupe-concept.mp4 (needs Python 3 and ffmpeg)
    npm run studio     # scrub and edit

- `src/story.jsx`: hook, intro, getting started, safety, close. `src/usecases.jsx`: the use cases.
- `src/config.js`: `SHARPER_VISION = false` cuts the live-frame stacking from the camera shot.
- `tools/assets.py` copies the dashboard fonts (OFL) and synthesizes the grain and soundtrack. No downloaded audio or art.
- `src/ui.jsx` draws the dashboard like the real one (`friday/dashboard/static`). Change both together.
- `node tools/stills.mjs out/stills 24 31.5` renders single moments (seconds), to look at a change before a full render.
- `public/`, `out/` and `node_modules/` are ignored by git. Keep rendered video out of the repo.

Remotion is free for individuals and for-profit companies with up to 3 employees; check its license before anyone
else renders this: https://github.com/remotion-dev/remotion/blob/main/LICENSE.md

## Before posting

- "Open source ... Link in comments" is only true once the repo is public.
- `<repo-url>` in the film is a placeholder.
- The features shown have not been tried with real glasses or on a Mac. Keep the CONCEPT label.
