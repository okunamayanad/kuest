---
type: research
date: "2026-12-29"
tags: [quest, input, cursor]
evidence: [reported, tested, confirmed, unknown]
---
# Native cursor, touch and mouse side buttons

**Date:** 2026-12-29

## Findings

- **REPORTED:** Baran tested the original probe on Quest 3 with his Bluetooth mouse: text, hand/pointer and default cursor appeared; other system icons appeared to fall back to default. The cycle ran only while moving because the probe changes icons in HOVER_MOVE. Source: [probe source](../../probe/quest-probe/app/src/main/java/dev/kuest/probe/InputLogger.java), Baran's 18:36 report.
- **TESTED:** A debug probe with a 48x48 magenta circle/cyan cross and centered hotspot was built and installed on real Quest 3. Baran visually confirmed the bitmap at 18:41. [PointerIcon.create](https://developer.android.com/reference/android/view/PointerIcon). Real PC bitmap transport, animated cursors and bitmap limits remain **UNKNOWN**.
- **TESTED:** Real probe logcat during Baran's side-button test showed alternating press/release Android KeyEvents 4 (BACK) and 125 (FORWARD), SOURCE_MOUSE, MX Master 4 Mouse. Source: real Quest log at 18:41:48–50, [Android KeyEvent](https://developer.android.com/reference/android/view/KeyEvent).
- **CONFIRMED:** [StreamActivity](../../app/app/src/main/java/dev/kuest/StreamActivity.java) maps only primary/secondary/tertiary pointer buttons; [host input](../../host/outputs.py) allows only Linux buttons 272–274. Explicit source-aware side-button forwarding is needed; Chrome validation pending.
- **CONFIRMED:** KWin fake input bindings expose touch_down, touch_motion, touch_up, touch_cancel and touch_frame; [host input](../../host/input.c) does not dispatch them. [Android MotionEvent](https://developer.android.com/reference/android/view/MotionEvent) exposes tool type and pointer IDs. Real Quest hand tracking was **TESTED** at 18:45: dispatchTouchEvent delivered ACTION_DOWN, ACTION_MOVE and ACTION_UP as SOURCE_TOUCHSCREEN, TOOL_TYPE_FINGER (1); the buttonState varied, so classify by source/tool, not button mask. Hover arrives separately through dispatchGenericMotionEvent. End-to-end Linux touch gestures remain **UNKNOWN**.
- **CONFIRMED:** Capture supports cursor metadata but current per-window capture requests hidden cursor. [PipeWire cursor metadata](https://pipewire.pages.freedesktop.org/pipewire/structspa__meta__cursor.html) carries position/bitmap/hotspot. Real PC cursor transport remains **UNKNOWN** until integrated and tested.

## Sources
- [Native Android cursor API](https://developer.android.com/reference/android/view/PointerIcon)
- [Android input API](https://developer.android.com/reference/android/view/MotionEvent)
- [Android key API](https://developer.android.com/reference/android/view/KeyEvent)
- [PipeWire cursor metadata](https://pipewire.pages.freedesktop.org/pipewire/structspa__meta__cursor.html)

## Global drag test

- **REPORTED:** Ordinary mouse drag in Kuest locks Horizon's native pointer to the source panel surface until release; the cursor does not re-target another panel. Baran reproduced this with Dolphin to Blender at 18:49.
- **TESTED:** Debug probe used View.startDragAndDrop with DRAG_FLAG_GLOBAL, a dummy plain-text ClipData payload and native DragShadowBuilder; Baran confirmed visually that the shadow followed the pointer across independent native panels and drop worked at 18:52. No real PC file was transferred. Source: [probe](../../probe/quest-probe/app/src/main/java/dev/kuest/probe/PanelActivity.java), [Android drag-and-drop](https://developer.android.com/develop/ui/views/touch-and-input/drag-drop/concepts).
- **CONFIRMED:** Installed KWin private headers expose SeatInterface::dragStarted, dragEnded, dragIcon and isDragPointer; DragAndDropIcon::surface/position and GraphicsBufferView allow an observer to inspect the supplied image when mappable. KWin effect API cursorImage() returns QImage+hotSpot. [Seat source](https://github.com/KDE/kwin/blob/master/src/wayland/seat.h). An observer loaded into KWin is required; actual loading and image capture remain untested.
- **DECISION (Baran):** both real hand touch and remote hand pinch should be sent to PC as touch; physical mouse stays mouse. Use native global drag feedback, not Layout SDK. Preserve KWin's underlying actual drag payload and lifecycle, without copying files to Quest.

## Live integration

- **TESTED:** Baran confirmed hand scrolling and Chrome side buttons in the new real Quest test build at 19:03.
- **TESTED:** Native KWin observer built against installed KWin 6.8.4 and loaded successfully in the session at 19:10. Baran confirmed Dolphin to Blender file drag/drop works at 19:12, also confirmed by host log showing drag 5 from slot 5 to slot 6.
- **REPORTED:** Text dragging has issues; exact failure not isolated.
- **TESTED:** D-Bus monitor shows distinct KWin cursor PNG hashes (three 32x32 shapes) and corresponding hotspots. **REPORTED:** headset only reliably changes hotspot; image sometimes seems to change, not verified. A custom-pointer reset across a frame is an experiment, not a verified fix.
- **CONFIRMED:** Exact installed Spectacle version 6.8.4 uses xdg_toplevel_tag region-editor for CaptureWindow, distinct from result windows; installed KWin Window exposes tag as Q_PROPERTY. [Spectacle source](https://github.com/KDE/spectacle/blob/v6.8.4/src/Gui/CaptureWindow.cpp). Host toggles existing virtual output capture while region editor is present; selection/result tests pass in mock harness. Real headset test pending.
- **TESTED:** Startup minimization mock test passes; real session log initially assigned only dock at 19:17 before next app was opened. User visual confirmation pending.
