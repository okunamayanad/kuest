---
type: research
date: 2026-11-13
tags: [quest, input, cursor]
evidence: [reported, tested, unknown]
---
# Quest 3 input in a 2D panel (interactive test)

**Date:** 2026-11-13. The probe app (`dev.kuest.probe`) logged every MotionEvent and KeyEvent in its Control window while the user operated it in the headset. Raw events: [experiments/2026-11-13-quest-input/input-events.log](experiments/2026-11-13-quest-input/input-events.log). Device: Logitech **MX Master 4** over Bluetooth.

## Mouse: it arrives as a real mouse ✅
| What the user did | What the app got | Tag |
|---|---|---|
| Hover | `ACTION_HOVER_ENTER/MOVE/EXIT`, `SOURCE_MOUSE`, `TOOL_TYPE_MOUSE` (3), device "MX Master 4 Mouse", absolute panel x/y | TESTED |
| Left click | `BUTTON_PRESS/RELEASE` with actionButton 1 (PRIMARY), plus touch-style `ACTION_DOWN/MOVE/UP` with buttonState 1 | TESTED |
| Right click | actionButton 2 (SECONDARY) | TESTED |
| Middle click | actionButton 4 (TERTIARY) | TESTED |
| Drag with a button held | `ACTION_MOVE` with buttonState set | TESTED |
| Vertical scroll | `ACTION_SCROLL` with `AXIS_VSCROLL` | TESTED |
| Horizontal scroll (thumb wheel) | `ACTION_SCROLL` with `AXIS_HSCROLL` | TESTED |
| Side buttons | **Both** `buttonState` 8 / 16 (BACK / FORWARD) on hover events, **and** key events `KEYCODE_BACK` (4) / `KEYCODE_FORWARD` (125) from the same mouse | TESTED |
| Extra MX buttons (gesture/thumb button, top button) | **No new events.** Only BACK/FORWARD appeared again | TESTED |

- **Side buttons arrive twice** (as button state and as BACK/FORWARD keys). kuest must handle them once. It must also make sure Android's `KEYCODE_BACK` doesn't close or go back in our own Activity.
- **UNKNOWN:** whether the side buttons also triggered Horizon UI (a Moonlight bug report says they can). The user didn't mention it.
- **UNKNOWN:** whether the gesture/top buttons do anything at the OS level. Logitech's extra buttons usually need Logitech's own software, which doesn't run on the Quest.
- No relative motion values were logged (`AXIS_RELATIVE_X/Y` = 0). That's expected without pointer capture.

## Hand tracking and controllers
- **REPORTED (by the user):** they saw a **different source** for the hand-tracking ray than for the mouse. The first adb snapshot was taken after the helper had cleared logcat, so those events were lost.
- **UNKNOWN:** the second capture contains **no** hand-tracking or controller events at all, only mouse events. Possible causes: hand input went to a different window, or the user only used the mouse this time. **Needs a retest.**

## Not tested yet
- Whether the **cursor changes shape** with `PointerIcon` (the "Set pointer icon" toggle).
- Pointer capture (relative mouse).
- Bluetooth keyboard.
