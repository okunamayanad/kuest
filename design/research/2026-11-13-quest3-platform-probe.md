---
type: research
date: 2026-11-13
tags: [quest, horizon-os, video, performance]
evidence: [tested, unknown]
---
# Quest 3 platform probe — 2026-11-13

## ⚠️ Corrections (read first)
- **The original AV1 results below are invalid.** The test file `test_av1.mp4` was still being written by a CPU encoder (libaom) while the AV1 runs happened. `ffprobe` showed only 53 valid frames and a broken OBU. The file was regenerated with `av1_nvenc -preset p4` (600 frames, valid) and AV1 was rerun (logs: `rerun-av1-*.kuest.log`).
- **How to read the fps numbers:** `fps` is **per decoder**, and the probe decodes **as fast as it can** (not paced to 60). So "mean ≈ 60 at n = 11" means each of the 11 decoders sustained ~60 fps: about 660 decoded 1280×800 frames per second in total.
- Test clips are a worst case: 1280×800 at 60 fps, `testsrc2` + temporal noise at ~15 Mbit/s.

### AV1 rerun (valid file, ~25 s per run, per-decoder fps)
| n | grid mean / min | panels mean / min |
|---:|---|---|
| 1 | 143.7 / 143.7 | 143.9 / 143.9 |
| 4 | 142.2 / 141.8 | 136.9 / 136.4 |
| 8 | 92.2 / 90.9 | 98.4 / 97.2 |
| 11 | **74.8 / 73.8** | **66.2 / 62.4** |
| 12 | **63.4 / 61.9** | 61.6 / 56.9 (only 11 decoders started: the panel limit) |

**TESTED:** AV1 sustains **12 simultaneous 60 fps streams**, the most headroom of the three codecs. No codec-creation failures up to 12.

**TESTED:** In panel layout at n = 12, only 11 panels started. A Settings window and the probe's Control window were also open, so the shared 12-window limit was reached. The user saw Horizon's "12 is the maximum" notification during the run.

## Device and initial state

- **TESTED** Device: Quest 3, serial `2G0YC5ZG810656`.
- **TESTED** Android release 14, API 34, security patch 2026-10-05, build `53145330022100520`.
- **TESTED** Build fingerprint: `oculus/eureka/eureka:14/UP1A.231005.007.A1/53145330022100520:user/abl_signing_keys:release,amss_signing_keys:release,release-keys`.
- **UNKNOWN** A separate Horizon version string was not exposed by the queried properties.
- **TESTED** Before the probe, `dumpsys window` showed Horizon shell/system activities including Home, control bar, desktop manager, taskbar, library, settings, notifications, quick actions, and system panel layers. These pre-existing windows count against the platform’s window budget.
- Proximity-close and wake commands were re-sent; no reboot or other setting change was made.

## Codec capabilities

The complete JSON is in [codec-info.raw](/home/baran/.t3/projects/kuest/design/research/experiments/2026-11-13-quest-probe/codec-info.raw). The probe reports several hardware-accelerated Qualcomm/OMX aliases for each type; the common non-secure families are summarized below.

| MIME | Hardware decoders reported | 4:4:4 profile metadata | max instances | 1280×800 / 1920×1080 advertised max | performance points |
|---|---|---|---:|---|---|
| H.264 / AVC | c2.qti.avc.decoder, OMX.qcom.video.decoder.avc (+ low-latency) | **TESTED** no AVC High 4:4:4 profile in returned lists | 16 | 480 / 480 fps | up to 8192×4320@48, 7680×4320@60, 4096×2160@120, 3840×2160@240, 1920×1088@480 |
| HEVC | c2.qti.hevc.decoder, OMX.qcom.video.decoder.hevc (+ low-latency) | **TESTED** `HEVC_MAIN_444_RExt` is listed | 16 | 480 / 480 fps | same common points as AVC |
| AV1 | c2.qti.av1.decoder (+ low-latency) | **UNKNOWN** no separate 4:4:4 result in this probe | 16 | 480 / 480 fps | same common points as AVC |
| VP9 | c2.qti.vp9.decoder, OMX.qcom.video.decoder.vp9 (+ low-latency) | **UNKNOWN** not exercised by decode matrix | 6 | 120 / 120 fps | up to 7680×4320@48, 4096×2304@60, 1920×1088@200 |

Secure aliases report max instances 3; they were not used for decode tests.

## Panel limit

Raw logs: `panels-{12,13,14,16}.kuest.log`; system excerpts: matching `.system.log`; compressed captures: `panels-{12,13,14,16}.jpg`.

| Requested | Probe PanelActivity onCreate observed | Probe onResume observed | Timeout/refusal evidence | lifecycle effect |
|---:|---:|---:|---|---|
| 12 | 2 new records were visible in the trimmed run; `panels_alive` reached 12 including existing records | 6 | panel 12 timed out; ActivityTaskManager launch-timeout and WindowManager session/window failures were logged | panel 11 and 12 were paused, stopped, destroyed |
| 13 | **UNKNOWN** (run began with stale activity state) | 2 | panel 25 timed out; ActivityTaskManager ignored removal of non-existent tasks | **UNKNOWN** |
| 14 | **UNKNOWN** (run began with stale activity state) | 7 | panels 38 and 39 timed out; VolumetricWindowManagerServiceImpl logged “Apply window change transaction with no window” | **UNKNOWN** |
| 16 | **UNKNOWN** (run began with stale activity state) | 4 | panel 16 timed out; launch/window transitions and sleep records were logged | **UNKNOWN** |

**TESTED lower bound:** 12 probe panel records were alive during the 12-panel attempt, but the run also showed a timeout and destruction. **UNKNOWN** exact Horizon maximum because the app’s `close_all`/multi-task lifecycle became stale between sequential attempts. The screenshots demonstrate the headset view; they were captured with `adb exec-out screencap -p`.

