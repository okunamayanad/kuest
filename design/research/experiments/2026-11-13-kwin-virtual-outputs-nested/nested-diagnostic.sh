#!/bin/bash
set -euo pipefail
EXP="$(cd "$(dirname "$0")" && pwd)"
export XDG_CONFIG_HOME="$EXP/diag-config" XDG_DATA_HOME="$EXP/diag-data" XDG_CACHE_HOME="$EXP/diag-cache"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_CACHE_HOME"
export WAYLAND_DISPLAY=kuest-diag
: > "$EXP/diag-kwin.stderr"
kwin_wayland --wayland-display wayland-1 --socket "$WAYLAND_DISPLAY" --width 1920 --height 1080 --no-lockscreen --no-global-shortcuts 2>"$EXP/diag-kwin.stderr" &
KPID=$!
trap 'kill "$KPID" 2>/dev/null || true' EXIT
for i in $(seq 1 100); do [[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]] && break; sleep .1; done
printf 'add 0 KUEST-DIAG 1280 800\n' | "$EXP/client" > "$EXP/diag-client.log" 2>"$EXP/diag-client.stderr" &
CPID=$!
for i in $(seq 1 100); do grep -q '^created 0 ' "$EXP/diag-client.log" && break; sleep .1; done
cat "$EXP/diag-client.log"
NODE=$(awk '/^created 0 /{print $3; exit}' "$EXP/diag-client.log")
if [[ -n "$NODE" ]]; then timeout 12s env WAYLAND_DISPLAY="$WAYLAND_DISPLAY" python3 "$EXP/consumer.py" "$NODE" sys > "$EXP/diag-consumer.jsonl" 2> "$EXP/diag-consumer.stderr" || true; fi
printf 'quit\n' > /proc/$CPID/fd/0 2>/dev/null || true
kill "$CPID" 2>/dev/null || true
sleep 1
printf '\nSCREENS\n' > "$EXP/diag-screens.txt"
qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "$EXP/probe.js" diag-probe >> "$EXP/diag-screens.txt" 2>&1 || true
cat "$EXP/diag-kwin.stderr" >> "$EXP/diag-screens.txt"
