#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test -x build/linux/release/binaryguard || { echo "Run ./tools/linux.sh release first" >&2; exit 2; }
exec docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
  --tmpfs /tmp:rw,nosuid,nodev,size=512m \
  --mount "type=bind,src=$PWD,dst=/workspace,readonly" \
  binaryguard-cross:llvm18 python3 -I tests/policy_matrix.py build/linux/release/binaryguard both
