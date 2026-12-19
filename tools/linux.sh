#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build/linux
# Only the Linux build directory and a temporary filesystem are writable.
exec docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
  --tmpfs /tmp:rw,nosuid,nodev,size=512m \
  --mount "type=bind,src=$PWD,dst=/workspace,readonly" \
  --mount "type=bind,src=$PWD/build/linux,dst=/workspace/build" \
  binaryguard-dev:llvm18 ./tools/check.sh "$@"
