# Compiler differential checks

Run `python3 -I tests/compiler_matrix.py build/release/binaryguard` in the
Linux cross image after a release build. The CI release job also runs it.
The test combines two architectures, GCC and Clang 18 drivers, C and C++,
O0 and O2, eager and lazy binding, with and without GNU strip. It never
executes samples. Each of 64 identities must match GNU readelf and
sha256sum. Each ABI check must pass. Lazy binding must fail exactly the
full RELRO rule. Stripping must reduce size and change the digest while
preserving every other inspected field including the linker build ID.

Explicit --as-needed keeps the driver comparison on the same dependency
policy. Two additional retained libm fixtures exercise rejection. A linker
build ID alone cannot identify stripped bytes. This matrix covers GNU
linking and tiny owned programs, with no claim of coverage of all loaders.

An ARM64 Linux container run matched all 64 and rejected both extra
controls. The median wall time of CLI inspect was 1.245 ms including
process startup. The largest child RSS was 94,628 KiB across all programs
including compilers. Neither measurement is a release threshold.
