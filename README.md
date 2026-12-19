# BinaryGuard

BinaryGuard 的目标是在发布前回答两个问题。送审的 Linux 可执行文件与交付清单一致吗？最终程序满足团队约定的构建策略吗？

**当前进度**　Phase 0 已建立 C++20 核心库、命令行、样例和构建测试。版本为 `0.1.0`。当前仅提供版本与帮助命令。`audit` 尚未实现，调用返回 2，机器可读版本信息中 `audit_available` 为 false。请勿将本版本填入 ModelShield 的正式工具锁。

[设计与接口](docs/design.md) · [分阶段实施方案](ROADMAP.md)

## 运行工程

在仓库根目录执行。开发工具链使用 CMake 3.24 及以上、Ninja、支持 C++20 的编译器、LLVM 18、OpenSSL 3 及以上和 nlohmann-json 3.11 及以上。详见 [Phase 0 实测与依赖记录](docs/phase-0-report.md)。

**macOS 原生**　安装 Xcode Command Line Tools 和 Homebrew 后，补齐缺少的包。使用系统 Apple Clang 即可，无需切换全局编译器。

```sh
brew install cmake ninja llvm@18 openssl nlohmann-json
./tools/check.sh
./build/release/binaryguard version
./build/release/binaryguard version --json
```

**Linux 容器**　Docker 构建只读取 Dockerfile。测试容器断网运行，项目挂载为只读，生成文件保存在宿主机的 `build/linux/`，与原生构建隔离。使用本地受信任的源码目录。

```sh
docker build -t binaryguard-dev:llvm18 - < Dockerfile
./tools/linux.sh
```

**Ubuntu 24.04 原生**　安装以下依赖后使用与 macOS 相同的检查脚本。

```sh
sudo apt-get update
sudo apt-get install -y binutils cmake g++ libssl-dev llvm-18-dev ninja-build nlohmann-json3-dev libzstd-dev zlib1g-dev
./tools/check.sh
```

两个脚本都默认依次检查 debug、release、sanitize，也可指定单个预设，例如 `./tools/linux.sh sanitize`。可通过 `BG_JOBS` 设置原生构建并行度，默认 2。手工调试时可单独运行以下命令。

```sh
cmake --preset debug
cmake --build --preset debug
ctest --preset debug
```

## 三个仓库如何配合

```text
构建与交付
ModelShield-CPP → 最终 CLI、服务、清单 ──→ BinaryGuard
      │                                    │
      └── 校验镜像、验收记录和审计报告 ←───┘
                       │
              用同一份制品联合复验

运行时
客户端 → SecureLLM-Infra-Lab → ModelShield HTTP → 本地模型
```

BinaryGuard 只参与交付检查。它静态读取文件，不执行待检程序，不处理用户流量、模型权重或密钥。ModelShield 控制发布决策。网关负责请求认证、内容策略与转发。

## 后续正式审计的验收目标

1. 从最终 ELF 独立读取文件身份和构建属性，识别与清单不符的文件。
2. 对两个目标分别执行五项策略，支持通过、策略拒绝、输入或工具失败三种结果。
3. 让 ModelShield 原有验证器接受本次真实运行报告，拒绝过期、错配或不完整的报告。
4. 对同一候选包复跑网关联调，分别保存工具版本、制品摘要、审计结论与联调结果。

检查范围限于指定文件和构建属性。通过检查不代表程序没有漏洞，也无法替代构建来源证明、模型签名验证或运行时访问控制。
