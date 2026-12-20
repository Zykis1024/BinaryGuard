# BinaryGuard 构建与命令参考

[中文首页](../README.zh-CN.md) · [文档索引](README.md) · [English guide](guide.md)

以下命令在仓库根目录执行。对外部制品运行前，先核验发布来源、清单、策略和审计工具。演示只编译仓库内的样例，生成的文件仅供静态检查。

## 通用 ELF 审计

Linux 运行 `sh examples/standalone/demo.sh`，macOS 准备好 Docker 开发镜像后加 `--docker`。通用入口支持单文件、批量、策略对照、构建对照和 SARIF。详见[独立 CMake 工程与 CI 接入](phase-6-report.md)。下面的双制品演示沿用 ModelShield v1 契约。

## 使用本仓样例

按[运行工程](#运行工程)准备 Linux 工具链，执行 `sh examples/quickstart.sh`。macOS 可用下文的开发镜像执行 `sh examples/quickstart.sh --docker`。Linux 容器运行阶段断网，临时构建和样例随容器退出清理。

默认演示会清理三组输入与报告。若想对照同一个文件在不同角色下的审计结果，在原生 Ubuntu 环境完成快速演示后，指定一个尚不存在的输出目录。

```sh
python3 -I examples/audit_demo.py --cli build/quickstart/binaryguard --output build/demo
cat build/demo/reports/reject.json
cat build/demo/reports/error.json
```

`pass` 保留两个角色各自的程序。`reject` 让两个角色使用相同的推理程序，并同步更新清单，只有发布端不允许依赖 libm.so.6。`error` 仅修改上一组的清单摘要。它会先被身份核验拦截，此时报告的 `artifacts` 为空。其他错误可能完全不生成报告。重复实验时请选择新的空路径。

## 检查现有制品

先按[运行工程](#运行工程)构建 Release。以下路径指向本地已准备好的交付目录。macOS 可直接读取 Linux 文件，命令不需要模型、密钥或运行中的服务器。

```sh
./build/release/binaryguard inspect dist/bin/modelshield-server
./build/release/binaryguard verify --manifest dist/artifacts.json
./build/release/binaryguard check --manifest dist/artifacts.json --policy policies/modelshield-v1.json
```

`inspect` 输出 JSON，包含程序头、解释器、GNU Build ID、动态依赖、文件字节数和 SHA-256。`verify` 以清单所在目录为根，核对两个目标。成功退出 0，失败退出 2 并在 stderr 输出原因。请使用无符号链接、无 `..` 的路径。支持范围、样例生成和结果解读见 [Phase 1 报告](phase-1-report.md)。

`check` 为每个程序检查 PIE、完整 RELRO、不可执行栈、动态库搜索路径和依赖白名单。全部通过返回 0，策略拒绝返回 1，两种情况都在 stdout 输出十项判定与原因。身份不符、策略无效或检查失败返回 2，错误写入 stderr。检查结果仅对本次制品和策略有效，不能用作正式发布授权。

[Phase 2 验收与复现](phase-2-report.md) · [策略文件](../policies/modelshield-v1.json) · [C++ 接口](../include/binaryguard/policy.hpp) · [双架构结果](../experiments/phase-2/matrix.json)

## 生成 v1 报告

由调用方为每次审计分配新运行号，在交付包外创建独立目录。以下示例在仓库根目录运行，假定已有 `dist/artifacts.json` 和两个程序。

```sh
out=$(mktemp -d build/audit.XXXXXXXX) || exit 2
run_id=$(python3 -I -c 'import secrets; print(secrets.token_hex(16))') || exit 2
./build/release/binaryguard audit --manifest dist/artifacts.json \
  --policy policies/modelshield-v1.json --run-id "$run_id" --output "$out/report.json"
```

退出 0 表示通过，1 表示策略拒绝，2 表示输入、工具或输出错误。前两种情况保留完整判定。错误时可能没有新报告。请同时核对本次退出状态、运行号、时效、摘要和报告内容。已有文件不会被替换。`check` 适合查看每项原因。

[Phase 3 验收与复现](phase-3-report.md) · [v1 报告格式](../contracts/v1/report.schema.json) · [跨仓验证记录](../experiments/phase-3/consumer.json)

## 运行工程

在仓库根目录执行。开发工具链使用 CMake 3.24 及以上、Ninja、支持 C++20 的编译器、LLVM 18、OpenSSL 3 及以上、nlohmann-json 3.11 及以上和 Python 3.9 及以上（测试）。详见 [Phase 0 实测与依赖记录](phase-0-report.md)。

**macOS 原生**　安装 Xcode Command Line Tools 和 Homebrew 后，补齐缺少的包。使用系统 Apple Clang 即可，无需切换全局编译器。

```sh
brew install cmake ninja llvm@18 openssl nlohmann-json python
./tools/check.sh
./build/release/binaryguard version
./build/release/binaryguard version --json
```

**Linux 容器**　Docker 构建只读取 Dockerfile。测试容器断网运行，项目挂载为只读，生成文件保存在宿主机的 `build/linux/`，与原生构建隔离。使用本地受信任的源码目录。

```sh
docker build -t binaryguard-dev:llvm18 - < Dockerfile
./tools/linux.sh
```

**Ubuntu 24.04 原生**　安装以下依赖后运行检查脚本。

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

最后一条使用宿主机的 Release CLI 复验容器生成的样例。可直接查看[已保存的结构化观测](../experiments/phase-1/observations.json)。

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

GitHub Actions 的 Release 作业也会生成相同结构的候选包。下载后先按[安装说明](installation.md)核对来源和文件摘要。
