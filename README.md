![BinaryGuard · Static ELF audits for Linux releases](docs/media/binaryguard.svg)

**English** · [简体中文](README.zh-CN.md) · [Run the demo](#quickstart) · [Policy](#five-checks-per-executable) · [CLI and reports](docs/guide.md) · [Measurements](#audit-time) · [All docs](docs/README.md)

**BinaryGuard** checks Linux ELF build products with C++20 and LLVM 18. It reads executable snapshots without running them. [Standalone checks](docs/phase-6-report.md) compare builds and policies, process up to 64 files and export SARIF. The ModelShield v1 release gate separately checks two manifest-bound executables and five rules per role.

**Try your own CMake build.** Run `sh examples/standalone/demo.sh --docker` with the development image below, or use [the native Linux commands](docs/phase-6-report.md#run-the-independent-example). The [GitHub Action](action.yml) and [consumer workflow](examples/standalone/github-actions.yml) use the new `scan` command from main. The original pre-release predates it.

**Can identical bytes pass one check and fail another?** Yes. The inference server may depend on `libm.so.6`. The publisher may not. The [paired example](experiments/phase-5/arm64/negative.json) shows the same SHA-256 in both roles and a single rejected rule.

| Program | SHA-256 prefix | Dependency rule | Other four rules |
| --- | --- | --- | --- |
| `bin/modelshield-cli` | `2f7c57bf1cec` | **reject** | pass |
| `bin/modelshield-server` | `2f7c57bf1cec` | **pass** | pass |

[v0.5.0 pre-release](https://github.com/Zykis1024/BinaryGuard/releases/tag/v0.5.0) · [Linux CI](https://github.com/Zykis1024/BinaryGuard/actions/workflows/ci.yml) · [Changelog](CHANGELOG.md) · [Release notes](docs/release/README.md) · [Apache-2.0](LICENSE) · [Security policy](SECURITY.md)

## Quickstart

From the repository root, choose one route. The demo builds the CLI and two tiny [C++ samples](examples/inference.cpp). No model, keys, gateway or second checkout are needed.

**Docker on macOS or Linux** — the image build downloads the toolchain. The demo container runs offline with a read-only source mount.

```sh
docker build -t binaryguard-dev:llvm18 - < Dockerfile
sh examples/quickstart.sh --docker
```

**Native Ubuntu 24.04** — use the system compiler and GNU binutils.

```sh
sudo apt-get update
sudo apt-get install -y binutils cmake g++ python3 libssl-dev llvm-18-dev ninja-build nlohmann-json3-dev libzstd-dev zlib1g-dev
sh examples/quickstart.sh
```

The [demo](examples/audit_demo.py) checks all three exit codes and validates a fresh report for each case. The last two cases are intentional. The script succeeds only when all expectations hold.

```text
PASS    exit 0   2 files matched, 10 rules passed
REJECT  exit 1   libm.so.6 allowed for inference, denied for publisher
ERROR   exit 2   digest_mismatch, no artifact decisions
OK      3 fresh v1 reports verified
```

[Keep and inspect the reports](docs/guide.md#keep-the-demo-reports) · [Build on macOS](docs/guide.md#build-and-test) · [Verify archived results with Python](#audit-time)

## How the audit works

![Two ELF snapshots must match the manifest before role checks. Exit 0 passes policy, 1 rejects, 2 indicates an error.](docs/media/audit.svg)

| Command | Result |
| --- | --- |
| `inspect` | Read one ELF and print its headers, interpreter, Build ID, dependencies and SHA-256. |
| `verify` | Match both programs to the declared identities using the same byte snapshots used for parsing. |
| `check` | Explain each rule on stdout. A file mismatch stops the check before policy evaluation. |
| `audit` | Write a [v1 report](contracts/v1/report.schema.json) to a fresh path with a run ID, timestamp and input digests. |

**Release behavior.** Exit 0 permits the caller to continue validating the report. Exit 1 blocks release and preserves all ten decisions. Exit 2 also blocks release. A report may be absent. Never reuse a previous one. [Consumer checks](docs/guide.md#consume-a-report)

## Five checks per executable

| Rule | Required by the [ModelShield policy](policies/modelshield-v1.json) |
| --- | --- |
| PIE | Dynamic executable with an interpreter, `ET_DYN` and the PIE flag. |
| Full RELRO | A valid RELRO range inside a load segment, with immediate binding. |
| NX stack | Exactly one GNU stack header with read and write permissions only. |
| Search paths | Neither RPATH nor RUNPATH, including empty entries. |
| Dependencies | Architecture-specific loader and an allowlist of direct libraries for each role. |

The current manifest fixes two paths and roles. Targets are dynamically linked little-endian ELF64 files for Linux AMD64 or ARM64. The tool checks file properties. It cannot establish build provenance, inspect runtime memory permissions or prove the absence of vulnerabilities. [Scope and limits](docs/guide.md#scope-and-limits)

## Audit time

![On one ARM64 host, median and P95 audit times were 4.368 and 4.588 ms for the AMD64 pair, 3.988 and 4.074 ms for the ARM64 pair.](docs/media/timings.svg)

An ARM64 CLI on Docker Linux (Apple M5) audited two real ModelShield candidate directories. Each point includes process startup, two file reads, verification, policy checks, a report on tmpfs and process exit. **All 80 measured runs completed successfully.** Each target had two additional warmups. The file sizes differ, so these timings cannot rank CPU architectures.

Recheck the [archived measurements](experiments/phase-4/linux-arm64.json) and [joint evidence](experiments/phase-5/acceptance.json) offline on Linux or macOS with Python 3.9+. These commands check saved records without issuing a new audit.

```sh
python3 -I tests/evidence.py
python3 -I tests/joint_record.py
```

[Method](docs/phase-4-report.md) · [Chart source](tools/readme_chart.py) · [Two-architecture test matrix](experiments/phase-2/matrix.json)

## Where BinaryGuard fits

[ModelShield-CPP](https://github.com/Zykis1024/ModelShield-CPP) supplies the final CLI, server and manifest. Its release gate verifies BinaryGuard's report alongside image and test evidence. The [SecureLLM-Infra-Lab gateway](https://github.com/Zykis1024/SecureLLM-Infra-Lab) handles requests at runtime. BinaryGuard stays out of the request path.

The [joint acceptance record](docs/phase-5-report.md) covers static checks on [AMD64](experiments/phase-5/amd64/receipt.json) and [ARM64](experiments/phase-5/arm64/receipt.json). The 60 paired inference requests ran on ARM64 only. A new candidate needs a new audit.

[Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Third-party software](THIRD_PARTY.md) · [Privacy review](docs/release/privacy.md) · [Roadmap](ROADMAP.md)
