---
type: research
date: 2026-11-13
tags: [kwin, capture, video, performance]
evidence: [tested, unknown]
---
# Zero-copy KWin capture → NVENC (live)

**Date:** 2026-11-13. KDE Plasma/KWin 6.8.2 Wayland, NVIDIA RTX 4080 (driver 620.70.06), DP-1 1920×1080@144. Live session, unlocked. One KWin virtual output per window (1280×800), each window captured with `stream_window`. Files and rerun steps: [experiments/2026-11-13-zero-copy-nvenc](experiments/2026-11-13-zero-copy-nvenc/README.md).

## Summary
- **TESTED: frames can stay on the GPU.** `pipewiresrc` (DMA-BUF, AR24) → `glupload` → `glcolorconvert` → `nvh264enc` works.
- **TESTED: one window sustains ~59.9 fps.**
- **TESTED: 11 windows with a typical load (3 animating + 8 terminals) mostly hold 60 fps.**
- **TESTED: 11 windows all animating at 60 fps do *not* hold.** Per-window means ranged from 6.2 to 33.1 fps in the first run and 28.9 to 29.4 fps in the second. Aggregate KWin CPU was ~93–103% of one core.
- **TESTED: no KWin crash.** Configs were restored byte-for-byte, and only DP-1 remains.

## Earlier problems, explained
- **TESTED:** The earlier `target not found` errors came from passing the client's **slot number** instead of the **PipeWire node ID** to `pipewiresrc path=`. With the right node ID, DMA-BUF works.
- **TESTED:** The earlier 12–20 fps came from the system-memory consumer path, not from KWin.
- **UNKNOWN:** The exact cause of the 2-frame stall in the nested KWin run. It didn't happen live.

## Paths tried
| Path | Result |
|---|---|
| DMA-BUF → `glupload` → `glcolorconvert` → `nvh264enc` | **TESTED: works**, ~60 fps for one window |
| DMA-BUF → `cudaupload` → `nvh264enc` | **TESTED: fails.** `cudaupload` doesn't accept KWin's DMA-BUF caps |
| Custom EGL → CUDA import | Not attempted |
| System memory → NV12 on the CPU → `nvh264enc` | Works, but slow (earlier run: 12–20 fps) |

## Results (11 windows, GL path, H.264, 60 s after a 10 s warm-up)
| Load / run | GPU % | NVENC % | Power W | KWin CPU % | KWin RSS MiB | Consumer CPU % | Delivered fps |
|---|---:|---:|---:|---:|---:|---:|---|
| Typical / 1 | 25.2 | 6.0 | 52.0 | 57.1 | 555 | 41.1 | animated 59.8 (min 52); terminals ~1 |
| Typical / 2 | 22.2 | 4.4 | 50.2 | 54.3 | 562 | 33.1 | two animated 59.2–59.6; **one animated 11.9**; terminals ~1 |
| All animated / 1 | 35.1 | 8.7 | 62.6 | 103.1 | 576 | 85.9 | 6.2–33.1 |
| All animated / 2 | 35.3 | 10.4 | 55.6 | 92.9 | 585 | 76.5 | 28.9–29.4 |

- The terminals update once a second, so ~1 fps is correct (capture is damage-driven).
- **UNKNOWN:** why one animated stream got only 11.9 fps in Typical/2.
- "Consumer CPU" is the Python/GStreamer test consumers (one process per stream). A real kuest daemon would differ.
- HEVC and AV1 were not tested.

## Where the limit is
- **TESTED:** In the all-animated case, KWin's CPU reaches ~one full core while GPU (35%) and NVENC (10%) have plenty of headroom. The sampler summed CPU across KWin threads. **UNKNOWN:** the cause in these archived runs. The [instrumented follow-up](2026-11-18-capture-fps.md) found a PipeWire buffer-availability problem in a reproduction.
- **UNKNOWN:** which part of KWin costs the most: compositing 11 virtual outputs, the 11 window-capture passes, or handling 11 × 60 client commits. A one-shared-output (Option A) run with the GL path was not done, so we can't say whether Option B makes this limit worse.

## Restore
- **TESTED:** All test apps and clients were closed, and the configs were restored byte-for-byte (sha256 files in the experiment dir). Final `kscreen-doctor -o` showed only DP-1 1920×1080 at 0,0, 144 Hz.
- **TESTED (by the user, during this run):** the mouse could move off DP-1's right edge onto the adjacent virtual outputs.
