# Phase 0 · 工程初始化与开发环境

这一版用于验证工具链。CLI 支持 `version`、`version --json`、`--help`。不接受审计请求，不生成报告，不授权发布。CMake 项目版本是唯一版本来源，生成头文件和 CLI 使用同一个值。

## 工程入口

| 入口 | 作用 |
|---|---|
| [CMakeLists.txt](../CMakeLists.txt) 与 [预设](../CMakePresets.json) | 核心静态库、命令行、样例、测试目标。项目代码启用严格告警，第三方头文件按系统头处理 |
| [核心接口](../include/binaryguard/core.hpp) 和 [实现](../src/core.cpp) | 借用内存中的只读字节。用 EVP 计算 SHA-256，用 LLVM Object 识别样例格式，用 JSON 库生成版本信息 |
| [命令行](../app/main.cpp) | 区分标准输出和错误输出。未知命令、缺参和多余参数返回 2 |
| [检查脚本](../tools/check.sh) 与 [容器入口](../tools/linux.sh) | 同一套 CMake 预设，原生与 Linux 构建目录分离 |
| [CI](../.github/workflows/ci.yml) | push 到 main、拉取请求和手动触发三套独立构建。仓库内容只读，不保留 checkout 凭据 |

## 依赖与取舍

| 组件 | macOS ARM64 | Ubuntu 24.04 ARM64 | 用途 |
|---|---|---|---|
| C++20 | Apple Clang 21.0.0 | GCC 13.3.0 | 编译应用与测试 |
| CMake / Ninja | 4.5.1 / 1.13.2 | 3.28.3 / 1.11.1 | 配置和构建 |
| LLVM Object | 18.1.8 | 18.1.3 | 识别本仓样例对象格式 |
| OpenSSL Crypto | 4.1.1 | 3.0.13 | EVP 单次摘要 |
| nlohmann-json | 3.12.0 | 3.11.3 | 版本信息序列化与解析 |

安装步骤见 [命令参考](commands.zh-CN.md)。LLVM 主版本限定为 18，容器基础镜像按摘要固定。Homebrew 与 APT 包来自各自仓库，表格记录本轮实测版本。重建时补丁版本可能变化，尚未做字节级可复现构建验收。

Ubuntu 包版权文件记录的主要库许可为 LLVM 的 Apache-2.0 WITH LLVM-exception、OpenSSL 的 Apache-2.0、nlohmann-json 的 Expat/MIT。当前未分发工具二进制。交付发行包前还需核对实际静态链接内容、传递依赖及随包许可文件。

首次 Linux 构建遇到下载中断，开发镜像增加了 APT 缓存挂载和重试。随后 CMake 发现 LLVMSupport 的链接接口依赖 ZLIB 和 zstd。最小安装没有自动带入开发包，在镜像与 CI 中显式安装 `zlib1g-dev` 和 `libzstd-dev` 后通过。Ubuntu 的开发库版本分别为 1.3 与 1.5.5。

## 验收方法

- [核心测试](../tests/core.cpp)覆盖空输入、abc、包含 NUL 的二进制数据三组已知摘要，读取自有样例文件而不执行，检查空文件、文本、截短的 ELF 魔数及 JSON 类型。读取阶段显式消费 LLVM 错误对象，解析结果的生命周期不超过输入缓冲区。
- [CLI 测试](../tests/cli.cmake)通过独立进程验证版本、机器可读输出、帮助、缺参、多参及尚未实现的 audit。测试检查精确退出码和两个输出流，Release 下也执行断言逻辑。
- [反向对照](../tests/failure-control.cmake)单独创建一个预期版本故意错误的 CTest 工程。只有实际返回 8 且日志明确指向版本不符时才算验证成功。它不修改主测试集，也不计入通过数。
- sanitize 给项目目标启用 ASan 和 UBSan，出现错误即停止。预编译的第三方库未重新插桩。macOS 上识别 Mach-O 只用于检查 LLVM 是否正常工作，首版正式审计目标仍是 Linux ELF。

## 运行记录

同一套 10 项测试在每个预设内各执行一次。用秒级壁钟计时，包含配置、编译、测试、打印版本以及 Debug 的反向对照。Linux 还包含启动测试容器的时间。工具安装与构建开发镜像的时间不计入。

| 平台 | Debug | Release | ASan + UBSan |
|---|---|---|---|
| Linux ARM64 | 10/10，约 2 s | 10/10，约 2 s | 10/10，约 6 s |
| macOS ARM64 | 10/10，约 4 s | 10/10，约 3 s | 10/10，约 3 s |

两个平台的反向对照均捕获了预期的退出码 8。Linux 首轮成功配置沿用了先前已探测编译器的 Debug 目录。上述单次测量仅用于估算开发反馈时间。用 readelf 独立确认 Linux 样例为 ELF64 AArch64。安装后的 Linux CLI 输出 `binaryguard 0.1.0`，执行 `audit --output …` 返回 2，未产生报告文件。

## 下一阶段 · Phase 1 ELF 解析与制品身份验证

用自有发布端和服务端样例构建 AMD64、ARM64 的 strip 前后对照。从同一份只读字节快照读取机器类型、解释器、GNU Build ID 和动态依赖，核对文件大小与 SHA-256。用 GNU readelf 和独立摘要工具交叉验证。覆盖路径越界、符号链接、缺件、重复记录、长度和架构错配等失败输入，分别标记交叉解析与原生运行证据。
