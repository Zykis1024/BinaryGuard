#!/bin/sh
# Replay the non-zero status a CI release step must propagate. No release is made.
set -eu
cd "$(dirname "$0")/.."
if [ "$#" = 1 ] && [ "$1" = --docker ]; then
    mkdir -p build
    exec docker run --rm --network none --read-only --cap-drop ALL \
        --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
        --tmpfs /tmp:rw,nosuid,nodev,size=128m \
        --tmpfs /workspace/build:rw,exec,nosuid,nodev,mode=1777,size=512m \
        --mount "type=bind,src=$PWD,dst=/workspace,readonly" \
        binaryguard-dev:llvm18 sh examples/release_gate.sh
fi
if [ "$#" != 0 ] || [ "$(uname -s)" != Linux ]; then
    echo 'Use Linux or add --docker with the binaryguard-dev:llvm18 image.' >&2
    exit 2
fi
cmake -S . -B build/quickstart -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
cmake --build build/quickstart --target binaryguard --parallel 2
cli=build/quickstart/binaryguard
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 -I examples/audit_demo.py --cli "$cli" --output "$tmp/cases"
rc=0
"$cli" check --manifest "$tmp/cases/reject/artifacts.json" \
    --policy policies/modelshield-v1.json >"$tmp/decision.json" || rc=$?
case "$rc" in
    1) echo 'BLOCK   release stopped by policy (exit 1)' ;;
    0) echo 'Unexpected approval of the rejection fixture' >&2; exit 2 ;;
    *) echo 'Audit error, no release' >&2; exit 2 ;;
esac
exit "$rc"
