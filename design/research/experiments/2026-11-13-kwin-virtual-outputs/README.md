---
type: experiment
date: 2026-11-13
tags: [kwin, capture, video, performance]
---
# Live KWin virtual-output experiment, 2026-11-13

`backups/` contains the configuration snapshot taken before any experimental changes and the original `kscreen-doctor -o` listing. Do not overwrite these backups on a rerun.

Requirements: live user Wayland session and session D-Bus, C compiler, Wayland client headers/scanner, Python with PyGObject/GStreamer, GStreamer waylandsink/pipewiresrc/nvcodec, alacritty, qdbus6, kscreen-doctor, journalctl, nvidia-smi. No sudo or system package installation is used.

## Rerun

Use a new experiment directory and take the same five configuration backups first. Preserve the original output mode and layout. The protocol XML files are from KDE plasma-wayland-protocols v1.23.0, `src/protocols/`.

```sh
wayland-scanner client-header zkde-screencast-unstable-v1.xml cast.h
wayland-scanner private-code zkde-screencast-unstable-v1.xml cast.c
wayland-scanner client-header fake-input.xml fake.h
wayland-scanner private-code fake-input.xml fake.c
gcc -O2 -o client client.c cast.c fake.c $(pkg-config --cflags --libs wayland-client)
python3 experiment.py > runner.log 2>&1
```

The runner uses PID matching to move/resize only its own windows. Three GStreamer test-pattern windows animate at 60 fps; eight alacritty windows redraw their clock each second. KWin scripting snapshots and source are retained under `script-results.jsonl` and `scripts/`. No browser or computer-use session is used.

`client` reads newline commands on stdin: `add ID NAME WIDTH HEIGHT`, `window ID UUID`, `del ID`, `abs X Y`, `rel DX DY`, `quit`. Created streams print PipeWire node IDs. The virtual output lives until its stream/client is closed. The bound protocol version is 5, using the requested node-ID event; XML v6 is retained.

`consumer.py NODE sys` converts system-memory raw video to NV12, hardware-encodes H.264 at 6000 kbit/s with NVENC p1/ultra-low-latency, and counts encoded buffers delivered to an unsynchronized fakesink. `dma` explicitly requests DMA-BUF, imports via glupload/glcolorconvert, and attempts GLMemory input to NVENC. `raw` consumes an output without encoding. JSONL logs include source caps, errors, one-second delivered/source fps, cumulative frames, and maximum source-buffer arrival gap per second. No video payload is retained.

Each timed scenario has two 60-second samples after a 10-second warm-up for each run. CPU is process user+system CPU, where 100% is one logical core. RSS is MiB. GPU readings are nvidia-smi utilization, encoder utilization, board power, and VRAM. Background user applications remain running. The GPU query subprocess adds small common measurement overhead.

`spike-sampler.py` was run separately during this experiment and records KWin CPU about every 100 ms; change its runner PID before a rerun. `hotplug-events.json` uses monotonic timestamps for correlation with consumer gaps and CPU. Add timing ends on the stream-created event; remove timing ends after a Wayland round trip. These are control-plane timings, not time-to-first-frame measurements. Resize uses destroy/recreate because this protocol has no resize request.

Cleanup terminates only owned processes/process groups, exits the client, unloads named experimental scripts, compares the saved files, and restores changed output configuration. Plasma configuration with virtual-output persistence is restored with plasmashell stopped. See `restore.json`, `diff-*.txt`, and `kscreen-after.txt` for the actual outcome. The runner has a `finally` cleanup for ordinary errors; SIGKILL/power loss cannot be handled.

The parent results report records any failures and reruns. Raw files from failed attempts are preserved or identified there. No commit or push is performed.

## Actual run outcome / rerun limitation

The run stopped at S2 setup with a KWin SIGSEGV during window placement. The executed script searched for `KUEST-A`; KWin named the output `Virtual-KUEST-A`. The retained runner now uses `Virtual-` names and checks for a missing destination before moving a window. These corrections have **not** been executed in a live rerun. The exact crashing script remains in `scripts/kuest-exp-3.js`. Do not interpret the instructions above as a verified successful end-to-end procedure. Only S0 and S1 completed; the locked session limits their meaning. See the parent report for full findings. Original cleanup was interrupted by the compositor crash. Restoration was completed during a later boot, recorded in `restore.json`; pre-restoration current files were saved separately under `pre-restore-current/`.
