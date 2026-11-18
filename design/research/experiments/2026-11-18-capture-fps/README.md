---
type: experiment
date: 2026-11-18
tags: [kwin, capture, video, performance]
---
# Eleven-window capture benchmark

Run from this directory on a KDE/NVIDIA machine with KWin 6.8, PipeWire, Qt D-Bus tools, kscreen-doctor, a C compiler and Wayland/PipeWire headers, Python with GStreamer GI, GStreamer Wayland/GL/NVENC/NVDEC/RTP plugins, ffmpeg and mpv. The harness uses the user PipeWire server and systemd user journal. It creates a private D-Bus session, configuration, runtime directory and headless GPU compositor. Choose a new results directory for each invocation.

```sh
./run.sh /tmp/kuest-numbered --cases 60/3 120/16 120/16 --seconds 35
python frame-ids.py /tmp/kuest-numbered > /tmp/kuest-numbered/frame-ids.csv
./run.sh /tmp/kuest-controls --cases 120/3 60/16 120/16 --seconds 30
./run.sh /tmp/kuest-original --producer original --cases 60/3 120/16 --seconds 30
```

The first number selects nominal virtual-output refresh in Hz. The second selects the KWin capture buffer pool setting. The stock setting negotiates three buffers. The 16-buffer experiment substitutes the preferred and maximum counts in the private compositor's PipeWire negotiation. The installed KWin binary and libraries are untouched. Outputs use 1280×800 at scale 1. Every application requests 60 fps throughout.

Each case creates fresh per-window screencasts after switching output mode, verifies capture caps and counts capture, H.264 encode and hardware decode on eleven independent loopback RTP connections. The CSV gives counter differences over the complete one-second samples inside the timed window after warm-up. Each receiver also saves about six seconds of H.264 from its input with arrival times. The mpv clip contains a ten-bit frame number that wraps at 900. The frame-ID reader checks decoded pictures for repeats and gaps. Run it only on the numbered mpv fixture.

## Evidence files

- `mpv.csv` and `mpv-frame-ids.csv` contain the primary three-run comparison and image-content check.
- `control-cases.csv` contains the independent refresh-only, buffer-only and combined runs.
- `reused-streams.csv` records decoded rates from an earlier sweep that kept KWin screencast handles alive across output-mode changes. All those streams still negotiated a 60 Hz maximum.
- `original-producers.csv` repeats the original eleven GStreamer producer commands on the test compositor.
- `producer-control.csv` comes from a separate 60 Hz run with the archived encode consumer. Submitted fps counts non-null Wayland buffer attachments on each producer's busiest surface during its measurement window. The producer-only rows have no encoder. CPU counters come from the compositor's own threads.
- `kwin-dequeue.csv` comes from a separate 60 Hz, stock-buffer diagnostic. A process-local tracer counted the result and errno of KWin's PipeWire dequeue calls and its successful buffer submissions. The main benchmark needs no per-call instrumentation.
