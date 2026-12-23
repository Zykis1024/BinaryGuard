# BinaryGuard documentation · 文档索引

[工程手册](tour.zh-CN.md) · [Engineering guide](tour.md)

[English home](../README.md) · [中文首页](../README.zh-CN.md) · [CLI guide](guide.md) · [中文命令参考](commands.zh-CN.md)

## Find a task · 按任务查找

| Task · 任务 | Guide · 方法 | Code or evidence · 实现与证据 |
| --- | --- | --- |
| Scan a CMake project · 通用审计 | [Policy and CI](phase-6-report.md) · [Workflow](../examples/standalone/github-actions.yml) | [Scanner](../src/scan.cpp) · [Samples](../experiments/scan/linux-arm64.json) |
| Inspect three outcomes · 体验三种结果 | [Quickstart](../README.md#quickstart) · [保留报告](commands.zh-CN.md#使用本仓样例) | [Demo](../examples/audit_demo.py) · [Report checks](../tests/audit_contract.py) |
| Verify file identity · 核对文件身份 | [Scope](guide.md#scope-and-limits) · [ELF 读取方法](phase-1-report.md) | [Snapshot](../src/snapshot.cpp) · [ELF parser](../src/elf.cpp) · [Manifest](../src/identity.cpp) |
| Explain a rejection · 理解策略 | [Policy rules](../README.md#five-checks-per-executable) · [策略判定](phase-2-report.md) | [Policy file](../policies/modelshield-v1.json) · [Engine](../src/policy.cpp) · [Test matrix](../experiments/phase-2/matrix.json) |
| Consume an audit · 接入门禁 | [Process contract](guide.md#consume-a-report) · [报告与退出码](phase-3-report.md) | [Schema](../contracts/v1/report.schema.json) · [C++ API](../include/binaryguard/audit.hpp) · [Writer](../src/audit.cpp) |
| Reproduce timings · 复算性能 | [Measurement method](phase-4-report.md) | [Timer](../tools/measure_process.cpp) · [Samples](../experiments/phase-4/linux-arm64.json) · [Independent checks](../tests/evidence.py) |
| Verify a Linux package · 检查发行包 | [Install](installation.md) · [交付步骤](commands.zh-CN.md#生成-linux-发行候选) | [Packager](../tools/package.py) · [Clean runtime](../tools/runtime.py) · [Notices](../THIRD_PARTY.md) |
| Trace a release · 三仓验收 | [Pinned revisions and replay](phase-5-report.md) | [ARM64 pass](../experiments/phase-5/arm64/report.json) · [ARM64 reject](../experiments/phase-5/arm64/negative.json) · [AMD64 pass](../experiments/phase-5/amd64/report.json) |

## Historical engineering reports · 历史工程报告

Each report refers to the version tested at that time. The joint acceptance record covers the original candidates. The current working tree and newly generated packages need their own checks.

以下历史记录保留当时使用的版本和结论。三仓复验采用固定版本，后续仓库变更不会追溯修改原有报告和收据。

[0 工程初始化](phase-0-report.md) · [1 ELF 与身份](phase-1-report.md) · [2 安全策略](phase-2-report.md) · [3 进程契约](phase-3-report.md) · [4 自动化交付](phase-4-report.md) · [5 联合验收](phase-5-report.md)

[Design](design.md) · [Roadmap](../ROADMAP.md) · [Security](../SECURITY.md) · [Privacy review](release/privacy.md) · [Project mark](media/mark.svg)

[Changelog · 版本记录](../CHANGELOG.md) · [Release notes · 交付说明](release/README.md)
