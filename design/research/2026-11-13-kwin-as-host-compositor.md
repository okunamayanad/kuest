---
type: research
date: 2026-11-13
tags: [kwin, capture, input, window-management]
evidence: [confirmed, unknown]
---
# KWin as the host compositor

**Date:** 2026-11-13. Source snapshots are from 2026-11-12 (KWin `ad9ba77`). CONFIRMED = from source or docs, not runtime-tested.

## Per-window capture (`zkde_screencast_unstable_v1.stream_window`)
- **PipeWire stream**, DMA-BUF when supported, with a MemFd fallback. Needs OpenGL compositing. [screencastmanager.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/plugins/screencast/screencastmanager.cpp#L64-L89), [screencaststream.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/plugins/screencast/screencaststream.cpp#L150-L196)
- The KDE portal's window capture uses the same call. The **picker popup is portal UI only.** [portal](https://github.com/KDE/xdg-desktop-portal-kde/blob/12b3816/src/screencasting.cpp#L159-L169)
- **Includes popup menus** (recursively). **Excludes transient dialogs.** Subsurfaces are included. [windowscreencastsource.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/plugins/screencast/windowscreencastsource.cpp#L28-L150)
- Cursor modes: hidden, embedded or metadata.
- **Keeps capturing when the window is covered, minimized, on another virtual desktop or on a virtual output.** Frames are sent only when the window changes (damage-driven). [window.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/window.cpp#L4397-L4435)
- **The stream resizes with the window**; popups can enlarge the bounds. [L92-L104](https://github.com/KDE/kwin/blob/ad9ba77/src/plugins/screencast/windowscreencastsource.cpp#L92-L104)
- **Access:** 6.7 checks `X-KDE-Wayland-Interfaces` in the `.desktop` file. **6.8+ allows any unsandboxed client and denies sandboxed ones.** This covers screencast, fake-input and plasma-window-management. [current filter](https://github.com/KDE/kwin/blob/ad9ba77/src/wayland_server.cpp#L132-L174)

## Virtual outputs
- `stream_virtual_output(_with_description)`: name, size, scale and cursor mode. **No limit on how many.** [protocol](https://github.com/KDE/plasma-wayland-protocols/blob/1db0744/src/protocols/zkde-screencast-unstable-v1.xml#L43-L88), [drm_backend.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/backends/drm/drm_backend.cpp#L348-L367)
- **Removed when our stream ends.** Not persistent.
- **They act like normal desktop outputs.** Windows can be sent to them, and Plasma may add a wallpaper or panels. **No "capture-only" flag.** [drm_virtual_output.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/backends/drm/drm_virtual_output.cpp#L25-L48), [shellcorona.cpp](https://github.com/KDE/plasma-workspace/blob/b52d0e1/shell/shellcorona.cpp#L1477-L1528)
- **UNKNOWN:** maximum size, how they appear in display settings, and whether they can be resized.

## Input
- **fake-input:** relative and absolute pointer, buttons, axis scroll (**no value120**), touch, keycodes and keysyms (v6). `authenticate` doesn't prompt. [fakeinputbackend.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/backends/fakeinput/fakeinputbackend.cpp#L130-L220)
- **EIS (Plasma 6.1+):** relative and absolute pointer, buttons, smooth + value120 scroll, keyboard with an XKB keymap that follows layout changes, and touch. KWin exposes `/org/kde/KWin/EIS/RemoteDesktop` on D-Bus, which KRdp uses. [eisbackend.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/plugins/eis/eisbackend.cpp#L87-L245)
- **Absolute coordinates are per output**, including virtual outputs.
- **No way to target a specific window.** Input follows normal stacking and hit-testing. [input.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/input.cpp#L3459-L3520)
- **UNKNOWN:** whether calling the EIS D-Bus endpoint directly shows a prompt.

## Window control (KWin JS)
- `workspace.windowList()`, `stackingOrder`, `screens`, writable `activeWindow`, `windowAdded`, `sendClientToScreen(window, output)`. [API docs](https://develop.kde.org/docs/plasma/kwin/api/)
- Window properties: writable `frameGeometry`, `minimized`, `keepAbove`; `frameGeometryChanged`; `closeWindow()`. `output` and `active` are read-only.
- Scripts are loaded and unloaded through D-Bus `/Scripting`. Scripts can `callDBus` out, but **can't export D-Bus methods.**
- Window rules can force a screen, but only by **index**.

## Identity
- **`Window.internalId` (UUID) is the same ID `stream_window` takes.** It is new for every window instance. [window.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/window.cpp#L54-L61), [screencastmanager.cpp](https://github.com/KDE/kwin/blob/ad9ba77/src/plugins/screencast/screencastmanager.cpp#L75-L85)
- `org_kde_plasma_window_management` exposes UUIDs too. KWin doesn't implement `ext-foreign-toplevel-list`.

## Prior art
- **KRdp:** screencast + virtual monitors + EIS, but whole outputs, not per-window. [session](https://github.com/KDE/krdp/blob/8d8e084/src/PlasmaScreencastV1Session.cpp#L79-L122)
- **KRfb:** portal monitor capture + virtual monitor.
- **kwin-effect-xrdesktop:** historical X11 KWin VR mirroring.
- No current upstream KWin XR effort found.

## Stability
- The screencast and fake-input XML files say they are **internal details**, regular clients must not use them, and they **can break without a version bump.** [screencast](https://github.com/KDE/plasma-wayland-protocols/blob/1db0744/src/protocols/zkde-screencast-unstable-v1.xml#L9-L15)
- The access policy changed between 6.7 and 6.8.
- C++ KWin effects/plugins: **no ABI stability.** They must be rebuilt for each KWin version. [effect.h](https://github.com/KDE/kwin/blob/ad9ba77/src/effect/effect.h#L1145-L1148)
