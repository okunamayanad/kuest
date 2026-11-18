---
type: idea
status: decided
decided: 2026-11-13
tags: [kwin, window-management, input, performance]
---
# One virtual screen per window

**Status:** decided (Option B) on 2026-11-13. See [design.md](../design.md).

## The problem
KWin's input (EIS / fake-input) **can't target a specific window.** Clicks land on whatever window is on top at that spot. Quest windows therefore must never overlap on the PC side.

## Option A: one shared hidden virtual screen
Park all Quest windows side by side on one big virtual screen.
- Simple.
- Menus can still spill past a window's edge. They're still captured (KWin includes popups), but the capture's size changes.
- Every window shares one scale, so there's no per-window sharpness.

## Option B: one virtual screen per window ⭐
Each Quest window gets its own virtual screen, sized exactly to that window.
- **Menus stay inside:** KWin keeps menus within screen edges, and the screen *is* the window.
- **Per-window sharpness:** each screen has its own scale.
- **Input is trivial:** one window per screen, so nothing ever overlaps.

## What we know now (2026-11-13)
- **From the code** ([review](../research/2026-11-13-kwin-virtual-outputs-code-review.md)):
  - Idle virtual outputs only redraw on change.
  - Window capture is a separate pass in both options.
  - Adding, removing or resizing an output rebuilds the whole workspace, so **outputs must be created rarely, never per frame.**
  - Plasma adds a wallpaper view per output but no panels.
  - New outputs are placed adjacent, to the right.
- **Live test** ([report](../research/2026-11-13-kwin-virtual-output-performance.md)): **failed.** A bug in our test script crashed KWin. The A vs. B cost is **still unmeasured.**
  - **Lesson:** `workspace.screens` names virtual outputs `Virtual-<name>`, and passing an invalid output to `sendClientToScreen` crashes KWin. Always validate it.
  - A nested KWin **doesn't work** for this: virtual outputs never show up in `workspace.screens` ([report](../research/2026-11-13-kwin-virtual-output-performance-nested.md)).
- **Live test, run 2** ([report](../research/2026-11-13-kwin-virtual-output-performance-live.md)): no crash.
  - **B costs only a little more than A:** KWin CPU 58% → 64%, GPU 34% → 29%, power 42 → 45 W, NVENC about the same.
  - **Adding or removing an output takes ~13–16 ms**, which is fine for occasional use.
  - **A gap between outputs is kept** (an output at 10000,0 stayed there). Whether the cursor can cross is still unknown.
  - **Plasma adds a desktop containment per output** to `plasma-org.kde.plasma.desktop-appletsrc`. kuest must clean these up, or they pile up.
  - ⚠️ **Capture only reached 12–20 fps** with the test's system-memory consumer, and the DMA-BUF path stalled. That's a test-harness limit, not a verdict on A or B, but **kuest needs a working zero-copy DMA-BUF → NVENC path.** That's the next thing to prove.

## To check
- Does Plasma put a wallpaper or a **panel (taskbar)** on each virtual screen? Research says virtual outputs are normal desktop outputs, so it probably tries.
- Can a virtual screen be **resized**, or must we recreate it when the user resizes the Quest window?
- Do **11+ virtual screens** cause problems (performance, display settings clutter)?
- **Windows getting lost on a virtual screen.** Virtual screens are normal outputs, so dragging a window or the cursor past a monitor edge, or a "move to next screen" shortcut, could send it somewhere invisible. Planned defences:
  1. Virtual screens **only exist while the headset is on.** When it's off they're removed and windows go back to the monitors.
  2. Place them **far away from the real monitors with a gap**, so no monitor edge touches them. Test whether KWin then stops the cursor and dragged windows from crossing.
  3. The KWin script **snaps any kuest window back** to its own screen if it leaves, and keeps other windows off kuest screens.
- Virtual screens disappear when our daemon exits. KWin then moves the windows to the real monitors, which is an acceptable failure mode.
