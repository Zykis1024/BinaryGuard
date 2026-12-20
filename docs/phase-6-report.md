# Standalone ELF checks and CI · 通用 ELF 审计与 CI

[Home](../README.md) · [中文首页](../README.zh-CN.md) · [Policy](../policies/standalone.json) · [Implementation](../src/scan.cpp) · [Tests](../tests/scan.py)

Use `scan` to check build products without a ModelShield manifest. Use `audit` and the [original v1 contract](guide.md#consume-a-report) for ModelShield release decisions. The two commands share the ELF reader and four hardening checks. They have different policy and report formats. A standalone pass carries no ModelShield authorization.

Build from the current source. The historical v0.5.0 pre-release predates `scan`. The development version string is unchanged. Pin the source revision and executable digest for CI.

## Run the independent example

The [Reading project](../examples/standalone/CMakeLists.txt) builds two variants from [one C++ file](../examples/standalone/reading.cpp). The second variant uses a calibration function from the math library. Neither program links BinaryGuard or ModelShield. The scanner never executes them.

On Ubuntu 24.04, install the [build prerequisites](../README.md#quickstart) and run `sh examples/standalone/demo.sh`. For macOS or Linux with Docker, run these commands from the repository root.

```sh
docker build -t binaryguard-dev:llvm18 - < Dockerfile
sh examples/standalone/demo.sh --docker
```

For individual commands on Linux, build the tool and the two targets separately.

```sh
cmake --preset release
cmake --build --preset release --target binaryguard --parallel 2
cmake -S examples/standalone -B build/example -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/example
bg=build/release/binaryguard
policy=policies/standalone.json
"$bg" scan --policy "$policy" build/example/reading
```

Compare the new build to the previous binary with the same policy. Expect exit 1 and a single `elf.dependencies` error. The script checks that result explicitly.

```sh
out=$(mktemp -d build/reports.XXXXXXXX)
code=0
"$bg" scan --policy "$policy" --baseline-file build/example/reading \
  --source examples/standalone/CMakeLists.txt --sarif "$out/results.sarif" \
  build/example/calibrated > "$out/report.json" || code=$?
test "$code" -eq 1
cat "$out/report.json"
```

To review a proposed exception, compare two policies on the same bytes. Only allow a dependency after reviewing its source and deployment. This example creates a disposable policy.

```sh
python3 -I - "$policy" "$out/review.json" <<'PY'
import json, sys
from pathlib import Path
policy = json.loads(Path(sys.argv[1]).read_bytes())
policy["allow"].append("libm.so.6")
Path(sys.argv[2]).write_text(json.dumps(policy))
PY
"$bg" scan --baseline-policy "$policy" --policy "$out/review.json" \
  build/example/reading build/example/calibrated
```

| Comparison | Fixed input | Report evidence |
| --- | --- | --- |
| `--baseline-file` | One policy, one target architecture | Previous SHA-256, added and removed direct libraries, denied libraries, interpreter and changed rule outcomes |
| `--baseline-policy` | One snapshot per file | Both policy digests, library, level and interpreter edits, previous decision and per-rule changes |

The modes are mutually exclusive. Only the current policy and current files determine the exit status. An unchanged violation still blocks a build. A policy diff does not suppress findings.

## Inputs and output

- The CLI accepts 1–64 owned Linux executables per invocation. Use dynamic little-endian ELF64 for AMD64 or ARM64, with an interpreter, direct dependencies and a 20-byte GNU build ID. Static programs, shared libraries without an interpreter and other profiles are outside this scope.
- File names must be unique within the batch. Use ASCII letters, digits, underscores, plus signs, dots and hyphens, with no leading dot or option-like name. Avoid symlinks and parent traversal. The existing reader limits each file to 128 MiB and policies to 128 KiB. ELF snapshots are processed sequentially. A batch is not a filesystem transaction.
- Supply the complete [standalone policy](../policies/standalone.json). All six rule levels are required. Each is `error` or `warning`. Unknown fields, duplicate JSON keys, duplicate allowlist entries and disabled rules are rejected. The direct-library list supports up to 256 exact basenames. Interpreters are pinned by architecture. The basename of its configured interpreter is also allowed for each target.
- The existing [four hardening checks](../README.md#five-checks-per-executable) cover PIE, full RELRO, NX stack and search paths. Standalone dependency checks report each unlisted direct dependency. `elf.no_wx` rejects a single PT_LOAD segment carrying both write and execute flags. This checks declared segment flags only. Overlapping mappings, runtime permissions, transitive libraries, dynamic loading and provenance are outside its scope.
- Output uses `binaryguard/scan/v1` and includes artifact and policy SHA-256 digests, build IDs, actual dependencies, rule reasons, counts and optional comparisons. It omits local input paths. Interpreter and library strings come from the binary. Review them before sharing reports.
- Use `--sarif NEW --source REPO_PATH` together. Supply a real, tracked, repository-relative build definition as the location for the entire batch. The CLI accepts a conservative URI subset and does not invent source line numbers. It writes one SARIF result per failing rule with the artifact name, SHA-256 and a stable fingerprint derived from the location, name and rule ID. An error-free scan still produces a valid SARIF document. Existing destinations are never overwritten.

| Exit | Meaning | CI handling |
| ---: | --- | --- |
| 0 | No blocking failures. Warnings may be present | Keep JSON and optional SARIF |
| 1 | At least one error-level finding | Fail the job and retain the findings |
| 2 | Bad options, input, policy, or output failure | Fail closed. Discard any output |

A batch input failure produces no partial report. A later stdout failure can occur after SARIF publication, so always check the exit status before using either file. Use an isolated, fresh destination for each run.

## GitHub Actions

The [composite action](../action.yml) runs the trusted CLI and exposes `code` and `directory` for automation. The latter contains `report.json` and `results.sarif` for normal completion and policy rejection. Without `cli` it builds BinaryGuard from the action directory. The [consumer workflow](../examples/standalone/github-actions.yml) expects this reviewed repository vendored under `vendor/binaryguard`, and a top-level CMake project. Copy it to the consumer's workflow directory and adjust the target and policy. Keep inputs and policy under review.

BinaryGuard's [own workflow](../.github/workflows/ci.yml) keeps read-only permissions, invokes the action and validates passing, rejected and warning documents against a digest-pinned [OASIS schema](https://github.com/oasis-tcs/sarif-spec/blob/d428b42f8d4770c02cad2978d55b17252462eb2b/sarif-2.1/schema/sarif-schema-2.1.0.json). The optional consumer publishing job uses [GitHub's SARIF upload action](https://docs.github.com/en/code-security/code-scanning/integrating-with-code-scanning/uploading-a-sarif-file-to-github) only on a trusted push to main. It has a separate permission scope. PR builds never upload security events. A successful upload cannot turn a rejected check into a pass.

## 批量性能与复验

独立样例 `reading` 的依赖满足策略。加入校准功能后，`calibrated` 多出一个 `libm.so.6`，原策略返回 1。将它加入临时白名单后，同一份文件返回 0。将依赖规则改为警告时，SARIF 仍记录问题。缺少输入返回 2。通用报告无法通过 ModelShield v1 的报告校验。

Linux ARM64 容器内使用 Release 构建，按批次分别预热一次，轮换顺序采集 32 轮。每个样例为同一份 70,368 字节的独立文件副本，位于临时文件系统。每个批次新建一个进程，计入进程启动、策略读取、文件快照、摘要、规则检查和 JSON 输出，未启用 SARIF。吞吐量按文件数除以批次耗时中位数计算。P95 使用最近秩，RSS 取各轮最大值。

| 批次文件数 | 中位数 ms | P95 ms | 文件/秒 | 峰值 RSS KiB |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1.094 | 1.176 | 914.0 | 9,888 |
| 8 | 1.366 | 1.508 | 5,855.3 | 10,016 |
| 32 | 2.269 | 2.426 | 14,104.6 | 10,144 |
| 64 | 3.532 | 3.762 | 18,118.0 | 10,272 |

结果反映了小文件、热缓存下的进程启动成本分摊。大型程序、冷盘和实际 CI 需要另行测量。下列第一条命令复算[原始样本](../experiments/scan/linux-arm64.json)，第二条在 Linux 本机重新测量。测量工具使用 [wait4](../tools/measure_process.cpp) 记录子进程资源用量。

```sh
python3 -I tools/scan_benchmark.py --replay experiments/scan/linux-arm64.json
python3 -I tools/scan_benchmark.py --cli build/release/binaryguard
```
