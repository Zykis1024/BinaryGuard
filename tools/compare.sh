#!/bin/sh
# Build the release CLI with tools/linux.sh release before running.
set -eu
cd "$(dirname "$0")/.."
test -x build/linux/release/binaryguard || { echo "Run ./tools/linux.sh release first" >&2; exit 2; }
exec docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
  --tmpfs /tmp:rw,nosuid,nodev,size=512m \
  --mount "type=bind,src=$PWD,dst=/workspace,readonly" \
  --mount "type=bind,src=$PWD/build/linux,dst=/workspace/build" \
  binaryguard-cross:llvm18 python3 -I tests/identity.py build/release/binaryguard both \
  --dest "build/${1:-comparison}"
