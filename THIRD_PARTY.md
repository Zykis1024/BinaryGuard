# BinaryGuard · Third-party software / 第三方组件

The project code uses [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Third-party licenses and notices remain applicable to their respective components.

| 组件 | 用途与范围 | 核对依据 |
| --- | --- | --- |
| [LLVM 18](https://llvm.org/LICENSE.txt) | Object 库及其链接依赖，用于读取 ELF | Apache-2.0 WITH LLVM-exception，附 llvm-18-dev 版权文件，保留其中列出的其他许可 |
| [nlohmann/json](https://json.nlohmann.me/home/license/) | 头文件编入 CLI，读写清单、策略与报告 | MIT，附 nlohmann-json3-dev 版权文件 |
| [OpenSSL 3+](https://openssl-library.org/source/license/) | Crypto 库，Linux 候选包依赖系统 libcrypto | Apache-2.0，附 libssl-dev 版权文件 |
| Ubuntu 运行环境 | libc6、libstdc++6、libgcc-s1、libssl3t64、libtinfo6、zlib1g、libzstd1 等 | 区分构建环境与实际动态依赖，检查 build.json 和系统包版权文件 |

## Delivery review · 交付复核

- tools/package.py 在新 Linux 压缩包根目录写入 LICENSE 与 THIRD_PARTY.md，在 notices 目录收集上述开发包的版权文件和 Apache-2.0 正文。SHA256SUMS 覆盖这些文件。历史 v0.5.0 预发布附件保留原内容。
- CMake、Ninja、GNU 工具链、Python、jsonschema、Docker 和 CI 检查工具用于构建、交叉验证和测试。审计对象、模型及网关不随 CLI 分发。
- 变更编译器、静态链接选项或目标系统时，重新核对编入的组件、运行时依赖、许可例外、版权文件与对应源码要求。发布前分别检查两个架构的实际归档。

Keep the full notices directory with the package. Check bundled code, linked libraries and applicable redistribution requirements against each target build before distribution.
