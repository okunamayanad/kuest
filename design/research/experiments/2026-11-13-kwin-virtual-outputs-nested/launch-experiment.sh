#!/bin/bash
set -euo pipefail
EXP="$(cd "$(dirname "$0")" && pwd)"
for i in $(seq 1 100); do
  [[ -S "$XDG_RUNTIME_DIR/kuest-nested" ]] && break
  sleep 0.1
done
export NESTED_KWIN_PID="$(pgrep -n -x kwin_wayland)"
exec "$EXP/run-nested.sh"
