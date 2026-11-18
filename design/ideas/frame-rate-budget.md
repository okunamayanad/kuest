---
type: idea
status: proposed
tags: [performance, kwin, capture, video]
---
# Frame-rate budget

**Status:** proposed

## Problem
In the [zero-copy test](../research/2026-11-13-zero-copy-kwin-nvenc.md), 11 windows all animating at 60 fps dropped to ~29 fps because **KWin ran out of CPU** (about one core). The GPU and encoder were mostly idle. Typical loads (a few animating windows) were fine.

## Ideas
- **Full rate only for windows that need it.** The window you're looking at or using gets 60 fps (or more); others are capped, e.g. 15–30 fps.
  - Horizon tells the app which panel has focus. Lowering the rate of a capture is cheap.
- **Stop streaming minimized windows entirely.** This is already planned.
- **Find out what in KWin costs the most** (compositing the virtual outputs vs. the capture passes). If it's output compositing, Option A could be a fallback for heavy loads.

## Open
- Is 11 × 60 fps a real use case? Probably rare: videos and games, not desktop apps.
