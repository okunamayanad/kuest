#!/usr/bin/env bash
# Create a private display, D-Bus session and config. Use the user's PipeWire socket.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${1:?usage: run.sh NEW_RESULT_DIRECTORY [bench.py options]}")
shift
mkdir -m 700 "$out"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -m 700 "$work"/{run,config,data,cache}
ln -s "$XDG_RUNTIME_DIR/pipewire-0" "$work/run/pipewire-0"
client_src="$here/../2026-11-13-kwin-virtual-outputs-live2"
cc -O2 "$client_src/client.c" "$client_src/cast.c" "$client_src/fake.c" -o "$work/client" -lwayland-client -lm
cc -shared -fPIC -O2 "$here/pool-probe.c" -o "$work/pool.so" $(pkg-config --cflags libpipewire-0.3) -ldl
# A copy drops the installed file's cap_sys_nice and permits loading the private test probe.
cp "$(command -v kwin_wayland)" "$work/kwin_wayland"
export XDG_CONFIG_HOME="$work/config" XDG_DATA_HOME="$work/data" XDG_CACHE_HOME="$work/cache" XDG_RUNTIME_DIR="$work/run"
unset DISPLAY WAYLAND_DISPLAY SESSION_MANAGER
dbus-run-session -- bash -eu -c '
    here=$1; work=$2; out=$3; shift 3
    export KUEST_POOL="$work/pool-size"
    echo 0 >"$KUEST_POOL"
    QT_QPA_PLATFORM=offscreen LD_PRELOAD="$work/pool.so" "$work/kwin_wayland" --virtual --width 1280 --height 800 \
        --output-count 11 --socket kuest-bench --no-lockscreen --no-kactivities --no-global-shortcuts >"$out/kwin.log" 2>&1 &
    compositor=$!
    trap "kill $compositor 2>/dev/null || true; wait $compositor 2>/dev/null || true" EXIT
    export WAYLAND_DISPLAY=kuest-bench
    python3 "$here/bench.py" "$out" "$work" "$compositor" "$@"
' _ "$here" "$work" "$out" "$@"
