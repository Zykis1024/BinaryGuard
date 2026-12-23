<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/wordmark-dark.svg">
    <img width="470" src="docs/media/wordmark.svg" alt="BinaryGuard">
  </picture>
</p>

<div align="center">

无需执行待检程序，即可检查 Linux ELF 的依赖和加固项，让不符合策略的制品在 CI 中停止发布。

**[快速体验](#快速体验)**　 · 　[在线演示](https://zykis1024.github.io/SecureLLM-Infra-Lab/?lang=zh#audit)　 · 　[文档](docs/README.md)　 · 　[English](README.md)

</div>

[![同一依赖在两种角色下产生不同判定，发布检查退出码为 1](docs/media/replay.gif)](https://zykis1024.github.io/SecureLLM-Infra-Lab/?lang=zh#audit)

<div align="center">

[复现脚本](examples/release_gate.sh)　 · 　[逐步解读](docs/tour.zh-CN.md)　 · 　[![CI](https://github.com/Zykis1024/BinaryGuard/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Zykis1024/BinaryGuard/actions/workflows/ci.yml)

</div>

## 同一份 ELF，为什么只有一项检查失败？

把同一个文件分别放在推理服务和发布工具的位置。两份文件的 SHA-256 相同，但只有推理服务允许依赖 `libm.so.6`。[查看 ARM64 审计报告](experiments/phase-5/arm64/negative.json)

| 程序 | SHA-256 前缀 | 依赖规则 | 其余四项 |
| --- | --- | --- | --- |
| `bin/modelshield-cli` | `2f7c57bf1cec` | **reject** | pass |
| `bin/modelshield-server` | `2f7c57bf1cec` | **pass** | pass |

## 快速体验

在仓库根目录选择一种方式。演示会构建审计工具，并编译两份自有的 [C++ 样例](examples/inference.cpp)。无需模型、密钥、网关或另外两个仓库。

**macOS 或 Linux 使用 Docker**　首次构建镜像时下载工具链，演示容器以只读方式挂载源码并断网运行。

```sh
docker build -t binaryguard-dev:llvm18 - < Dockerfile
sh examples/quickstart.sh --docker
```

<details>
<summary><strong>直接在 Ubuntu 24.04 上运行</strong></summary>

**Ubuntu 24.04 原生运行**　使用系统编译器与 GNU binutils。

```sh
sudo apt-get update
sudo apt-get install -y binutils cmake g++ python3 libssl-dev llvm-18-dev ninja-build nlohmann-json3-dev libzstd-dev zlib1g-dev
sh examples/quickstart.sh
```

</details>

<details>
<summary>查看三份报告的预期输出</summary>

```text
PASS    exit 0   2 files matched, 10 rules passed
REJECT  exit 1   libm.so.6 allowed for inference, denied for publisher
ERROR   exit 2   digest_mismatch, no artifact decisions
OK      3 fresh v1 reports verified
```

</details>

## 接入 CI

上面的演示会检查三种预期结果并成功退出。要让脚本把真实拒绝码传给调用方，构建好镜像后运行下方命令。它会按预期以 **1** 退出，模拟中止发布，不上传制品。

```sh
sh examples/release_gate.sh --docker
```

[GitHub Action](action.yml) · [SARIF 工作流](examples/standalone/github-actions.yml) · [命令参考](docs/commands.zh-CN.md)

## 每个程序的五项检查

[双制品策略](policies/modelshield-v1.json)检查 PIE、完整 RELRO、NX 栈、搜索路径和直接依赖。仅覆盖 Linux AMD64 与 ARM64 的小端动态链接 ELF64。[规则与限制](docs/tour.zh-CN.md#每个程序的五项检查) · [LLVM 与 CMake](docs/ir-evidence.md)

## 审计耗时

![同一 ARM64 主机审计 AMD64 两个程序的中位数和 P95 为 4.368 和 4.588 毫秒，审计 ARM64 两个程序为 3.988 和 4.074 毫秒。](docs/media/timings.svg)

实验使用 Apple M5 上的 Docker Linux ARM64 环境，审计两套真实 ModelShield 候选包。每个点包含一次进程启动、两个文件的读取、身份核验、策略判定、写入 tmpfs 报告和进程退出。两组各预热两次，**80 次正式测量全部成功**。横轴按各组的实测顺序排列。两套文件大小不同，这组数据不能用于比较两种 CPU 的性能。

[实验方法](docs/phase-4-report.md) · [历史预发布版 v0.5.0](https://github.com/Zykis1024/BinaryGuard/releases/tag/v0.5.0) · 使用 `scan` 请从主线构建。

---

[安全政策](SECURITY.md) · [贡献指南](CONTRIBUTING.md) · [Apache-2.0](LICENSE) · [第三方材料](THIRD_PARTY.md)

<div align="center">

[01 安全网关](https://github.com/Zykis1024/SecureLLM-Infra-Lab)　 / 　[02 模型加载](https://github.com/Zykis1024/ModelShield-CPP/blob/main/README.zh-CN.md)　 / 　**03 制品审计**

</div>
