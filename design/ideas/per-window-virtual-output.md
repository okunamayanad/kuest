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

## To check
- Does Plasma put a wallpaper or a **panel (taskbar)** on each virtual screen? Research says virtual outputs are normal desktop outputs, so it probably tries.
- Can a virtual screen be **resized**, or must we recreate it when the user resizes the Quest window?
- Do **11+ virtual screens** cause problems (performance, display settings clutter)?
- Virtual screens disappear when our daemon exits. KWin then moves the windows to the real monitors, which is an acceptable failure mode.
