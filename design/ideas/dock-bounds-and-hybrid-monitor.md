---
type: idea
status: deferred
tags: [dock, cursor, monitor]
---
# Dock bounds and a potential hybrid virtual monitor

**Status:** deferred on 2026-12-28 until Baran makes a product decision.

## Problem
A Quest Bluetooth mouse controls Horizon's 3D cursor. When a transparent
dock covers an app behind it, the cursor jumps onto its invisible surface;
click-through alone would not solve the misleading cursor depth.

## Options
- Show the KDE wallpaper at very low opacity within the dock, so its
  footprint is predictable despite the cursor depth.
- Consider a native panel representing an entire virtual desktop/monitor,
  with individual KDE windows inside it; detach a specific application into
  its own native Horizon panel like detaching a browser tab. Potentially
  support multiple such monitors later.

## Open questions
No decision on either option, layout, or interaction has been made. This
changes the current per-window model and is outside the overnight work.
