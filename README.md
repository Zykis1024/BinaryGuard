# BinaryGuard

BinaryGuard 的目标是在发布前回答两个问题。送审的 Linux 可执行文件与交付清单一致吗？最终程序满足团队约定的构建策略吗？

[Apache-2.0](LICENSE) · [第三方组件](THIRD_PARTY.md) · [贡献指南](CONTRIBUTING.md) · [安全反馈](SECURITY.md) · [公开前审查](docs/release/privacy.md)

**当前进度**　Phase 5 三仓联合验收。ModelShield 已锁定 BinaryGuard 0.5.0 的两种 Linux 主机版本。两套原始候选包均通过正式审计，ARM64 复用原镜像完成 60 对推理。网关固定提交的测试套件通过 1,506 项。

[三仓报告与复现](docs/phase-5-report.md) · [ARM64 联合收据](experiments/phase-5/arm64/receipt.json) · [AMD64 静态收据](experiments/phase-5/amd64/receipt.json)

用 `python3 -I tests/joint_record.py` 离线检查已归档的报告、文件身份与配对数据。新发布必须执行新审计。

[Phase 4 验收报告](docs/phase-4-report.md) · [安装与校验](docs/installation.md) · [原始测量](experiments/phase-4/linux-arm64.json)

[设计与接口](docs/design.md) · [分阶段实施方案](ROADMAP.md)

## 检查现有制品

先按下方说明构建 Release。以下路径指向本地已准备好的交付目录。macOS 可直接读取 Linux 文件，命令不需要模型、密钥或运行中的服务器。

```sh
./build/release/binaryguard inspect dist/bin/modelshield-server
./build/release/binaryguard verify --manifest dist/artifacts.json
./build/release/binaryguard check --manifest dist/artifacts.json --policy policies/modelshield-v1.json
```

`inspect` 输出 JSON，包含程序头、解释器、GNU Build ID、动态依赖、文件字节数和 SHA-256。`verify` 以清单所在目录为根，核对两个目标。成功退出 0，失败退出 2 并在 stderr 输出原因。请使用无符号链接、无 `..` 的路径。支持范围、样例生成和结果解读见 [Phase 1 报告](docs/phase-1-report.md)。

`check` 为每个程序检查 PIE、完整 RELRO、不可执行栈、动态库搜索路径和依赖白名单。全部通过返回 0，策略拒绝返回 1，两种情况都在 stdout 输出十项判定与原因。身份不符、策略无效或检查失败返回 2，错误写入 stderr。检查结果仅对本次制品和策略有效，不能用作正式发布授权。

[Phase 2 验收与复现](docs/phase-2-report.md) · [策略文件](policies/modelshield-v1.json) · [C++ 接口](include/binaryguard/policy.hpp) · [双架构结果](experiments/phase-2/matrix.json)

## 生成 v1 报告

由调用方为每次审计分配新运行号，在交付包外创建独立目录。以下示例在仓库根目录运行，假定已有 `dist/artifacts.json` 和两个程序。

```sh
out=$(mktemp -d build/audit.XXXXXXXX) || exit 2
run_id=$(openssl rand -hex 16) || exit 2
./build/release/binaryguard audit --manifest dist/artifacts.json \
  --policy policies/modelshield-v1.json --run-id "$run_id" --output "$out/report.json"
```

退出 0 表示通过，1 表示策略拒绝，2 表示输入、工具或输出错误。前两种情况保留完整判定。错误时可能没有新报告。请同时核对本次退出状态、运行号、时效、摘要和报告内容。已有文件不会被替换。`check` 适合查看每项原因。

[Phase 3 验收与复现](docs/phase-3-report.md) · [v1 报告格式](contracts/v1/report.schema.json) · [跨仓验证记录](experiments/phase-3/consumer.json)

## 运行工程

在仓库根目录执行。开发工具链使用 CMake 3.24 及以上、Ninja、支持 C++20 的编译器、LLVM 18、OpenSSL 3 及以上、nlohmann-json 3.11 及以上和 Python 3.9 及以上（测试）。详见 [Phase 0 实测与依赖记录](docs/phase-0-report.md)。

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
sudo apt-get install -y binutils cmake g++ python3 libssl-dev llvm-18-dev ninja-build nlohmann-json3-dev libzstd-dev zlib1g-dev
./tools/check.sh
```

两个脚本都默认依次检查 debug、release、sanitize，也可指定单个预设，例如 `./tools/linux.sh sanitize`。可通过 `BG_JOBS` 设置原生构建并行度，默认 2。手工调试时可单独运行以下命令。

```sh
cmake --preset debug
cmake --build --preset debug
ctest --preset debug
```

## 用自己的样例复跑双架构对照

先完成上面的 Linux 容器构建。以下命令生成两种架构、两个角色在 strip 前后的八个文件，用 GNU 工具独立比对。脚本要求输出目录尚不存在。重复实验时传入新目录名，例如 `./tools/compare.sh second`。

```sh
docker build -t binaryguard-cross:llvm18 - < tools/Dockerfile.cross
./tools/compare.sh
python3 -I tests/identity.py build/release/binaryguard replay --dest build/linux/comparison
```

最后一条使用宿主机的 Release CLI 复验容器生成的样例。可直接查看[已保存的结构化观测](experiments/phase-1/observations.json)。

复用上面的交叉编译镜像可以独立运行策略实验。下列脚本临时编译自有样例，核对规则结论与退出码，结果中只列出各样例被拒绝的规则及原因。空对象表示五项均通过。

```sh
./tools/policy-matrix.sh >build/policy-matrix.json
cmp build/policy-matrix.json experiments/phase-2/matrix.json
```

## 生成 Linux 发行候选

准备好上面的开发镜像与交叉编译镜像后，在干净的 Git 工作区运行。脚本从当前提交的源码归档重新构建，在 `build/delivery/` 下生成独立目录。包名中的架构指运行 BinaryGuard 的 CPU。每个包都支持审计两种架构的 ELF。首次验证可能需要拉取固定摘要的 Ubuntu 24.04 镜像。

```sh
./tools/candidate.sh
python3 -I tests/evidence.py
```

GitHub Actions 的 Release 作业也会生成相同结构的候选包。下载后先按[安装说明](docs/installation.md)核对来源和文件摘要。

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

## 正式审计的验收目标

1. 从最终 ELF 独立读取文件身份和构建属性，识别与清单不符的文件。
2. 对两个目标分别执行五项策略，支持通过、策略拒绝、输入或工具失败三种结果。
3. 让 ModelShield 原有验证器接受本次真实运行报告，拒绝过期、错配或不完整的报告。
4. 对同一候选包复跑网关联调，分别保存工具版本、制品摘要、审计结论与联调结果。

检查范围限于指定文件和构建属性。通过检查不代表程序没有漏洞，也无法替代构建来源证明、模型签名验证或运行时访问控制。
