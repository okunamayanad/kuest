#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
pkg-config --exists wayland-client || { echo 'wayland-client development files are required' >&2; exit 1; }
cc -O2 -Wall -Wextra -o kuest-capture client.c cast.c fake.c $(pkg-config --cflags --libs wayland-client)
cc -O2 -Wall -Wextra -o kuest-input input.c fake.c $(pkg-config --cflags --libs wayland-client)
echo "built host/kuest-capture"