## Decoder matrix

The fixed decoder logs use the corrected app path and are in `fixed-{codec}-{layout}-{n}.kuest.log`. Matrix samples measure approximately 8 seconds after startup; the first standalone n=1 samples measure approximately 15 seconds. Values below are mean/min of the once-per-second cumulative `decode_fps` records; `drops` is the largest cumulative `droppedLate` value observed. Runs with stale panel lifecycle are marked **UNKNOWN** rather than treated as clean n-way samples.

| Codec | layout | n | fps mean / min | drops | result |
|---|---|---:|---:|---:|---|
| H.264 | panels | 1 | 138.8 / 126.6 | 718 | **TESTED** |
| H.264 | panels | 4 | 110.6 / 81.2 | 507 | **TESTED** |
| H.264 | panels | 8 | 61.3 / 17.9 | 403 | **TESTED** |
| H.264 | panels | 11 | 59.7 / 43.8 | 374 | **TESTED**; ~11 streams at 60 fps aggregate threshold |
| H.264 | panels | 12 | 53.0 / 6.9 | 469 | **TESTED** below 60-fps threshold |
| H.264 | panels | 16 | 42.2 / 2.0 | 0 | **UNKNOWN**; one codec creation failure and stale lifecycle |
| H.264 | grid | 1 | **UNKNOWN** (no sample record) | 0 | **UNKNOWN** |
| H.264 | grid | 4 | 121.8 / 119.1 | 538 | **TESTED** |
| H.264 | grid | 8 | 81.4 / 75.6 | 259 | **TESTED** |
| H.264 | grid | 11 | 59.8 / 56.3 | 11 | **TESTED** |
| H.264 | grid | 12 | 51.6 / 48.8 | 0 | **TESTED** below 60-fps threshold |
| H.264 | grid | 16 | 40.6 / 35.3 | 0 | **TESTED** below 60-fps threshold |
| HEVC | panels | 1 | 139.1 / 127.4 | 732 | **TESTED** |
| HEVC | panels | 4 | 126.7 / 107.0 | 662 | **TESTED** |
| HEVC | panels | 8 | 72.7 / 43.6 | 568 | **TESTED** |
| HEVC | panels | 11 | 65.0 / 26.5 | 572 | **TESTED**; sustained aggregate around 60 fps in this sample |
| HEVC | panels | 12 | 54.2 / 13.6 | 420 | **TESTED** below 60-fps threshold |
| HEVC | panels | 16 | 45.2 / 4.9 | 245 | **UNKNOWN**; one codec creation failure and stale lifecycle |
| HEVC | grid | 1 | 136.0 / 116.9 | 725 | **TESTED** |
| HEVC | grid | 4 | 141.8 / 141.0 | 714 | **TESTED** |
| HEVC | grid | 8 | 85.5 / 82.9 | 465 | **TESTED** |
| HEVC | grid | 11 | 66.3 / 65.2 | 374 | **TESTED** |
| HEVC | grid | 12 | 59.8 / 58.9 | 0 | **TESTED** at approximately 60 fps |
| HEVC | grid | 16 | 44.2 / 41.1 | 0 | **TESTED** below 60-fps threshold |
| AV1 | panels | 1 | 49.7 / 46.0 | 12 | **TESTED** |
| AV1 | panels | 4 | 40.1 / 27.7 | 3 | **TESTED** |
| AV1 | panels | 8 | 33.2 / 21.9 | 0 | **UNKNOWN** stale lifecycle in this run |
| AV1 | panels | 11 | 22.4 / 14.0 | 0 | **UNKNOWN** stale lifecycle |
| AV1 | panels | 12 | 26.0 / 14.8 | 0 | **UNKNOWN** stale lifecycle |
| AV1 | panels | 16 | 21.3 / 5.9 | 0 | **UNKNOWN**; one codec creation failure |
| AV1 | grid | 1 | 49.2 / 45.8 | 13 | **TESTED** |
| AV1 | grid | 4 | 46.2 / 45.3 | 10 | **TESTED** |
| AV1 | grid | 8/11/12/16 | **UNKNOWN** | **UNKNOWN** | Matrix logs contain no clean decoder sample for these counts |

**TESTED practical 60-fps result from clean samples:** H.264 ≈11 simultaneous streams; HEVC ≈12 in grid (11 in panels); AV1 did not reach 60 fps even at n=1. These are throughput observations, not a hard codec-instance limit.

## 4:4:4

- **TESTED** Codec metadata lists HEVC Main 4:4:4 RExt; AVC’s returned profile list has no 4:4:4 profile.
- **TESTED** `h264_444` and `hevc444` n=1 attempts created a panel and surface but produced no `decode_fps` record during 30 seconds. No configure/decode exception was emitted by the probe.
- **UNKNOWN** Whether the absence of frames is due to the generated file/container or codec configuration; the probe does not log the configure boundary separately.
- For the requested yes/no operational result: **NO decoded 4:4:4 frames observed**.

## Thermal notes and caveats

Thermal snapshots are in `thermal-before-{h264,hevc,av1}.txt`, `thermal-after-{h264,hevc,av1}.txt`, and `thermal-final.txt`. No reboot or thermal override was used. The short matrix windows and stale Horizon task lifecycle mean these runs should be repeated with a clean headset view for publication-quality per-n results.

## Probe fix

**TESTED fix:** `DecoderRunner.file()` now resolves files with `view.getContext().getExternalFilesDir(null)` instead of constructing a hard-coded external-storage path. The project was rebuilt with JDK 21, reinstalled, and test videos were pushed again. No git commit or push was made.
