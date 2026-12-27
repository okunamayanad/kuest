#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
javac -d "$work" app/src/main/java/dev/kuest/AvcQueue.java tests/AvcQueueTest.java
java -cp "$work" dev.kuest.AvcQueueTest
