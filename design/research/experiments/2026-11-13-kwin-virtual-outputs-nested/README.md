---
type: experiment
date: 2026-11-13
tags: [kwin, capture, video, performance]
---
# Nested KWin virtual-output rerun

This directory contains the isolated rerun for 2026-11-13. It reuses the C screencast client, consumer, and scripts from the earlier experiment, with guards that abort when `WAYLAND_DISPLAY=wayland-1` or `DBUS_SESSION_BUS_ADDRESS` points at `/run/user/1000/bus`.

## Rerun

From this directory:

```sh
EXP="$PWD"
dbus-run-session -- bash -lc '
  export XDG_CONFIG_HOME="$EXP/nested-config" XDG_DATA_HOME="$EXP/nested-data" XDG_CACHE_HOME="$EXP/nested-cache"
  mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_CACHE_HOME"
  : > "$EXP/kwin.stderr"
  exec kwin_wayland --wayland-display wayland-1 --socket kuest-nested \
    --width 1920 --height 1080 --no-lockscreen --no-global-shortcuts \
    -- "$EXP/launch-experiment.sh" 2>"$EXP/kwin.stderr"
'
```

The nested KWin window must remain visible and unminimized. `run-nested.sh` exports `WAYLAND_DISPLAY=kuest-nested`, private XDG directories, and checks the D-Bus address. `launch-experiment.sh` records the nested KWin PID. The runner records S0 and S1 with two 60-s runs after a 10-s warm-up. It refuses any move if the requested output object is absent. `nested-diagnostic.sh` and `nested-dma-diagnostic.sh` are short stream diagnostics; they do not touch the live session.

The nested Wayland backend exposed a screencast node but did not add a virtual output to `workspace.screens` (only `WL-0` remained). Therefore S2–S5 could not be executed in this backend and are recorded UNKNOWN in the report.
