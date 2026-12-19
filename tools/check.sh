#!/bin/sh
# Run from any working directory, stop on the first failed command.
set -eu
cd "$(dirname "$0")/.."
if [ "$#" -eq 0 ]; then
  set -- debug release sanitize
fi
for preset do
  case "$preset" in
    debug|release|sanitize) ;;
    *) echo "Expected debug, release or sanitize" >&2; exit 2 ;;
  esac
  cmake --preset "$preset"
  cmake --build --preset "$preset" --parallel "${BG_JOBS:-2}"
  ctest --preset "$preset"
  "build/$preset/binaryguard" version --json
  if [ "$preset" = debug ]; then
    cmake "-DPROGRAM=$PWD/build/debug/binaryguard" -P tests/failure-control.cmake
  fi
done
