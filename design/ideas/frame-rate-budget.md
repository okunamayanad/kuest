---
type: idea
status: proposed
tags: [performance, kwin, capture, video]
---
# Frame-rate budget

**Status:** proposed

## Problem
The [first stress test](../research/2026-11-13-zero-copy-kwin-nvenc.md) saw about 29 fps on one run with 11 active sources. It measured aggregate KWin CPU. A [follow-up](../research/2026-11-18-capture-fps.md) observed busy PipeWire buffers and demonstrated 11 × 59.9 decoded fps with experimental capture settings. Whether a budget offers a benefit on a real headset remains open.

## Ideas
- **Full rate only for windows that need it.** The window you're looking at or using gets 60 fps (or more); others are capped, e.g. 15–30 fps.
  - Horizon tells the app which panel has focus. Lowering the rate of a capture is cheap.
- **Stop streaming minimized windows entirely.** This is already planned.
- **Find out what in KWin costs the most** (compositing the virtual outputs vs. the capture passes). If it's output compositing, Option A could be a fallback for heavy loads.

## Open
- Is 11 × 60 fps a real use case? Probably rare: videos and games, not desktop apps.
