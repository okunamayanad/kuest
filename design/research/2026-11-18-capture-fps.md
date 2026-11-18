---
type: research
date: 2026-11-18
tags: [kwin, capture, video, performance]
evidence: [confirmed, tested, unknown]
---
# Eleven independent windows at 60 fps

**TESTED** — Eleven mpv windows each delivered **59.85–59.92 decoded fps** across two runs on the RTX 4080. Each window played a numbered 1280×800, 60 fps video. KWin captured each window separately. Each video went through H.264 NVENC, RTP over loopback and NVDEC. The experimental configuration used 119.909 Hz virtual outputs and 16 PipeWire buffers per capture. [Measurements](experiments/2026-11-18-capture-fps/mpv.csv) · [Harness](experiments/2026-11-18-capture-fps/README.md)

**TESTED** — The decoded pictures advanced in sequence. Across six-second samples from every window in both runs, all **7,921 pictures** had valid frame numbers, with zero skipped or repeated IDs within any sample. The timed rate measurements covered about 34 seconds per stream per run. [Frame IDs](experiments/2026-11-18-capture-fps/mpv-frame-ids.csv) · [Reader](experiments/2026-11-18-capture-fps/frame-ids.py)

## What the original experiment measured

- **CONFIRMED** — The November 13 workload used eleven CPU-generated GStreamer test patterns, including solid black and white. It requested 60 fps, counted PipeWire and encoder buffers, and sampled aggregate KWin process CPU. It had no counter for app submissions and no per-thread CPU breakdown. The two stressed runs measured 6.2–33.1 and 28.9–29.4 encoded fps per window. [Original runner](experiments/2026-11-13-zero-copy-nvenc/run_11.py) · [Archived measurements](experiments/2026-11-13-zero-copy-nvenc/summary-metrics.txt)
- **TESTED** — In a separate instrumented 60 Hz reproduction, the original generators submitted **32.4–43.7 buffers/s** with capture running. Even with capture off, the slowest generator submitted 34.9/s. Eleven mpv players submitted **59.7–59.8/s** under capture. Their encoders delivered 10.2–57.7 fps while the busiest KWin thread used 46.7% of one core. An app submission counter measures delivery to Wayland. The numbered-picture check above measures new content after decode. [Producer and CPU counters](experiments/2026-11-18-capture-fps/producer-control.csv)
- **TESTED** — In a stock-pool trace, KWin tried to get a capture buffer **1,060 times in 18 seconds** for one mpv window. PipeWire returned `EBUSY` 920 times and KWin queued 140 frames. Another window queued 1,072 frames over the same interval. [KWin dequeue counts](experiments/2026-11-18-capture-fps/kwin-dequeue.csv)
- **CONFIRMED** — PipeWire can return `EBUSY` on encountering a buffer still in use. KWin skips the recording attempt when dequeue returns null. KWin 6.8.3 advertises three buffers by default and up to four. The experiment changed the producer's negotiation to permit 16. This requires a KWin-side change for that implementation. [PipeWire dequeue](https://github.com/PipeWire/pipewire/blob/1.6.11/src/pipewire/stream.c#L2544-L2582) · [KWin negotiation](https://github.com/KDE/kwin/blob/v6.8.3/src/plugins/screencast/screencaststream.cpp#L165-L193) · [KWin record](https://github.com/KDE/kwin/blob/v6.8.3/src/plugins/screencast/screencaststream.cpp#L584-L591)
- **UNKNOWN** — The archive cannot identify which frames the original producers submitted or which capture buffers were busy on November 13. The CPU diagnosis in that report cannot be established retrospectively. [Original counters](experiments/2026-11-13-zero-copy-nvenc/run_11.py)

## Comparison on the same numbered videos

**TESTED** — Each row gives the slowest, median and fastest of eleven per-window mean decode rates. The same eleven players stayed open across the three cases. Each case created fresh capture streams after configuring the outputs. The 60 fps source rate, 1280×800 size and H.264 settings stayed the same. [Per-window CSV](experiments/2026-11-18-capture-fps/mpv.csv) · [Procedure](experiments/2026-11-18-capture-fps/bench.py)

| Virtual output | Buffers per stream | Slowest | Median | Fastest |
|---|---:|---:|---:|---:|
| 60 Hz | 3 | 8.23 | 28.86 | 57.75 |
| 119.909 Hz | 16 | 59.85 | 59.86 | 59.89 |
| 119.909 Hz, repeat | 16 | 59.89 | 59.91 | 59.92 |

**TESTED** — A fresh session separated the two changes. Raising only the virtual refresh delivered **4.0–30.4 fps** with the stock-sized pool. Enlarging only the pool at 60 Hz delivered **26.5–59.8 fps**. Combining them again delivered **59.88–59.91 fps**. [Independent controls](experiments/2026-11-18-capture-fps/control-cases.csv)

**TESTED** — Ordering mattered in these tests. When the screencast handles already existed as the output modes changed, the receivers still negotiated a 60 Hz maximum. In two 119.909 Hz / 16-buffer cases with reused handles, the slowest decoded stream averaged 56.9 and 30.0 fps. The fresh-handle runs above verified a negotiated maximum of 119.909 Hz. [Reused-handle counters](experiments/2026-11-18-capture-fps/reused-streams.csv) · [Fresh-handle procedure](experiments/2026-11-18-capture-fps/bench.py)

**TESTED** — Repeating the archived GStreamer producer commands with the same settings gave **6.0–41.4 fps** at 60 Hz with three buffers and **35.4–47.0 fps** at 119.909 Hz with 16 buffers. These sources still fell short. [Original-producer rerun](experiments/2026-11-18-capture-fps/original-producers.csv)

## Scope

- **TESTED** — The machine ran KWin 6.8.3, GStreamer 1.28.9, PipeWire 1.6.11 and NVIDIA driver 620.70.06. The test used a private KWin virtual backend, one output per window, with the actual GPU and the user's PipeWire server. The desktop receiver counted hardware-decoded frames. The installed compositor was untouched. [Reproduction](experiments/2026-11-18-capture-fps/README.md) · [Receiver](experiments/2026-11-18-capture-fps/receiver.py)
- **UNKNOWN** — Live DRM-session behavior, headset delivery, and input-to-photon latency need separate measurements. A larger pool gives consumers more room to retain frames. Throughput alone cannot establish how long the oldest frames spend in flight. The project has made no decision on buffer count. [Benchmark endpoints](experiments/2026-11-18-capture-fps/receiver.py) · [Design](../design.md)
