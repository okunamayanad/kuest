---
type: experiment
date: 2026-11-13
tags: [quest, video, performance, window-management]
---
# Quest 3 Kuest probe evidence (2026-11-13)

Device serial: `2G0YC5ZG810656`. Raw setup state is in `getprop.txt`, `activities.txt`, `window.txt`, and thermal snapshots.

`codec-info.raw` is the complete KUESTPROBE codec JSON. `panels-{12,13,14,16}.kuest.log` are trimmed probe lifecycle logs; matching `.system.log` files contain system lines around the runs. `panels-*.jpg` are compressed adb screenshots (the original PNG captures are retained for traceability).

Decoder runs are `fixed-{codec}-{layout}-{n}.kuest.log` after fixing `DecoderRunner` to use `Context.getExternalFilesDir(null)`. The first pre-fix `decoder-*.log` files are retained and document the failed hard-coded path. Fixed matrix samples use ~8 seconds after startup; the standalone `fixed-{h264,hevc,av1}.kuest.log` samples ran ~15 seconds. `fixed30-{h264_444,hevc444}.kuest.log` are 30-second 4:4:4 attempts.

No test videos are copied into this directory.
