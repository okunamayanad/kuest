---
type: research
date: 2026-11-13
tags: [prior-art, capture, video, text]
evidence: [confirmed, reported, unknown]
---
# Linux per-window streaming: prior art and building blocks

**Date:** 2026-11-13. Tags: CONFIRMED (docs/code), REPORTED (community), UNKNOWN.

## Prior art
| Project | Findings |
|---|---|
| **xpra** | **CONFIRMED:** Seamless mode forwards single windows. Its Wayland server backend is **experimental** (`--backend=wayland`). Adaptive image and video encoding (H.264/HEVC/VP8/VP9/AV1, NVENC). The Android Kotlin client shows one window fullscreen, with no video decode. [Seamless](https://xpra-org.github.io/xpra/Usage/Seamless.html), [Encodings](https://xpra-org.github.io/xpra/Usage/Encodings.html), [kotlin-xpra](https://github.com/Xpra-org/kotlin-xpra) |
| **waypipe** | **CONFIRMED:** Proxies the Wayland protocol, like `ssh -X`. Optional video compression of DMA-BUFs (H.264/VP9/AV1). [man](https://man.archlinux.org/man/waypipe.1.en) |
| **wprs** | **CONFIRMED:** Rootless remote Wayland with lossless SIMD + Zstd compression and reconnect support. [repo](https://github.com/wayland-transpositor/wprs) |
| **FreeRDP RAIL** | **CONFIRMED:** RemoteApp client plus a RAIL server API (a library, not a full server). [wiki](https://github.com/FreeRDP/FreeRDP/wiki/RemoteApp) |
| **WSLg Weston** | **CONFIRMED:** Microsoft's Weston fork has RAIL/VAIL server support. [wslg](https://github.com/microsoft/wslg#weston) |
| GNOME Remote Desktop / KRdp | Whole-desktop sharing. No RemoteApp mode found. |
| Sunshine / Moonlight | Display-based, not per-window. [config](https://docs.lizardbyte.dev/projects/sunshine/latest/md_docs_2configuration.html) |
| **Ethereal Planes** | **REPORTED:** Windows/macOS windows as separate Quest panels. [site](https://ethereal.glass/features/per-window-streaming) |
| **MetaShare** | **CONFIRMED:** Mirrors a whole Linux Wayland desktop into a Horizon window. Not per-window. [repo](https://github.com/makemake-kbo/metashare) |

## VR Wayland compositors (all render on the PC)
- **Stardust XR:** active as of Nov 2026. Quest 3 works through WiVRn streaming. [server](https://github.com/StardustXR/server)
- **WayVR** (formerly WlxOverlay-S): OpenXR/OpenVR overlay, v26.8.0. [repo](https://github.com/wayvr-org/wayvr)
- **Simula:** Godot-based, Monado. [repo](https://github.com/SimulaVR/Simula)
- **xrdesktop / wxrd:** wlroots based, last commit Jan 2026. [wxrd](https://www.collabora.com/news-and-blog/news-and-events/wxrd-a-standalone-wayland-compositor-for-xrdesktop.html)
- **None of them exports windows as native Horizon panels.**

## Compositor building blocks
- **Smithay:** used by niri and COSMIC. Has offscreen rendering and can render into DMA-BUFs. [smithay](https://github.com/Smithay/smithay)
- **wlroots:** headless backend and render passes. [headless](https://wlroots.pages.freedesktop.org/wlroots/wlr/backend/headless.h.html)
- **gst-wayland-display:** a Smithay compositor packaged as a GStreamer source. [repo](https://github.com/games-on-whales/gst-wayland-display)
- **Zero-copy is not automatic:** DMA-BUF formats and modifiers, sync and colour conversion all need negotiating. [GStreamer DMA-BUF](https://gstreamer.freedesktop.org/documentation/additional/design/dmabuf.html)

## Per-toplevel capture protocol support (`ext-image-copy-capture` + toplevel source)
| Compositor | Status |
|---|---|
| Sway / wlroots | Window capture in **1.12 / 0.20** (2026-05-25). [1.12](https://github.com/swaywm/sway/releases/tag/1.12) |
| Hyprland | In 0.57.2. [PR](https://github.com/hyprwm/Hyprland/pull/11709) |
| niri | On main (Nov 2026), not in release 26.04 |
| KWin | Doesn't support the ext protocol, but has its **own per-window screencast** (see the [KWin research](2026-11-13-kwin-as-host-compositor.md)) |
| Mutter | No ext support. Has `RecordWindow` over D-Bus |

## Text quality
- **CONFIRMED:** 4:2:0 blurs coloured text; 4:4:4 keeps it sharp. [Parsec](https://support.parsec.app/hc/en-us/articles/32381568346644-Hardware-and-Software-Compatibility)
- **CONFIRMED:** NVENC does H.264 and HEVC 4:4:4. **AV1 is 4:2:0 only.** [NVENC 13.1](https://docs.nvidia.com/video-technologies/video-codec-sdk/13.1/nvenc-application-note/index.html)
- **CONFIRMED:** Intel Arc does HEVC 4:4:4. AMD support is unclear.
- **xpra:** video, then **lossless refresh once a region stops changing.**
- **RDP AVC444:** rebuilds 4:4:4 from 4:2:0-compatible streams. [spec](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-rdpegfx/844018a5-d717-4bc9-bddb-8b4d6be5dd3f)
- **Sunshine:** YUV444 on Windows (Jan 2025); Linux NVIDIA support merged 2026-06-16.

## Popups
- `xdg_popup` is a separate surface and can extend past its parent. [xdg-shell](https://wayland.app/protocols/xdg-shell#xdg_popup)
- xpra's Wayland server treats popups as separate windows. [popup.pyx](https://github.com/Xpra-org/xpra/blob/master/xpra/wayland/server/popup.pyx)
