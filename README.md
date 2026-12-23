<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/wordmark-dark.svg">
    <img width="470" src="docs/media/wordmark.svg" alt="BinaryGuard">
  </picture>
</p>

<div align="center">

Check Linux ELF files without running them. Stop a release in CI when dependencies or hardening violate policy.

**[Quickstart](#quickstart)**　 · 　[Watch demo](https://zykis1024.github.io/SecureLLM-Infra-Lab/#audit)　 · 　[Docs](docs/README.md)　 · 　[简体中文](README.zh-CN.md)

</div>

[![One dependency, two roles. The policy gate exits with code 1.](docs/media/replay.gif)](https://zykis1024.github.io/SecureLLM-Infra-Lab/#audit)

<div align="center">

[Replay script](examples/release_gate.sh)　 · 　[Walkthrough](docs/tour.md)　 · 　[![CI](https://github.com/Zykis1024/BinaryGuard/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Zykis1024/BinaryGuard/actions/workflows/ci.yml)

</div>

## Same ELF, different verdicts

Put the same bytes in two release slots. The server may depend on `libm.so.6`. The publishing CLI may not. Compare the matching hashes and the one rejection in the [ARM64 report](experiments/phase-5/arm64/negative.json).

| Program | SHA-256 prefix | Dependency rule | Other four rules |
| --- | --- | --- | --- |
| `bin/modelshield-cli` | `2f7c57bf1cec` | **reject** | pass |
| `bin/modelshield-server` | `2f7c57bf1cec` | **pass** | pass |

## Quickstart

From the repository root, choose one route. The demo builds the CLI and two tiny [C++ samples](examples/inference.cpp). No model, keys, gateway or second checkout are needed.

**Docker on macOS or Linux** — the image build downloads the toolchain. The demo container runs offline with a read-only source mount.

```sh
docker build -t binaryguard-dev:llvm18 - < Dockerfile
sh examples/quickstart.sh --docker
```

<details>
<summary><strong>Run natively on Ubuntu 24.04</strong></summary>

**Native Ubuntu 24.04** — use the system compiler and GNU binutils.

```sh
sudo apt-get update
sudo apt-get install -y binutils cmake g++ python3 libssl-dev llvm-18-dev ninja-build nlohmann-json3-dev libzstd-dev zlib1g-dev
sh examples/quickstart.sh
```

</details>

<details>
<summary>Expected results for all three reports</summary>

```text
PASS    exit 0   2 files matched, 10 rules passed
REJECT  exit 1   libm.so.6 allowed for inference, denied for publisher
ERROR   exit 2   digest_mismatch, no artifact decisions
OK      3 fresh v1 reports verified
```

</details>

## Use in CI

The quickstart succeeds after verifying all three outcomes. With the image built, run the gate below to propagate the real policy rejection to the caller. Expect **exit 1**. This local rehearsal publishes nothing.

```sh
sh examples/release_gate.sh --docker
```

[GitHub Action](action.yml) · [SARIF workflow](examples/standalone/github-actions.yml) · [CLI guide](docs/guide.md)

## Five checks per executable

The [paired policy](policies/modelshield-v1.json) checks PIE, full RELRO, NX stack, search paths and direct dependencies for little-endian, dynamically linked ELF64 on Linux AMD64 and ARM64. [Scope](docs/tour.md#five-checks-per-executable) · [LLVM and CMake](docs/ir-evidence.md)

## Audit time

![On one ARM64 host, median and P95 audit times were 4.368 and 4.588 ms for the AMD64 pair, 3.988 and 4.074 ms for the ARM64 pair.](docs/media/timings.svg)

An ARM64 CLI on Docker Linux (Apple M5) audited two real ModelShield candidate directories. Each point includes process startup, two file reads, verification, policy checks, a report on tmpfs and process exit. **All 80 measured runs completed successfully.** Each target had two additional warmups. The file sizes differ, so these timings cannot rank CPU architectures.

[Method](docs/phase-4-report.md) · [Archived v0.5.0 pre-release](https://github.com/Zykis1024/BinaryGuard/releases/tag/v0.5.0) · Build from main for `scan`.

---

[Security](SECURITY.md) · [Contribute](CONTRIBUTING.md) · [Apache-2.0](LICENSE) · [Third-party software](THIRD_PARTY.md)

<div align="center">

[01 Gateway](https://github.com/Zykis1024/SecureLLM-Infra-Lab/blob/main/README.en.md)　 / 　[02 Model runtime](https://github.com/Zykis1024/ModelShield-CPP)　 / 　**03 Build audit**

</div>
