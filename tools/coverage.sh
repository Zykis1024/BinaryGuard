#!/usr/bin/env bash
# Measure native targets in a dedicated Clang build, without altering release flags.
set -euo pipefail
cd "$(dirname "$0")/.."
build="$PWD/build/coverage"
mkdir -p "$build"
data=$(mktemp -d "$build/run.XXXXXXXX")
export LLVM_PROFILE_FILE="$data/%m-%p.profraw"
if [[ $(uname) == Darwin ]]; then
  cov=$(xcrun --find llvm-cov)
  prof=$(xcrun --find llvm-profdata)
else
  cov=llvm-cov
  prof=llvm-profdata
fi
cmake -S . -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Debug \
  -DBUILD_TESTING=ON -DCMAKE_CXX_COMPILER=clang++ \
  -DCMAKE_CXX_FLAGS="-fprofile-instr-generate -fcoverage-mapping"
cmake --build "$build" --parallel 3
# File-size fault injection also prevents LLVM from writing its counters.
limited='^audit[.]publication$'
ctest --test-dir "$build" --output-on-failure -E "$limited"
unset LLVM_PROFILE_FILE
cmake -S . -B "$build/plain" -G Ninja -DCMAKE_BUILD_TYPE=Debug -DBUILD_TESTING=ON -DCMAKE_CXX_COMPILER=clang++
cmake --build "$build/plain" --target binaryguard --parallel 3
ctest --test-dir "$build/plain" --no-tests=error --output-on-failure -R "$limited"
# Some publication controls deliberately set umask 0777.
find "$data" -type f -name '*.profraw' -exec chmod u+r {} +
"$prof" merge -sparse "$data" -o "$build/merged.profdata"
export LC_ALL=C
"$cov" report "$build/binaryguard" -instr-profile="$build/merged.profdata" "$PWD/src" "$PWD/app" | tee "$build/report.txt"
awk '$1=="TOTAL" { ok=($10+0 >= 76 && $13+0 >= 60) } END { exit !ok }' "$build/report.txt"
