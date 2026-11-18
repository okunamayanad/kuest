---
type: idea
status: proposed
tags: [tech-stack, kwin, quest, video]
---
# Tech stack

**Status:** proposed

## PC daemon
- **Rust.**
- **Video:** KWin's per-window capture (PipeWire, DMA-BUF when available) → **GStreamer** → hardware encoder (VAAPI/NVENC).
- **Codec:** AV1 if the GPU can encode it (RTX 40+, RX 7000+, Intel Arc), otherwise HEVC. The Quest 3 decodes both in hardware.
- **Window control:** a small **KWin JS script** (move, resize, minimize, focus, new-window events).
  - KWin scripts can't *receive* D-Bus calls, only make them.
  - **So the script long-polls our daemon** for its next command, using `callDBus`.
- **Input:** EIS (`/org/kde/KWin/EIS/RemoteDesktop`) or `org_kde_kwin_fake_input`.
- **Audio:** PipeWire → Opus, one stream for everything.
- **App list:** read `.desktop` files for the dock.

## Quest app
- **Kotlin.**
- **Dock:** one Activity using Jetpack Compose.
- **Window slots:** 11 identical Activities, opened as separate panels with `FLAG_ACTIVITY_LAUNCH_ADJACENT | NEW_TASK | MULTIPLE_TASK`.
- **Video:** MediaCodec decode → our own OpenGL ES drawing, so we can draw sharp text tiles on top.
- **Shared Rust library**, also used by the PC: holds the protocol and networking.

## Connection
- **QUIC** (the Rust crate `quinn`) over Wi‑Fi.
  - One stream per video frame, so stale frames get cancelled.
  - A reliable stream for input, clipboard and control.
- **Discovery:** mDNS, then pair once with a code.
- **Not doing USB for now:** adb port forwarding is TCP only, and QUIC needs UDP.

## Keeping the window counts in sync
We track our own count (default 11) and minimize *before* Horizon's limit, so the user doesn't see Meta's "12 is the max" notification. If Horizon still refuses a window (because other apps use slots), we minimize the window used longest ago and retry.
