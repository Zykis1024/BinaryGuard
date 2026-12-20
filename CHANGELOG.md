# BinaryGuard changelog · 版本记录

[English](README.md) · [中文](README.zh-CN.md) · [Release notes](docs/release/README.md)

## Unreleased · main

- Added [standalone ELF checks](docs/phase-6-report.md) with configurable levels, a dependency allowlist, build and policy comparisons, batches of up to 64 files and SARIF 2.1.0 export.
- Added a [composite GitHub Action](action.yml), [independent CMake example](examples/standalone/CMakeLists.txt), schema validation and [replayable batch measurements](experiments/scan/linux-arm64.json). Existing v1 release policies and report schemas are unchanged.

- Added the [ModelShield integration record](docs/phase-5-report.md), including the role-dependent rejection and the distinction between static audits and ARM64 gateway tests.
- Added bilingual guides, a [disposable ELF demo](examples/quickstart.sh), report validation and a [chart based on measured samples](docs/media/timings.svg).
- Added repository checks, Apache-2.0 licensing and third-party notices for new packages. The CLI version remains 0.5.0. Always distinguish source revisions and executable digests.

当前分支增加了联合验收、演示、文档和随包许可。原始预发布压缩包未重建，工具版本相同不代表制品相同。

## [v0.5.0](https://github.com/Zykis1024/BinaryGuard/releases/tag/v0.5.0) · Linux pre-release

[Source](https://github.com/Zykis1024/BinaryGuard/tree/6ac71b3ad375aca3874f95691a9303a98e3d7d5d) · [Measurements](docs/phase-4-report.md) · [Installation](docs/installation.md)

- Published separate Linux AMD64 and ARM64 host archives. Each tool audits either supported target architecture without executing the target.
- Included file identity checks, five role-specific rules, v1 reports and the 0 / 1 / 2 process contract.
- Published checksums, build manifests and validation records. No publisher signature accompanies these archives.

历史版本用于复验。请将本次审计的运行号、输入摘要和报告绑定，切勿复用旧收据授权新构建。
