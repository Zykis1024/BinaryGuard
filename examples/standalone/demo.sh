#!/bin/sh
# Run from any directory. Only BinaryGuard and the toolchain execute.
set -eu
cd "$(dirname "$0")/../.."
if [ "$#" = 1 ] && [ "$1" = --docker ]; then
    mkdir -p build
    exec docker run --rm --network none --read-only --cap-drop ALL \
      --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
      --tmpfs /tmp:rw,nosuid,nodev,size=256m \
      --tmpfs /workspace/build:rw,exec,nosuid,nodev,mode=1777,size=512m \
      --mount "type=bind,src=$PWD,dst=/workspace,readonly" \
      binaryguard-dev:llvm18 sh examples/standalone/demo.sh
fi
if [ "$#" != 0 ] || [ "$(uname -s)" != Linux ]; then
    echo "Run on Linux or use --docker with binaryguard-dev:llvm18." >&2
    exit 2
fi
cmake -S . -B build/standalone-tool -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
cmake --build build/standalone-tool --target binaryguard --parallel 2
cmake -S examples/standalone -B build/reading-demo -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/reading-demo
python3 -I tests/scan.py build/standalone-tool/binaryguard linked --fixtures build/reading-demo
