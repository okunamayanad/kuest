---
type: research
date: 2026-11-13
tags: [kwin, performance, capture, window-management]
evidence: [tested, unknown]
---
# KWin virtual-output performance rerun in nested KWin — 2026-11-13

## Setup and isolation

**TESTED.** CachyOS, KWin/Plasma 6.8.2, NVIDIA RTX 4080 proprietary driver. The nested compositor was started with `dbus-run-session`, private `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, and `XDG_CACHE_HOME`, socket `kuest-nested`, and a visible 1920×1080 host window. Test clients, GStreamer consumers, qdbus calls, and scripts inherited `WAYLAND_DISPLAY=kuest-nested` and a temporary D-Bus address (`unix:path=/tmp/dbus-LtVaE6aJKd,…` in the recorded run). Guards aborted on the live display or `/run/user/1000/bus`.

The live-session hashes before and after were identical:

| File | Before | After |
|---|---|---|
| `~/.config/kwinoutputconfig.json` | `61bca70ad443ff77500913bf1e45cef44732790746f8576736ad68ee6c2172ff` | same |
| `~/.config/plasma-org.kde.plasma.desktop-appletsrc` | `a48dbb8a7240b00e6934feb4fb83432d70a765e26bd2d944b4e71fc97b8ea2d4` | same |

**TESTED.** Live `kscreen-doctor -o` after the run still reported only DP-1, 1920×1080 at (0,0), with the 144-Hz mode active. No live KWin crash occurred. One attempted restart of the harness exited because the nested socket lock was still held; this was an isolated nested-process condition.

## Measurements

Each S0/S1 row contains 60 one-second samples after a 10-second warm-up. CPU is percent of one logical core; RSS is MiB.

| Scenario/run | GPU % | Encoder % | Board W | Nested KWin CPU % | Nested KWin RSS | Consumer CPU % |
|---|---:|---:|---:|---:|---:|---:|
| S0 idle, run 1 | 2.12 | 0.00 | 18.49 | 0.03 | 326.5 | 0.00 |
| S0 idle, run 2 | 2.05 | 0.00 | 17.97 | 0.02 | 326.5 | 0.00 |
| S1 11 windows, no capture, run 1 | 26.68 | 0.00 | 24.21 | 25.35 | 381.4 | 0.00 |
| S1 11 windows, no capture, run 2 | 27.90 | 0.00 | 26.43 | 30.37 | 381.4 | 0.00 |

**TESTED.** Three videotestsrc windows were 1280×800. The eight alacritty windows remained 1000×718 after the validated frameGeometry attempt; the nested Wayland clients did not accept the requested 1280×800 size. Thus S1 is a measured 11-window load, but not a uniform 1280×800 load.

| Scenario | Result |
|---|---|
| S0 nested idle | **TESTED**, above |
| S1 11 windows, no capture | **TESTED**, above |
| S2 Option A, one 5120×2400 virtual output + 11 window captures | **UNKNOWN**: nested backend did not expose a virtual output in `workspace.screens`; validated guard refused placement |
| S3a Option B, 11 virtual outputs + window captures | **UNKNOWN** for the same reason |
| S3b Option B + output-stream consumers | **UNKNOWN** for the same reason |
| S4 hotplug/resize | **UNKNOWN**: no nested virtual output to add/remove/resize |
| S5 placement/cursor/lost-window behavior | **UNKNOWN**: no nested virtual output was present |

## Nested stream diagnostics

**TESTED.** The screencast client received a node (`created 0 134 …`) at 1280×800, while `workspace.screens` contained only `WL-0`; no `Virtual-KUEST-*` output appeared after waiting. A system-memory consumer negotiated BGRA (`video/x-raw`, 1280×800, max-framerate 60) and delivered two initial frames before remaining at zero. The DMA diagnostic negotiated `video/x-raw(memory:DMABuf)`, DRM format AR24, 1280×800, max-framerate 144, also delivering two initial frames. No sustained per-window FPS or NVENC comparison was obtained.

## Crashes and caveats

**TESTED.** The corrected placement script searched for the actual output object and refused to call `sendClientToScreen` when it was missing. No KWin SIGSEGV occurred in the nested run. The prior live-session SIGSEGV was not reproduced.

**UNKNOWN.** Nested KWin uses the Wayland nested backend, whose virtual-output behavior differs from the real DRM session. The nested window has host compositing overhead; there is no plasmashell wallpaper view in this harness; and the absence of `Virtual-*` outputs prevents the requested Option A/B, hotplug, resize, cursor-crossing, and lost-window measurements. These results therefore do not establish the real DRM-session cost difference between A and B.
