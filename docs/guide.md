# BinaryGuard CLI and release integration

[Overview](../README.md) · [中文命令参考](commands.zh-CN.md) · [Document map](README.md)

For an independent executable, see [standalone scans and SARIF](phase-6-report.md). The ModelShield manifest and audit examples below retain the v1 contract.

## Build and test

Use CMake 3.24+, Ninja, C++20, LLVM 18, OpenSSL 3+, nlohmann/json 3.11+ and Python 3.9+. On Ubuntu 24.04 install the [quickstart dependencies](../README.md#quickstart). On macOS install Xcode Command Line Tools and Homebrew, then run

```sh
brew install cmake ninja llvm@18 openssl nlohmann-json python
```

From the checkout run

```sh
./tools/check.sh release
./build/release/binaryguard version --json
```

Omit `release` to exercise Debug, Release and ASan/UBSan. A macOS build can inspect existing Linux binaries. Use the [Docker demo](../README.md#quickstart) to generate the Linux files on a Mac. The ARM64 and AMD64 [pre-release archives](https://github.com/Zykis1024/BinaryGuard/releases/tag/v0.5.0) are for Linux. Choose by the host running the tool. Both can read either target. Check the source revision, package and executable digests against an independent trusted record before using an archive.

## Keep the demo reports

On native Ubuntu, run the quickstart first. To retain each case, pick a new output directory under `build`. Do not run the sample files.

```sh
python3 -I examples/audit_demo.py --cli build/quickstart/binaryguard --output build/demo
cat build/demo/reports/pass.json
cat build/demo/reports/reject.json
cat build/demo/reports/error.json
```

The generator uses GNU readelf and sha256sum to construct the sample identities independently of BinaryGuard. It compares the original and stripped files. All three audit cases use stripped samples.

| Folder | Difference from preceding case | Expected observation |
| --- | --- | --- |
| `pass` | A separate executable for each role | Two matched files and ten passing checks |
| `reject` | Use the inference bytes for both roles and update the publisher identity | Only the publisher fails `elf.dependencies` because it imports `libm.so.6` |
| `error` | Change the declared publisher digest only | Verification stops before policy evaluation. Both documents were readable, so the error report has an empty artifact list. |

## Inspect a pair and issue a report

For the samples above, use the following commands from the checkout. The policy file and expected manifest should come from trusted inputs in a real release.

```sh
cli=build/quickstart/binaryguard
manifest=build/demo/pass/artifacts.json
policy=policies/modelshield-v1.json
"$cli" inspect build/demo/pass/bin/modelshield-cli
"$cli" verify --manifest "$manifest"
"$cli" check --manifest "$manifest" --policy "$policy"
out=$(mktemp -d build/audit.XXXXXXXX) || exit 2
run_id=$(python3 -I -c 'import secrets; print(secrets.token_hex(16))') || exit 2
"$cli" audit --manifest "$manifest" --policy "$policy" --run-id "$run_id" --output "$out/report.json"
```

For an explanation of the single rejection, run the following command separately. Expect exit 1 and a JSON reason of `unlisted_dependency` on the publisher.

```sh
build/quickstart/binaryguard check --manifest build/demo/reject/artifacts.json --policy policies/modelshield-v1.json
```

## Consume a report

1. Pin a trusted tool, version, policy and manifest. Run under a low-privilege identity in a private working directory with immutable inputs. Choose a fresh 16-byte random ID encoded as 32 lowercase hexadecimal characters. Use an absolute, new output path outside the package and an independent process timeout.
2. Capture the exit status. The `audit` command keeps stdout empty. Exit 1 means a completed rejection. Exit 2, abnormal termination, timeout or a missing report must block release. Never substitute an older file.
3. Validate the regular file, restrictive permissions, size, [v1 schema](../contracts/v1/report.schema.json) and unique keys. Check the ID, tool identity, raw input digests, two paths, Build IDs, program hashes, all five decisions per program and their aggregate. Require agreement with the exit status. The report uses integer Unix seconds with `0 < start <= created_at <= end <= start + 120`.
4. Continue only after a validated pass. The [ModelShield consumer](https://github.com/Zykis1024/ModelShield-CPP/blob/2281c01c79aafbdf0d320b50f518b66a8d372f65/tools/release_gate.py) also checks the package, container and acceptance evidence. Its receipt is separate from the BinaryGuard report.

[The writer](../src/snapshot.cpp) stages a complete file in the output directory and publishes without replacing an existing name. An error after both documents have been read can produce a bound error report. Missing documents, invalid arguments or publication errors may leave no new report. See [process tests](../tests/audit_contract.py) and the [concurrency and failure cases](phase-3-report.md).

## Scope and limits

- The current identity contract pairs `bin/modelshield-cli` with `publisher` and `bin/modelshield-server` with `inference`. The manifest directory is the artifact root. A single-file inspection does not establish a complete release identity.
- Inputs are little-endian Linux ELF64 for AMD64 or ARM64 with an interpreter, dynamic table and one 20-byte GNU Build ID. The [reader](../src/elf.cpp) uses program headers and maps dynamic strings through file-backed load segments. It does not require debug symbols. File size is limited to 128 MiB per executable and 128 KiB per input document.
- The [snapshot reader](../src/snapshot.cpp) rejects symlinks, parent traversal and non-regular files. One snapshot feeds hashing, parsing and policy. A matching digest alone cannot establish who supplied the manifest.
- The [five checks](../README.md#five-checks-per-executable) cover selected linking properties and direct dependencies. The tool does not recursively resolve system libraries, evaluate model weights or monitor traffic.

## Reproduce measurements

The [timer](../tools/measure_process.cpp) measures from before fork to wait4. The driver alternates target order and checks the completed reports outside the timed interval. P95 is the 38th sorted time out of 40. The graph uses the original sample order per target. To check the recorded statistics and compare the generated SVG against the committed figure, run

```sh
python3 -I tests/evidence.py
python3 -I tools/readme_chart.py --check
python3 -I tests/joint_record.py
```

Omit `--check` to regenerate the SVG. For a new measurement with independently verified packages, see [the measurement procedure](phase-4-report.md). Preserve archived inputs and record new results separately.
