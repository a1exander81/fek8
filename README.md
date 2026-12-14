# fek8

Face swap studio for your Mac. It swaps a face into photos and videos, live on your webcam, and keeps reusable face sets. Everything runs on this Mac: it listens only on 127.0.0.1, never opens a public link, and sends no analytics.

## Start

```bash
./fek8.sh setup   # first time: Python 3.11, ffmpeg, packages
./fek8.sh         # then open http://127.0.0.1:7880
```

## What's inside

- **Face Swap**: photos and videos, pick which faces to swap, trim clips, face enhancers, masking, and a before/after divider on every result.
- **Live Cam**: swap on your webcam, optionally into a virtual camera for other apps.
- **Face Sets**: build `.fsz` face sets from several photos of one person.
- **Extras**: video tools (cut, join, frames, re-encode).
- **Settings**: output formats, codec, threads, memory.

Swap models live in `models/` (about 5 GB). A missing model is downloaded once from the address in `fek8/core.py` (`MODEL_SOURCE`). Results land in `output/`.

## Look

`ui/theme/fek8.css` and `ui/theme/fek8.js`; the brand mark is in `ui/main.py` (`BRAND_MARK`) and `ui/theme/favicon.svg`.

## Licence

AGPL-3.0 (see `LICENSE`). Fine for use on your own Mac. If you ever let other people use fek8, or give it to them, the AGPL requires offering them its full source code.
