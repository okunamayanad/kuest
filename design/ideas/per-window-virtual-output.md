# One virtual screen per window

**Status:** open, needs research in KWin's code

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
  - **Next time, run it in a nested KWin** (which supports virtual outputs), not the live session.

## To check
- Does Plasma put a wallpaper or a **panel (taskbar)** on each virtual screen? Research says virtual outputs are normal desktop outputs, so it probably tries.
- Can a virtual screen be **resized**, or must we recreate it when the user resizes the Quest window?
- Do **11+ virtual screens** cause problems (performance, display settings clutter)?
- **Windows getting lost on a virtual screen.** Virtual screens are normal outputs, so dragging a window or the cursor past a monitor edge, or a "move to next screen" shortcut, could send it somewhere invisible. Planned defences:
  1. Virtual screens **only exist while the headset is on.** When it's off they're removed and windows go back to the monitors.
  2. Place them **far away from the real monitors with a gap**, so no monitor edge touches them. Test whether KWin then stops the cursor and dragged windows from crossing.
  3. The KWin script **snaps any kuest window back** to its own screen if it leaves, and keeps other windows off kuest screens.
- Virtual screens disappear when our daemon exits. KWin then moves the windows to the real monitors, which is an acceptable failure mode.
