---
type: research
date: 2026-11-13
tags: [kwin, performance, capture, window-management]
evidence: [tested, unknown]
---
# KWin virtual-output performance experiment — 2026-11-13

**TESTED: the experiment failed during S2 setup with a KWin SIGSEGV. UNKNOWN: whether eleven virtual outputs cost more than one large virtual output.** No Option A/B performance comparison was obtained.

## Setup and scope

CachyOS, KWin 6.8.2 Wayland (Qt 6.12.0), NVIDIA RTX 4080 proprietary driver. Original physical output: DP-1, 1920×1080 at (0,0), **144 Hz**. The session was locked (`org.freedesktop.ScreenSaver.GetActive` returned true). Environment used wayland-1, /run/user/1000, and the existing session D-Bus. No sudo, package installation, commit, push, logout, reboot, shutdown, or explicit KWin restart command was issued.

Configuration backups and original output listing were taken before experimental changes. Artifacts are in [the experiment directory](experiments/2026-11-13-kwin-virtual-outputs/README.md). The C client compiled against wayland-client and KDE plasma-wayland-protocols v1.23.0 XML, binding screencast version 5 to use node-ID events. It includes virtual-output, window-stream, and fake-pointer commands.

Test load: three owned GStreamer videotestsrc/waylandsink windows configured for 1280×800 at 60 fps, and eight owned alacritty terminals updating date once per second. KWin script PID filtering was used; no other windows were intentionally moved, resized, or closed. Snapshot immediately after S1 placement showed the three pattern windows at 1280×800, while terminals still reported 1000×718, so uniform window sizing was not established. Locked-session rendering was essentially idle. These S1 numbers do not establish the cost of eleven visible, actively rendering windows.

## Completed measurements

TESTED. Each row has 60 one-second samples, after its own 10-second warm-up. Values are arithmetic means. CPU 100% denotes one logical core; consumer CPU covers owned Python/GStreamer processes only. GPU and encoder utilization are nvidia-smi's reported percentages. Raw CSV includes RSS and GPU memory; no capture was active in the completed runs.

| Scenario/run | GPU % | Encoder % | Power W | KWin CPU % | Plasma CPU % | Consumer CPU % | Delivered fps mean/min |
|---|---:|---:|---:|---:|---:|---:|---|
| S0-run1 | 0.00 | 0.00 | 21.51 | 0.03 | 0.75 | 0.00 | N/A |
| S0-run2 | 0.00 | 0.00 | 22.15 | 0.00 | 0.85 | 0.00 | N/A |
| S1-run1 | 0.00 | 0.00 | 21.74 | 0.02 | 0.53 | 0.00 | N/A |
| S1-run2 | 0.00 | 0.00 | 20.89 | 0.00 | 0.47 | 0.00 | N/A |

| Remaining scenario | Status | GPU / encoder / power / CPU / fps |
|---|---|---|
| S2, one 5120×2400 output + 11 window encoders | UNKNOWN: failed during placement, before capture | Not measured |
| S3a, eleven 1280×800 outputs, output streams unconsumed | UNKNOWN: not reached | Not measured |
| S3b, also consume eleven output streams | UNKNOWN: not reached | Not measured |

## S2 failure and journal evidence

TESTED: the client successfully created a 5120×2400 virtual output, receiving PipeWire node 53 at monotonic time 19679.658855793. Persistent configuration records its connector as `Virtual-KUEST-A`, adjacent to DP-1 at (1920,0).

At approximately 04:04:33 +03, the placement script searched `workspace.screens` for `KUEST-A`, not `Virtual-KUEST-A`, then called `workspace.sendClientToScreen(w, out)` without validating the result. The D-Bus call failed with `org.freedesktop.DBus.Error.NoReply: Remote peer disconnected`. The coredump records SIGSEGV in `KWin::LogicalOutput::geometryF`, through `Workspace::clientArea` and `Window::sendToOutput`, reached from the QML/JS call. This is consistent with an unresolved destination; the precise pointer value was not inspected. This was a test-harness error, not a measured performance result.

