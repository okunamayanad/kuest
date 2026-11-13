#!/usr/bin/env bash
set -euo pipefail
ADB=${ADB:-$HOME/Android/Sdk/platform-tools/adb}
HERE="$(cd "$(dirname "$0")" && pwd)"; PKG=dev.kuest.probe
"$ADB" shell mkdir -p "/sdcard/Android/data/$PKG/files"
for f in "$HERE"/out/test_*.mp4; do [ -f "$f" ] || continue; "$ADB" push "$f" "/sdcard/Android/data/$PKG/files/"; done
