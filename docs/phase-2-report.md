# Phase 2 · 二进制安全策略引擎

BinaryGuard 0.3.0 已对 ModelShield 0.0.9 两套历史候选执行只读策略检查。AMD64、ARM64 各有一个发布程序和一个推理服务，每个程序五项均通过。本次结果为 `mode=check`，不带正式审计运行号、时间戳或发布授权。ModelShield 工具锁未改动。

## 复验现有制品

在仓库根目录构建 Release，指定含有 `artifacts.json` 和两个最终 ELF 的候选目录。使用受信任的策略文件和不含符号链接或父目录跳转的路径。

```sh
./tools/check.sh release
./build/release/binaryguard check --manifest dist/artifacts.json --policy policies/modelshield-v1.json
```

[策略副本](../policies/modelshield-v1.json)与 [ModelShield v1 契约](https://github.com/Zykis1024/ModelShield-CPP/tree/66ba940cd6c0f1a8fd0ab9a8005967b60bc0ca68/contracts/binaryguard/v1)中的 policy.json 逐字节一致。测试锁定原始 SHA-256 为 `2552f0389627e406b818d3678f148207ea9e3a32baf2208bb51f193b7b073cf0`。CLI 也可接受符合相同结构的其他策略。调用方负责策略来源和批准的摘要。

| 退出码 | 结果 | 输出 |
|---|---|---|
| 0 | 两个程序全部通过 | stdout 单份 JSON，decision 为 pass |
| 1 | 至少一项不符合策略 | stdout 保留两个程序的十项结论，每项含 decision 和 reason |
| 2 | 身份错配、策略错误、输入不完整或处理失败 | 不签发判定，stderr 说明原因 |

## 从文件到结论

[清单验证](../src/identity.cpp)与 Phase 1 的 verify 共用代码。程序只读入一次，身份核对与策略检查使用同一个快照解析出的数据。两个程序都通过身份验证后才计算规则。这样即使第一个程序不符合策略，第二个文件的摘要错误也会使整次检查返回 2。

[ELF 读取器](../src/elf.cpp)采集动态表标志和搜索路径标签。[策略引擎](../src/policy.cpp)将规则计算与文件访问分离，按路径固定角色，逐条判定后再汇总。两个程序按路径排序。重复检查或改变程序、规则、依赖的输入顺序不改变逐项判定。清单与策略摘要仍按各自原始字节计算。

| 规则 | 通过条件 | 拒绝示例 |
|---|---|---|
| elf.pie | 动态可执行文件已有解释器，类型为 ET_DYN 且 DF_1_PIE 置位 | 只有 DYN 类型，缺少 PIE 标记 |
| elf.full_relro | 非空 PT_GNU_RELRO 区间落在一个 PT_LOAD 内，同时具有 DT_BIND_NOW、DF_BIND_NOW 或 DF_1_NOW 之一 | 有 RELRO 但延迟绑定，或立即绑定却缺少区间 |
| elf.nx_stack | 唯一 PT_GNU_STACK 的权限恰为 RW | 缺标记、可执行或权限不符合要求 |
| elf.no_search_path | 没有 DT_RPATH 和 DT_RUNPATH | 即使路径字符串为空也拒绝 |
| elf.dependencies | 解释器路径匹配架构，每个 NEEDED 名称属于公共、该角色附加或该架构加载器集合 | 外来加载器、未获准的库、发布端依赖 libm.so.6 |

重复且本应唯一的关键段或动态标签是输入错误。策略必须精确覆盖五项规则、两种架构、两个程序，拒绝重复键、未知字段、通配符或路径形式的库名。构建属性检查不验证运行时内存权限，不递归解析系统依赖，也不证明软件来源或程序无漏洞。

## 实验与证据

- [ARM64 实测](../experiments/phase-2/modelshield-arm64.json)和 [AMD64 实测](../experiments/phase-2/modelshield-amd64.json)来自候选提交 `277a0132b3cfb487336fd7302d820a7e9f14acbd`。macOS ARM64 上的 BinaryGuard 读取 Linux ELF，未运行模型服务、模型权重或网关。归档 JSON 仅整理了缩进和键顺序。
- [规则单测](../tests/policy.cpp)使用结构化输入单独验证三种立即绑定标志、区间覆盖、缺失栈声明、重复段、加载器和角色差异。无效策略测试覆盖 16 种输入。
- [链接实验](../tests/policy_matrix.py)在 Linux ARM64 上原生构建 ARM64、交叉构建 AMD64。使用 GCC 13.3 和 GNU binutils 2.42。每次从 strip 后的文件通过 GNU readelf 和 sha256sum 生成匹配的测试清单，移除样例执行权限。只运行检查器。
- [双架构矩阵](../experiments/phase-2/matrix.json)每个架构 12 组，每组两种角色，共 240 个基础规则判定。每架构 29 项按预期拒绝，两架构原因一致。基线全部通过，组合违规样例的两个角色均保留全部五项拒绝。附加的顺序、重复、策略收紧和摘要错配实验单独执行，不计入该数量。
- 角色实验最初只给发布端加入数学库链接选项，链接器移除了未用的依赖，readelf 证实文件中没有 libm。最终用同一个实际引用数学库的样例填充两个角色，先断言 SHA-256 相同且依赖存在，再验证仅发布端被拒绝。另收紧推理端策略，确认附加白名单来自策略文件。
- macOS ARM64 的 Debug、Release、ASan/UBSan 各通过 13 项 CTest，Linux ARM64 各通过 17 项。Linux 独有测试需要 GNU 工具和本机编译器。GitHub Actions 的 AMD64 Release 任务另用安装后的 CLI 复跑双架构矩阵并与归档比较。

按 [命令参考](commands.zh-CN.md#用自己的样例复跑双架构对照)准备本地开发镜像与交叉编译镜像。执行 `./tools/policy-matrix.sh` 即可在断网容器中复验，不依赖 ModelShield 仓库。

## 下一阶段 · Phase 3 v1 审计报告与进程契约

实现 `audit` 命令、运行号与时间戳绑定、正式报告字段、排他输出和中断清理。让 ModelShield 的现有验证器交叉检查通过、拒绝、工具错误、过期、重放、缺项与摘要错配。正式发行工具完成来源和摘要核对后再更新消费方工具锁。
