---
type: research
date: 2026-11-13
tags: [kwin, performance, capture, window-management]
evidence: [tested, unknown]
---
# KWin virtual-output performance — live run 2

**TESTED:** CachyOS, KDE Plasma/KWin 6.8.2, Wayland `wayland-1`, NVIDIA RTX 4080. The session was unlocked (`GetActive=false`). Baseline and final `kscreen-doctor -o` showed only DP-1, 1920×1080 at (0,0), with the 1920×1080@144 mode active. No reboot, logout, shutdown, or KWin restart was issued. KWin did not crash in this run.

## Method and limitations

The supplied screencast/fake-input client was reused. Every placement script used exact `workspace.screens` name matching (`Virtual-<requested-name>`), non-null object checks, integer geometry inside the destination output, and PID filtering to the eleven spawned windows. A read-only probe ran after output creation and before placement. The three videotestsrc windows were 1280×800; the eight Alacritty terminals were 1000×718 because the requested size was not applied to them. This is therefore a controlled live comparison with a documented size deviation.

Each CSV has 10 s warm-up followed by 60 one-second samples. GPU values are from `nvidia-smi`; process CPU is percent of one logical CPU. Consumer CPU includes owned Python consumers only.

## Results

| Scenario | GPU % | NVENC % | Power W | KWin CPU % | KWin RSS MiB | Plasma CPU % | Consumer CPU % | Delivered capture |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| S0 idle, run mean | 20.78 | 0.00 | 25.5 | 16.25 | 529 | 0.12 | 0.00 | N/A |
| S1 11 windows on DP-1, no capture | 23.64 | 0.00 | 27.9 | 26.33 | 554 | 0.20 | 0.00 | N/A |
| S2 A: one 5120×2400 output, 11 window streams | 34.44 | 4.95 | 41.9 | 58.37 | 693 | 0.19 | 21.16 | Animated streams about 20 fps; terminal streams about 1 fps in the observed logs |
| S3a B: 11×1280×800 outputs, 11 window streams | 29.48 | 5.68 | 44.9 | 63.81 | 708 | 0.05 | 22.87 | First stream about 12 fps; several other logs had no sustained frames |
| S3b B plus output-stream consumers | 38.88 | 3.62 | 41.1 | 61.24 | 712 | 0.48 | 23.96 | All 11 output consumers failed: PipeWire `target not found` |

The A-to-B comparison therefore shows about **5.4 percentage points more KWin CPU** for B under this run (58.4% → 63.8%, roughly 9% relative), about 4.5 percentage points lower GPU utilization in S3a, and similar NVENC utilization. The delivered-fps result is dominated by capture backpressure: neither setup sustained 60 fps in the consumers. These figures do not establish an 11-stream NVENC throughput limit because the consumer path stalled.

## Hotplug and placement

**TESTED:** Ten add/remove cycles of a 1280×800 virtual output. Add mean 16.3 ms (8.4–28.6 ms); remove mean 13.0 ms (5.4–22.9 ms). This measured control-plane round trip only and did not include a full DP-1 frame-gap trace.

**TESTED:** New outputs were placed adjacent to the existing layout by default. `kscreen-doctor` moved `Virtual-KUEST-S5` to (1920,0), then to a gap at (10000,0); the gap was retained while the output existed. **UNKNOWN:** cursor crossing and the destination of a window when its output is removed; the fake-input movement ran, but the structured cursor/lost-window probe did not produce a valid result.

## Plasma and persistence

**TESTED:** Creating outputs added Plasma desktop-view containment entries: one 5120×2400 containment and eleven 1280×800 containments appeared in `plasma-org.kde.plasma.desktop-appletsrc`. No new panels were observed. The file was restored by stopping and restarting `plasma-plasmashell`. `kwinoutputconfig.json`, `kwinrc`, `plasma-org.kde.plasma.desktop-appletsrc`, and `plasmashellrc` are byte-identical to the pre-run backups.

## DMA-BUF and consumer behavior

The live timed run used the system-memory/NV12/NVENC path for window streams. The attempted output-stream consumers negotiated no usable target and exited with `gst-resource-error-quark: stream error: target not found (1)`. The prior nested run’s two-frame DMA-BUF stall was not reproduced as a sustained live DMA-BUF measurement; **UNKNOWN** whether `always-copy=true`, `keepalive-time`, or another upload path resolves it. No sustained path was demonstrated beyond the system-memory window path, which itself delivered roughly 12–20 fps for animated streams in this load.

## Restore report

**TESTED:** All owned applications, consumers, and the screencast client were closed. No virtual output remained active after client cleanup. The four backed-up config files were restored byte-for-byte. Final `kscreen-doctor -o` shows only DP-1 at 0,0, 1920×1080, with 144 Hz active. No coredump was created because KWin did not crash.

Raw artifacts: [live experiment directory](/home/baran/.t3/projects/kuest/design/research/experiments/2026-11-13-kwin-virtual-outputs-live2/).
