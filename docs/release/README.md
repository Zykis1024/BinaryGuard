# BinaryGuard release notes · 交付说明

[Overview](../../README.md) · [Changelog](../../CHANGELOG.md) · [Review scope](privacy.md)

## v0.5.0 · Pre-release

The [original release](https://github.com/Zykis1024/BinaryGuard/releases/tag/v0.5.0) comes from [6ac71b3](https://github.com/Zykis1024/BinaryGuard/tree/6ac71b3ad375aca3874f95691a9303a98e3d7d5d). Select the archive for the Linux machine that runs BinaryGuard. Each host build supports both ELF targets. This is an unsigned candidate. Verify its origin independently before use.

| Linux host | Archive SHA-256 | Executable SHA-256 |
| --- | --- | --- |
| AMD64 | `6020a2c94c82682912c02115a5cb122602c3ab2450aa5765076dbfb015c615d1` | `6b1dd39b57c6fccf5d55edbfd7a7902341be851ac81c19c873c30ae123454742` |
| ARM64 | `59eacbb010355728fd5e233a81cd6107eed98d445275f8c076ab1a4d0645188b` | `2afab95a7d935707fd6f9f642f203f7d038c9be6b09866424f684111ea40f296` |

- Keep the four files for your architecture together. Check the outer archive and [inner checksums](../installation.md), then compare the tool digest against the matching [ModelShield lock](https://github.com/Zykis1024/ModelShield-CPP/tree/2281c01c79aafbdf0d320b50f518b66a8d372f65/contracts/binaryguard/v1).
- The original archives contain dependency notices. The project [license](../../LICENSE) and [third-party inventory](../../THIRD_PARTY.md) accompany the release separately as `LICENSE.txt` and `THIRD_PARTY.md`. Keep these with the original files. New packages built from main include both documents.
- CI builds can have the same version string and different bytes. Verify the exact revision and hashes. [Joint acceptance](../phase-5-report.md) covers the pinned tools only.

## 中文说明

v0.5.0 保留预发布状态。选择与运行主机匹配的归档，分别检查压缩包、内部清单和可执行文件摘要。两个工具均可静态审计 AMD64 与 ARM64 目标。发布方未对压缩包签名。

原始标签和八个附件保持不变，项目许可与第三方说明单独随附。请保留这些文件以及压缩包中的 notices 目录。开发分支的新包不能沿用旧工具锁或旧收据。正式接入时还须核对运行号、输入摘要、报告时效以及进程退出码。
