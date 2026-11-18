---
type: research
date: 2026-11-13
tags: [cursor, kwin, window-management]
evidence: [tested]
---
# Can the cursor reach far-away virtual outputs?

**Date:** 2026-11-13. KWin 6.8.2, live session, DP-1 1920×1080 at 0,0. Files: [experiments/2026-11-13-cursor-gap](experiments/2026-11-13-cursor-gap/).

## Setup
Three 1280×800 virtual outputs were created with `stream_virtual_output`, then moved with `kscreen-doctor` to:
- `10000,0`: to the right, with an 8080 px gap
- `0,10000`: below, with an 8920 px gap
- `10000,10000`: diagonal

A KWin script logged any `workspace.cursorPos` outside DP-1 ([watch.js](experiments/2026-11-13-cursor-gap/watch.js)).

## Results
- **TESTED:** KWin kept the gap positions; it didn't move the outputs back next to DP-1.
- **TESTED (by the user):** they pushed the mouse against every edge and corner of DP-1, flung it fast, and dragged windows off the edges. **The cursor never left the monitor.**
- **TESTED:** The KWin log recorded **zero** cursor positions outside DP-1.
- **Compare:** with KWin's default **adjacent** placement (an earlier test that day), the user's cursor **did** move onto a virtual output.

## Not tested
- Keyboard shortcuts that move a window to another screen (e.g. Meta+Shift+arrow). These would likely still reach the virtual outputs.
- Where windows go when their virtual output is removed.

## Side notes
- KWin also wrote per-output **tiling** entries to `~/.config/kwinrc` (`[Tiling][…][<output uuid>]`). That's one more file kuest must clean up, besides `kwinoutputconfig.json` and Plasma's appletsrc.
- **Restore:** configs restored byte-for-byte. Plasmashell had been left running outside its systemd unit by an earlier test. It was stopped and restarted through `plasma-plasmashell.service`.
