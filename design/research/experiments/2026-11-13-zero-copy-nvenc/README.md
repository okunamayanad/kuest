---
type: experiment
date: 2026-11-13
tags: [kwin, capture, video, performance]
---
# Zero-copy KWin per-window capture to NVENC (live)

Live session: KDE Plasma/KWin 6.8.2 Wayland (`wayland-1`), NVIDIA RTX 4080, driver 620.70.06, DP-1 1920x1080@144. No commit or push.

## Re-run

1. Confirm `WAYLAND_DISPLAY=wayland-1` and `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus`.
2. Build/use `client` from `2026-11-13-kwin-virtual-outputs-live2` (the copied binary is ignored).
3. Start one `videotestsrc ... 1280x800 ... waylandsink`, obtain its KWin internal UUID with `live_run.snapshot_js`, then send `window <slot> <uuid>` to `client`.
4. Use the returned `created <slot> <pipewire-node-id>` value as `pipewiresrc path`; do not use the client slot number.
5. `consumer.py <node-id> dma` runs the tested path: PipeWire DMA-BUF → `glupload` → `glcolorconvert` → `nvh264enc`.
6. `run_11.py` reproduces the two 11-window loads (60 samples after 10 s warm-up, two repeats each). It creates one exact-name `Virtual-*` output per window and uses only spawned PIDs.

The scripts assume the live session and include cleanup. Do not run them while another live experiment owns virtual outputs.
