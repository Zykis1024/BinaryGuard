# Phase 4 · 自动化验收与版本交付

BinaryGuard 0.5.0 在发布流程中增加了异常回归、性能复算、Linux 打包和干净系统复验。正式工具锁、镜像核对和网关实测仍属于 Phase 5。

## 测试范围

| 环境 | Debug | Release | ASan 与 UBSan |
|---|---:|---:|---:|
| macOS ARM64 | 17/17 | 17/17 | 17/17 |
| Linux ARM64 容器 | 21/21 | 21/21 | 21/21 |

[资源边界测试](../tests/limits.py)覆盖空文档、128 KiB 上限与超限、重复字段、非法嵌套和截断输入。Linux 额外对自有程序做七种长度变化，包含超出 128 MiB 的稀疏文件。清单中的长度另测负数、零、布尔、浮点、超限和整数溢出。最后恢复原程序，将清单和策略填充至上限，要求再次通过并绑定新摘要。

[进程内回归](../tests/audit_cycles.cpp)把可用文件描述符上限降至最多 48。每轮先对损坏清单写出错误报告，再尝试写入同一路径并确认被拒绝，最后清理输出。共 128 轮、256 次库调用。该测试能发现持续累积的句柄泄漏。配合 Phase 3 的短写、并发竞争与符号链接测试检查异常清理。消毒器覆盖项目自身的编译目标，未对所有系统依赖重新插桩。

## 性能实验

实测环境为 Apple M5 上的 Docker Linux ARM64，容器可见 10 个逻辑 CPU，内核为 7.0.14-linuxkit。使用同一个去除符号的 Linux ARM64 Release 工具读取 ModelShield 两个真实候选目录，两个程序为一组。输入来自只读挂载，报告写入 tmpfs。表中架构是被检查文件的架构。没有执行这些文件，也没有测量 AMD64 主机的原生耗时。

| 目标 | 两文件总字节 | 预热 | 正式次数 | 中位数 | P95 | 峰值 RSS | 失败 |
|---|---:|---:|---:|---:|---:|---:|---:|
| AMD64 | 7447984 | 2 | 40 | 4.368 ms | 4.588 ms | 16648 KiB | 0 |
| ARM64 | 6366288 | 2 | 40 | 3.988 ms | 4.074 ms | 15596 KiB | 0 |

- [计时程序](../tools/measure_process.cpp)从轻量 C++ 父进程调用 fork 前计时，到 wait4 回收独立 CLI 后停止。含启动、文件读取、身份核对、策略、报告写入和退出。由 Linux wait4 逐进程取得最大常驻内存，排除 Python 验证器的高内存基线。
- [驱动程序](../tools/measure.py)每轮轮换两个目标的先后次序。每次使用独立运行号，计时结束后严格验证报告。预热单列。P95 取升序第 38 项，峰值取 40 次最大值，失败会非零退出。输入大小与内容不同，结果不用于推断 CPU 架构优劣或持久化磁盘性能。
- [原始数据](../experiments/phase-4/linux-arm64.json)含完整时间、内存、文件长度和摘要。[独立复算](../tests/evidence.py)重新核对两架构清单及四个程序与 Phase 3 记录的一致性，并重算样本统计。

复测时 `PACKAGE_DIR` 指向本地构建生成的可信目录，目录内仅有一套当前主机架构的候选包及配套记录。

```sh
python3 -I tests/evidence.py
./tools/measure.sh "$PACKAGE_DIR" ../ModelShield-CPP/build/phase8-linux/dist \
  ../ModelShield-CPP/dist > build/new-samples.json
python3 -I tests/evidence.py build/new-samples.json
```

## 版本交付与核验

按 [命令参考](commands.zh-CN.md) 准备工具链。先用 `./tools/check.sh` 和 `./tools/linux.sh` 跑三种构建，再执行 `./tools/candidate.sh`。本地脚本从 git archive 构建。CI 在 Ubuntu 24.04 的 AMD64 runner 上构建。两条流程共用同一套[打包](../tools/package.py)和[复验](../tools/runtime.py)逻辑。

1. 检查最终工具的 PIE、完整 RELRO、不可执行栈及搜索路径。采集 GNU Build ID、动态依赖、构建包版本、源提交及策略和 schema 摘要。只对本仓受信任工具运行 ldd。
2. 在 strip 前后审计同一对 AMD64、ARM64 样例清单。归档内包含 CLI、策略、报告格式、构建记录、安装说明、依赖声明与逐文件 SHA-256。归档固定顺序、属主、权限与时间，同一份暂存内容连续归档两次并逐字节核对。这不能保证不同工具链重新编译后字节相同。
3. 在固定摘要、断网、只读的 Ubuntu 24.04 基础镜像中解包。验证外部压缩包摘要、内部清单、构建记录和工具摘要后复测。再次检查输入清单摘要、十项判定及报告绑定。
4. 错误压缩包摘要、错误工具摘要分别触发测试包装器的 77、78。在临时容器单独遮蔽 libstdc++.so.6，要求加载器返回 127 并明确指出 BinaryGuard 缺少该库。以上均为测试环境状态码，CLI 契约仍为 0、1、2。

[安装说明](installation.md)区分归档和可执行文件摘要。每个包另附构建 JSON、归档 SHA-256 与验收 JSON。使用前还须独立确认来源。包和报告均未签名。候选包通过测试不等同于 ModelShield 已批准发布。
