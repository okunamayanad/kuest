#!/bin/bash
set -euo pipefail
EXP="$(cd "$(dirname "$0")" && pwd)"
export WAYLAND_DISPLAY=kuest-nested
export XDG_CONFIG_HOME="$EXP/nested-config"
export XDG_DATA_HOME="$EXP/nested-data"
export XDG_CACHE_HOME="$EXP/nested-cache"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_CACHE_HOME"
if [[ "$WAYLAND_DISPLAY" == "wayland-1" ]]; then echo 'ABORT live WAYLAND_DISPLAY' >&2; exit 90; fi
if [[ "${DBUS_SESSION_BUS_ADDRESS:-}" == *"/run/user/1000/bus"* ]]; then echo 'ABORT live DBUS bus' >&2; exit 91; fi
if [[ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ]]; then echo 'ABORT missing nested DBUS_SESSION_BUS_ADDRESS' >&2; exit 92; fi
printf 'nested-env WAYLAND_DISPLAY=%s DBUS_SESSION_BUS_ADDRESS=%s\n' "$WAYLAND_DISPLAY" "$DBUS_SESSION_BUS_ADDRESS" > "$EXP/nested-env.txt"
exec python3 "$EXP/experiment.py"
