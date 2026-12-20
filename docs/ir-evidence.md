# LLVM 18 build evidence

The release preset builds a read-only new pass manager plugin alongside
the CLI. The plugin stays in the build tree. Use only the matching LLVM
18 installation, a trusted plugin and compiler-generated IR from your
own build. Loading a plugin executes native code in opt. The wrapper
is intended for trusted CI inputs, with a 16 MiB snapshot limit and a
30 second process timeout. Run it within your normal isolated build job.

```sh
cmake --preset release
cmake --build --preset release
ctest --preset release -R ir.evidence
# Put LLVM 18 on PATH first.
clang -O1 -S -emit-llvm -fstack-protector-strong examples/evidence.c -o build/example.ll
python3 -I tools/ir_check.py --opt "$(command -v opt)" \
  --plugin build/release/libbg_ir.so build/example.ll
```

Replace the protection flag with `-fno-stack-protector` for a negative
control on this tiny fixture. Both variants were checked with Clang 18
on macOS ARM64. The former reported one strong definition and returned 0.
The latter reported one unspecified definition and returned 1.

The pass counts definitions excluding declarations and available_externally.
The strongest stack attribute wins. Every included definition must have
sspstrong or sspreq, and an empty module fails. Address sanitizer and
frame-pointer attributes are informational. The wrapper hashes the exact
input buffer passed to opt, validates the counters, and returns 2 without
JSON on invalid input or process failure. It publishes no symbol names.

The test compares normalized IR with and without the plugin. Attributes
describe requested compiler policy at one point in the pipeline. Final
machine code can differ through optimization, linking and function-specific
instrumentation decisions. Retain the ELF checks and bind both sets of
evidence to the same CI build before using them together.
