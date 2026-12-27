---
type: research
status: partial
date: "2026-12-28"
tags: [kwin, plasma, dock, keyboard]
evidence: [confirmed, tested, unknown]
---
# Native KRunner and Alt+Tab in the dock

Baran wants the real KRunner descending from the dock top and native Alt+Tab switcher centered in the same dock panel, rather than building custom UI.

## Evidence
- **CONFIRMED:** KDE [KRunner positionOnScreen](https://github.com/KDE/plasma-workspace/blob/master/krunner/view.cpp) uses a top-anchored Wayland layer-shell surface (scope krunner), choosing the active output. KDE [LayerShellV1Window](https://github.com/KDE/kwin/blob/master/src/layershellv1window.cpp) explicitly disallows moving across screens. KWin scripting [activeScreen](https://develop.kde.org/docs/plasma/kwin/api/) is read-only.
- **CONFIRMED:** [SwitcherItem::screenGeometry](https://github.com/KDE/kwin/blob/master/src/tabbox/switcheritem.cpp) chooses primary or active output according to KDE settings. Installed thumbnail_grid QML uses Qt.ToolTip and Qt.X11BypassWindowManagerHint and centers its native dialog in that geometry. [InternalWindow::isMovableAcrossScreens](https://github.com/KDE/kwin/blob/master/src/internalwindow.cpp) rejects these popup/bypass cases. Current KDE setting LayoutName is thumbnail_grid. No supported target-output setter found for either stock UI. Changing global primary output or forcing pointer/active window risks altering normal workspace focus.
- **UNKNOWN:** Whether KWin stream_window can capture KRunner or the internal TabBox window directly; see [KWin API](https://develop.kde.org/docs/plasma/kwin/api/). A future isolated secondary capture with an Android overlay could preserve native rendered content, but requires proof of a stable, specific native popup identity and correct input routing. No custom compositor/launcher workaround implemented.
- **CONFIRMED:** Kuest's bundled KDE fake-input protocol exposes keyboard_key since version 4 (host/fake.h). This branch adds hardware keyboard forwarding for standard key scan codes if Horizon actually dispatches the event to a Kuest Activity. Android scanCode is device-specific; verify mapping on the target keyboard, and platform-reserved Alt+Tab may never reach Android Activity. No synthetic system power/sleep/media/back keys are forwarded. New keys are gated on the current assigned KDE focus or actual active dock popup, and releases clear session state.

## Result
KWin snapshot treats KRunner as a popup rather than a new independently assigned app. If KRunner really appears on dock output, existing dock region/video mechanism shows its native surface; KRunner on other outputs is not moved or forced. The new raw hardware key protocol forwards into the existing KWin fake-input path; duplicate down and stale generations are rejected. No proof yet that Quest delivers Alt+Tab or that KWin has the desired active output. Full guaranteed KRunner and Alt+Tab dock placement is unresolved.

## Lead live checks
- Test actual Quest physical keyboard in a focused Kuest window with simple typing in a harmless text editor, tabs, modifiers, escape. Verify no stuck modifiers when focus leaves and on disconnect. If Horizon consumes Alt+Tab, do not claim shortcut works from Quest.
- With native dock active, try Alt+Space on the physical PC and Quest keyboard. Inspect real dock visual to see KRunner; search an innocuous string, press Escape. Try again while another app is active; verify KRunner never becomes an independent slot. No steering is promised.
- On actual dock-active output and then an app-focused output, try stock KDE Alt+Tab with several test windows and observe where native UI appears. The branch changes no global KDE configuration or switcher implementation.
- No source-level or unit test proves layout on the real headset.
