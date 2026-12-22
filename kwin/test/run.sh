#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
node kwin/test/kuest.test.js
