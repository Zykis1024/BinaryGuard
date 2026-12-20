![BinaryGuard · Linux 发布制品的 ELF 静态审计工具](docs/media/binaryguard.svg)

[English](README.md) · **简体中文** · [快速体验](#快速体验) · [安全策略](#每个程序的五项检查) · [命令参考](docs/commands.zh-CN.md) · [性能实验](#审计耗时) · [文档索引](docs/README.md)

**BinaryGuard** 用 C++20 和 LLVM 18 静态检查 Linux ELF 制品，全程不执行待检程序。[通用审计](docs/phase-6-report.md)可以比较构建版本和策略变更，单批最多检查 64 个程序并导出 SARIF。ModelShield v1 发布门禁单独核对两个程序的清单身份和五项角色规则。

**接入自己的 CMake 项目**。准备好下方开发镜像后，运行 `sh examples/standalone/demo.sh --docker`。独立样例会展示新增依赖如何触发拒绝。另见 [GitHub Action](action.yml) 和[工作流示例](examples/standalone/github-actions.yml)。新命令 `scan` 需要从 main 构建，原预发布包不包含该命令。

**同一个文件，换个发布位置就会被拒绝吗？** 会。推理服务允许依赖 `libm.so.6`，发布程序没有这项权限。打开[这份对照报告](experiments/phase-5/arm64/negative.json)，可以看到两个角色的 SHA-256 完全相同，只有发布端的依赖规则被拒绝。

| 程序 | SHA-256 前缀 | 依赖规则 | 其余四项 |
| --- | --- | --- | --- |
| `bin/modelshield-cli` | `2f7c57bf1cec` | **reject** | pass |
| `bin/modelshield-server` | `2f7c57bf1cec` | **pass** | pass |

[v0.5.0 预发布版](https://github.com/Zykis1024/BinaryGuard/releases/tag/v0.5.0) · [Linux CI](https://github.com/Zykis1024/BinaryGuard/actions/workflows/ci.yml) · [版本记录](CHANGELOG.md) · [交付说明](docs/release/README.md) · [Apache-2.0](LICENSE) · [安全反馈](SECURITY.md)

## 快速体验

在仓库根目录选择一种方式。演示会构建审计工具，并编译两份自有的 [C++ 样例](examples/inference.cpp)。无需模型、密钥、网关或另外两个仓库。

**macOS 或 Linux 使用 Docker**　首次构建镜像时下载工具链，演示容器以只读方式挂载源码并断网运行。

```sh
docker build -t binaryguard-dev:llvm18 - < Dockerfile
sh examples/quickstart.sh --docker
```

**Ubuntu 24.04 原生运行**　使用系统编译器与 GNU binutils。

```sh
sudo apt-get update
sudo apt-get install -y binutils cmake g++ python3 libssl-dev llvm-18-dev ninja-build nlohmann-json3-dev libzstd-dev zlib1g-dev
sh examples/quickstart.sh
```

[演示脚本](examples/audit_demo.py)逐项核对进程退出码与本次生成的报告。后两种结果都是预期行为。三组结果全部符合预期时，脚本才会成功退出。

```text
PASS    exit 0   2 files matched, 10 rules passed
REJECT  exit 1   libm.so.6 allowed for inference, denied for publisher
ERROR   exit 2   digest_mismatch, no artifact decisions
OK      3 fresh v1 reports verified
```

[保留并检查报告](docs/commands.zh-CN.md#使用本仓样例) · [macOS 原生构建](docs/commands.zh-CN.md#运行工程) · [只用 Python 复算](#审计耗时)

## 审计流程

![两份 ELF 都通过身份核验后才计算策略。通过、策略拒绝、输入或工具错误的退出码分别为 0、1、2。](docs/media/audit.svg)

| 命令 | 结果 |
| --- | --- |
| `inspect` | 读取单个 ELF，输出程序头、解释器、Build ID、动态依赖和 SHA-256。 |
| `verify` | 核对两个程序是否与交付清单匹配。身份核验与解析使用同一份字节快照。 |
| `check` | 在标准输出中解释每项规则。任一文件身份不符，整次检查在策略计算前停止。 |
| `audit` | 在新路径写入包含运行号、时间和输入摘要的 [v1 报告](contracts/v1/report.schema.json)。 |

**如何决定能否继续发布**　退出码 0 允许调用方继续核对报告与其他发布条件。退出码 1 拦截发布，保留十项完整判定。退出码 2 同样拦截发布，此时可能没有新报告，禁止复用旧文件。[进程与报告契约](docs/phase-3-report.md)

## 每个程序的五项检查

| 规则 | [ModelShield 策略](policies/modelshield-v1.json)要求 |
| --- | --- |
| PIE | 动态可执行文件有解释器，类型为 `ET_DYN`，同时带 PIE 标记。 |
| 完整 RELRO | 有效的 RELRO 范围位于加载段内，且启用立即绑定。 |
| NX 栈 | 只有一个 GNU 栈标记，权限恰为可读、可写。 |
| 搜索路径 | 不允许 RPATH 或 RUNPATH，空字符串也拒绝。 |
| 动态依赖 | 解释器与架构匹配，所有直接依赖都在对应角色的白名单内。 |

当前清单固定两个程序路径与角色。审计范围为 Linux AMD64 和 ARM64 的小端动态链接 ELF64。静态检查无法证明构建来源、运行时内存权限或程序没有漏洞。[支持范围与限制](docs/phase-1-report.md)

## 审计耗时

![同一 ARM64 主机审计 AMD64 两个程序的中位数和 P95 为 4.368 和 4.588 毫秒，审计 ARM64 两个程序为 3.988 和 4.074 毫秒。](docs/media/timings.svg)

实验使用 Apple M5 上的 Docker Linux ARM64 环境，审计两套真实 ModelShield 候选包。每个点包含一次进程启动、两个文件的读取、身份核验、策略判定、写入 tmpfs 报告和进程退出。两组各预热两次，**80 次正式测量全部成功**。横轴按各组的实测顺序排列。两套文件大小不同，这组数据不能用于比较两种 CPU 的性能。

在 Linux 或 macOS 上，仅需 Python 3.9+ 即可离线复核[性能记录](experiments/phase-4/linux-arm64.json)与[联合验收证据](experiments/phase-5/acceptance.json)。复核历史数据不会签发新的审计报告。

```sh
python3 -I tests/evidence.py
python3 -I tests/joint_record.py
```

[测量方法](docs/phase-4-report.md) · [绘图源码](tools/readme_chart.py) · [双架构策略矩阵](experiments/phase-2/matrix.json)

## 三仓如何配合

[ModelShield-CPP](https://github.com/Zykis1024/ModelShield-CPP) 提供最终 CLI、服务与交付清单。它的发布门禁把 BinaryGuard 报告与镜像及测试证据一起核验。[SecureLLM-Infra-Lab](https://github.com/Zykis1024/SecureLLM-Infra-Lab) 在运行时接收并转发请求。BinaryGuard 只参与交付检查，不接触模型权重、密钥或用户流量。

[三仓联合验收](docs/phase-5-report.md)覆盖 [AMD64](experiments/phase-5/amd64/receipt.json) 和 [ARM64](experiments/phase-5/arm64/receipt.json) 两套历史制品的静态审计，60 组真实配对请求仅在 ARM64 运行。新候选包需要重新审计。

[贡献指南](CONTRIBUTING.md) · [社区准则](CODE_OF_CONDUCT.md) · [第三方组件](THIRD_PARTY.md) · [公开前审查](docs/release/privacy.md) · [开发路线](ROADMAP.md)