TESTED: KWin's wrapper automatically restarted the compositor (`KWIN_RESTART_COUNT=1`). Multiple existing user applications, including T3 Code, Discord, Steam, and Plasma components, lost their compositor connection or exited. Therefore the requirement to avoid affecting unrelated windows was not achieved, despite PID-scoped actions. No manual compositor restart was issued. The experiment's cleanup logged its start but did not finish before the interrupted session. The later continuation occurred at 17:17 +03 in a different boot (boot began 15:14); the cause of that later reboot is UNKNOWN and no reboot command was issued by the experiment.

The exact executed script remains under `scripts/kuest-exp-3.js`; failure traceback, client log, filtered prior-boot journal, and coredump metadata are retained. The source runner has since been corrected to use `Virtual-` output names and reject unresolved destinations. Those changes have not been live-tested.

## S4 timings and capture stalls

UNKNOWN. The ten add/remove cycles and twenty resize cycles were not reached. No window-stream frame intervals or KWin CPU spikes during these operations were measured. The standalone 100 ms KWin CPU sampler ran during S0/S1/setup, but provides no completed hotplug test. There is no measured time-to-first-frame. The client implements control-plane timing only. Resize would require destroy/recreate in the supplied protocol, which has no resize request.

## S5 window and cursor behavior

TESTED: the created virtual output's persisted placement was (1920,0), adjacent to DP-1. UNKNOWN: whether arbitrary gaps are preserved, whether the cursor crosses any physical-output edge into virtual outputs, and where windows relocate on virtual-output removal. Fake input commands compiled but were not exercised. No test of cursor confinement completed.

## DMA-BUF and encoder status

UNKNOWN. The explicit DMA-BUF trial was scheduled after placement and never started. No window stream consumer, NVENC session, or negotiated video caps was measured. Availability of nvh264enc does not establish successful encoding, eleven-session capacity, DMA-BUF transport, or a system-memory fallback. `consumer.py` retains the attempted DMA-BUF/GLMemory and system-memory/NV12 pipeline definitions for inspection, not as verified results. Whether unconsumed virtual-output streams pause is UNKNOWN.

## Restoration report

TESTED during the later continuation:

- No original experiment runner, sampler, owned test apps, or screencast client remained. No virtual output was active. Named experiment scripts were unloaded defensively; the original compositor process no longer existed.
- `~/.config/kwinoutputconfig.json` retained `Virtual-KUEST-A` and its two-output setup. Restored **the entire original backed-up file**. This also restores the file's original DP-1 brightness value (0), replacing the later saved value (1). The live DP-1 brightness was not explicitly changed by kscreen-doctor.
- `~/.config/plasma-org.kde.plasma.desktop-appletsrc` gained containment 46 with `ItemGeometries-5120x2400` and `lastScreen=1`. Stopped `plasma-plasmashell`, copied back the original file, and started plasmashell again.
- Both restored files were byte-identical to the originals immediately after copying. The pre-restoration current versions were saved in `pre-restore-current/`.
- `~/.config/kwinrc` differed from the original but contained no KUEST entries; preserved. `~/.config/plasmashellrc` was identical; not restored. `~/.local/share/kscreen` was absent before and after.
- Final `kscreen-doctor -o` showed **only DP-1, 1920×1080 at (0,0), 144 Hz**. No logout, reboot, or explicit KWin restart was used for restoration.

See `restore.json`, `diff-*.txt`, and `kscreen-after.txt`. No computer-use session was opened.

## Caveats

Only locked-session S0/S1 completed. There is no evidence here for Option A versus Option B cost, damage-driven virtual-output overhead, encoder throughput, capture fps, or hotplug latency. The crash prevented the required controlled comparisons and interrupted cleanup. Background user applications were left running until the compositor crash affected them. The protocol/source excerpts and corrected harness are implementation material, not substitutes for tested measurements.
