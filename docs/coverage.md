# CLI coverage baseline

Run `bash tools/coverage.sh` from a clean checkout with matching Clang,
llvm-profdata and llvm-cov. The script uses a fresh profile directory.
It measures mapped lines and branch outcomes in the debug CLI and its
linked src code. Tests, the separate IR plugin, and external libraries are outside this denominator.
The macOS arm64 run measured 78.90% lines and 63.25% branches. The local check
requires 76% and 60% respectively. Compare like toolchains. Unmapped or
platform-specific code still requires independent review.

Tests that constrain the output file size run against an uninstrumented
debug CLI because LLVM emits its counters at process exit. The script runs
both suites and propagates either failure. The instrumentation never enters
a release preset. Raw profiles and absolute paths stay under build/.
