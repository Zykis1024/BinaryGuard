#!/bin/sh
# Build the verifier and let the demo generate disposable, unexecuted ELF files.
set -eu
cd "$(dirname "$0")/.."
if [ "$#" -eq 1 ] && [ "$1" = --docker ]; then
    mkdir -p build
    exec docker run --rm --network none --read-only --cap-drop ALL \
        --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
        --tmpfs /tmp:rw,nosuid,nodev,size=128m \
        --tmpfs /workspace/build:rw,exec,nosuid,nodev,mode=1777,size=512m \
        --mount "type=bind,src=$PWD,dst=/workspace,readonly" \
        binaryguard-dev:llvm18 sh examples/quickstart.sh
fi
if [ "$#" -ne 0 ] || [ "$(uname -s)" != Linux ]; then
    echo "Use sh examples/quickstart.sh on Linux or build binaryguard-dev:llvm18 and add --docker." >&2
    exit 2
fi
cmake -S . -B build/quickstart -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
cmake --build build/quickstart --target binaryguard --parallel 2
exec python3 -I examples/audit_demo.py --cli build/quickstart/binaryguard
