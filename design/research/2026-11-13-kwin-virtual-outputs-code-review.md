---
type: research
date: 2026-11-13
tags: [kwin, capture, performance, window-management]
evidence: [confirmed, unknown]
---
# KWin virtual outputs: source code review

**Date:** 2026-11-13. Reviewed KWin and plasma-workspace at **v6.8.2**, plasma-wayland-protocols **v1.23.0**. Source only, no runtime tests (for measurements see [the performance test](2026-11-13-kwin-virtual-output-performance.md)). CONFIRMED = from code.

## What matters for kuest
- **Idle virtual outputs are cheap.** They redraw only when something changes (60 Hz cap), not on a fixed timer.
- **Window capture is its own render pass anyway.** So "one output per window" doesn't add a capture pass compared with one shared output. The extra cost is one output composition and one Plasma desktop view per output.
- **Adding, removing or resizing an output is expensive.** Each one rebuilds the whole workspace and recreates the views of *every* output (O(windows × outputs)). Creating outputs constantly or resizing them every frame would cause hitches.
- **Virtual outputs are saved** into `~/.config/kwinoutputconfig.json` like real monitors.
- **Plasma gives every output a desktop view (wallpaper).** There's no way to opt out.
- **Nested KWin supports virtual outputs too**, which could help with agent testing.

## Details

### Rendering
- **CONFIRMED:** Each output has its own `RenderLoop`. Virtual outputs run at 60 Hz with a software vsync timer. [drm_virtual_output.cpp:23–72](https://github.com/KDE/kwin/blob/v6.8.2/src/backends/drm/drm_virtual_output.cpp#L23-L72)
- **CONFIRMED:** Redraws are triggered by damage (one-shot timers). Animations can ask for more frames. [outputlayer.cpp:75–108](https://github.com/KDE/kwin/blob/v6.8.2/src/core/outputlayer.cpp#L75-L108), [compositor.cpp:1057–1066](https://github.com/KDE/kwin/blob/v6.8.2/src/compositor.cpp#L1057-L1066)
- **CONFIRMED:** A **PipeWire-paused** output stream does no capture work, but the output itself stays alive. Only closing the Wayland stream object removes the output. [screencaststream.cpp:129–140](https://github.com/KDE/kwin/blob/v6.8.2/src/plugins/screencast/screencaststream.cpp#L129-L140), [outputscreencastsource.cpp:144–156](https://github.com/KDE/kwin/blob/v6.8.2/src/plugins/screencast/outputscreencastsource.cpp#L144-L156)
- **UNKNOWN:** Whether a stream with **no consumer** counts as paused.
- **CONFIRMED:** KWin hands over raw frames (DMA-BUF or MemFd). MemFd means a GPU readback. [screencaststream.cpp:626–644](https://github.com/KDE/kwin/blob/v6.8.2/src/plugins/screencast/screencaststream.cpp#L626-L644)

### Window capture + output
- **CONFIRMED:** `stream_window` renders the window and its popups into its own buffer. It does not reuse the output's frame. [windowscreencastsource.cpp:126–148](https://github.com/KDE/kwin/blob/v6.8.2/src/plugins/screencast/windowscreencastsource.cpp#L126-L148)
- **CONFIRMED:** The total work can be output composition + output capture (if streaming) + window capture. Direct scanout can skip compositing the output. [compositor.cpp:962–978](https://github.com/KDE/kwin/blob/v6.8.2/src/compositor.cpp#L962-L978)

### Hotplug and resize
- **CONFIRMED:** Adding or removing an output → `outputsQueried` → full workspace rebuild: layout, window positions, screen edges. [drm_backend.cpp:334–352](https://github.com/KDE/kwin/blob/v6.8.2/src/backends/drm/drm_backend.cpp#L334-L352), [workspace.cpp:2329–2391](https://github.com/KDE/kwin/blob/v6.8.2/src/workspace.cpp#L2329-L2391)
- **CONFIRMED:** `outputsChanged` recreates compositor views for **all outputs**, including the real monitor. [compositor.cpp:1069–1124](https://github.com/KDE/kwin/blob/v6.8.2/src/compositor.cpp#L1069-L1124)
- **CONFIRMED:** Virtual outputs **can be resized in place.** The resize follows the PipeWire stream size, but it still emits `outputsQueried`. [drm_virtual_output.cpp:151–167](https://github.com/KDE/kwin/blob/v6.8.2/src/backends/drm/drm_virtual_output.cpp#L151-L167), [screencaststream.cpp:238–245](https://github.com/KDE/kwin/blob/v6.8.2/src/plugins/screencast/screencaststream.cpp#L238-L245)
- **CONFIRMED:** When an output is removed, its windows go to the **nearest** remaining output, which isn't necessarily the real monitor. [window.cpp:4024–4046](https://github.com/KDE/kwin/blob/v6.8.2/src/window.cpp#L4024-L4046)

### Plasma and persistence
- **CONFIRMED:** Plasma ignores only outputs with empty names. Every other output gets a `DesktopView` (wallpaper QML). [screenpool.cpp:72–108](https://github.com/KDE/plasma-workspace/blob/v6.8.2/shell/screenpool.cpp#L72-L108), [shellcorona.cpp:1463–1505](https://github.com/KDE/plasma-workspace/blob/v6.8.2/shell/shellcorona.cpp#L1463-L1505)
- **CONFIRMED:** Panels are **not** automatically created on new outputs. Existing panels are reassigned by their screen assignment. [shellcorona.cpp:1428–1448](https://github.com/KDE/plasma-workspace/blob/v6.8.2/shell/shellcorona.cpp#L1428-L1448)
- **CONFIRMED:** Virtual outputs are stored in `~/.config/kwinoutputconfig.json`. [outputconfigurationstore.cpp:1753–1765](https://github.com/KDE/kwin/blob/v6.8.2/src/outputconfigurationstore.cpp#L1753-L1765)

### Placement
- **CONFIRMED:** Maximize uses the output's work area; fullscreen uses its full geometry. [window.cpp:3934–3995](https://github.com/KDE/kwin/blob/v6.8.2/src/window.cpp#L3934-L3995)
- **CONFIRMED:** New outputs are placed **to the right** of the existing ones, and positions are normalized so the layout starts at 0,0. That means **adjacent by default.** [outputconfigurationstore.cpp:646–783](https://github.com/KDE/kwin/blob/v6.8.2/src/outputconfigurationstore.cpp#L646-L783)

### Backends and limits
- **CONFIRMED:** `createVirtualOutput()` exists in the **DRM, nested Wayland and virtual** backends. [wayland_backend.cpp:622–634](https://github.com/KDE/kwin/blob/v6.8.2/src/backends/wayland/wayland_backend.cpp#L622-L634)
- **CONFIRMED:** No cap on the number of outputs. Streams negotiate sizes from 200×200 to 10000×10000. [screencaststream.cpp:764–773](https://github.com/KDE/kwin/blob/v6.8.2/src/plugins/screencast/screencaststream.cpp#L764-L773)
- **CONFIRMED:** The DRM backend uses the given size as pixels, while nested/virtual multiply it by scale. Virtual outputs have no hardware cursor layer.
