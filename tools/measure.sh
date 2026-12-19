#!/bin/sh
# Run only on a trusted local candidate produced by tools/package.py.
set -eu
test "$#" -eq 3 || { echo 'Usage: tools/measure.sh PACKAGE_DIR AMD64_DIST ARM64_DIST' >&2; exit 2; }
pkg=$(cd "$1" && pwd -P)
amd=$(cd "$2" && pwd -P)
arm=$(cd "$3" && pwd -P)
cd "$(dirname "$0")/.."
exec docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" --tmpfs /tmp:rw,exec,nosuid,nodev,size=128m \
  --mount "type=bind,src=$PWD,dst=/workspace,readonly" \
  --mount "type=bind,src=$pkg,dst=/pkg,readonly" \
  --mount "type=bind,src=$amd,dst=/amd64,readonly" \
  --mount "type=bind,src=$arm,dst=/arm64,readonly" \
  binaryguard-dev:llvm18 sh -ec '
    cd /pkg
    sha256sum -c ./*.tar.gz.sha256 >&2
    tar -xzf ./*.tar.gz -C /tmp
    cd /tmp/binaryguard-*
    sha256sum -c SHA256SUMS >&2
    c++ -std=c++20 -O2 -Wall -Wextra -Werror /workspace/tools/measure_process.cpp -o /tmp/meter
    python3 -I /workspace/tools/measure.py /tmp/meter "$PWD" --amd64 /amd64/artifacts.json --arm64 /arm64/artifacts.json
  '
