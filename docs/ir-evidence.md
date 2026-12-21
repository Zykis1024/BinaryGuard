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

## Rebuilding a chain on Linux

With Python 3.11+, clang-18, opt-18 and the release preset installed, use

```sh
receipt=$(python3 -I tools/build_chain.py build/fresh-bundle)
python3 -I tools/build_chain.py build/fresh-bundle --replay "$receipt"
python3 -I tests/build_chain.py
```

Retain the first digest separately in trusted CI. The private output directory
must be new. Clang emits bitcode once from the two owned inputs. After the
pass accepts both definitions, Clang consumes that bitcode to produce the
object that goes to the PIE link. Identity, ABI and standalone policy results
must agree on the output digest. The executable loses its execute bits.
Replay starts with the trusted checkout, recompiles in a new directory and
compares every listed file plus the complete receipt. It never follows
commands from the receipt. The tests include altered intermediate files,
a modified receipt, a missing IR protection and lazy binding.

Expect exact equality only in the same isolated toolchain environment.
The tool hashes five executables/modules and records driver flags, but
system libraries, compiler subprocesses and the host remain trusted inputs.
This demonstration neither signs receipts nor attributes every linked
function to the inspected translation unit. No release decision consumes it.

## Multiple translation units

After the Linux release build run `python3 -I tests/modules.py`.
Use `python3 -I tools/modules.py main.bc library.bc` with trusted
LLVM 18 bitcode. Input order defines zero-based unit IDs. Each regular
file is copied once, then the same snapshot is assessed and linked.
The tool accepts at most 128 distinct file identities, 16 MiB each
and 128 MiB in aggregate. It uses private temporary storage.

Exit 0 requires strong or required stack protection on all counted
definitions at the input, linked and O2 stages. A declaration-only unit
is neutral, but a program with no definitions fails. Exit 1 denotes a
policy failure, 2 an incomplete analysis including duplicate strong
definitions. Counts can change due to inlining and coalescing. A weak
unit cannot be hidden by a later optimization. Hashes bind the plugin,
LLVM tools and IR inputs. This is an additional IR experiment, with no
claim that a native linker actually used LTO. Use only a trusted checkout
in an isolated build environment.

## Collect a CMake build

With CMake 3.28, Ninja, Clang/LLVM 18 and the release plugin, use
`python3 -I tools/cmake_evidence.py SOURCE NEW_BUILD lib app -DBUILD_TESTING=OFF`.
List the static/shared libraries and **one** executable in the program.
Use normal project-owned C/C++ sources with distinct stems per object
directory. Generated sources, missing bitcode, ambiguous mappings and reuse
of an old build directory fail collection. Supply reviewed boolean project
options only. This configures a dedicated Release build with strong stack
protection and saved intermediates. It measures that build's policy.

The collector joins CMake's File API codemodel-v2 to compile_commands by
target and source. It verifies the object path against the recorded
argument and binds the source, command, object, bitcode, final library
or executable, Ninja graph and tool digests. It never replays a command
from JSON. Full command hashes depend on build paths. Compare product
digests separately across clean builds. The test repeats a mixed C/C++
build and rejects stale folders, changed inventory and missing intermediates.

Only use trusted, immutable sources and an isolated toolchain. CMake and
Ninja execute project code. Treat the compiler, build host, external
libraries and project scripts as trusted. This does not prove native LTO,
header provenance or inclusion of every library member in the executable.
Explicitly review the target list and dependencies for omissions.
