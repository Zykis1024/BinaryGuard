# Phase 3 · v1 审计报告与进程契约

BinaryGuard 0.4.0 在 macOS 上读取两套真实 Linux 制品，ModelShield 原版消费方接受了各自的新报告。测试使用内存中的工具版本和摘要，正式锁仍为 `null`。本次未签发发布收据，未执行镜像和网关联调。

## 进程行为

[命令示例](commands.zh-CN.md#生成-v1-报告)中的四个参数各传一次，顺序任意。门禁使用绝对路径、私有工作目录和新生成的 16 字节随机数。工具只接受 32 个小写十六进制字符。调用方负责检查运行号的新鲜性，并拒绝复用旧报告。

| 退出码 | 文件内容 | 调用方动作 |
|---|---|---|
| 0 | `pass`，两份程序身份和十项判定全部通过 | 继续验证当前报告和其余发布条件 |
| 1 | `reject`，仍包含两份身份和十项判定 | 拦截，使用相同输入运行 `check` 查看原因 |
| 2 | 两个输入文档可完整读取，但策略解析、清单校验或程序核验失败时，写 `error` 和空数组 | 拦截，检查 stderr |
| 2 或进程异常 | 参数无效、缺少文档、写入失败、输出已存在等情况可能没有新报告 | 拦截，禁止回退到上次报告 |

`audit` 不向 stdout 输出数据。报告只包含 [v1 schema](../contracts/v1/report.schema.json) 指定的字段。工具在写入前检查报告不超过 128 KiB，单调时钟耗时小于 120 秒。消费方必须对整个子进程执行超时，包括阻塞 I/O，并检查整数 Unix 秒满足 `0 < start <= created_at <= end <= start + 120`。

## 实现与故障边界

- [读取和验证](../src/identity.cpp)对清单与策略分别只读取一次。解析和 SHA-256 使用同一份原始字节。即便 JSON 语义相同，重排字段后也要绑定新的摘要。
- [策略引擎](../src/policy.cpp)对两个已核验的程序计算同一份结构化结果。`check` 保留原因，[audit](../src/audit.cpp) 仅输出规则结论。任一身份错误都会舍弃所有逐项结果。
- [输出实现](../src/snapshot.cpp)逐级打开目录，拒绝符号链接和 `..`。沿输出目录的祖先比较设备号与 inode，阻止向清单目录及其子目录写入。父目录必须已存在，建议使用独立的私有目录。macOS 环境使用解析后的物理路径。
- 在目标目录独占创建随机临时文件，权限为 `0600`。循环处理短写，执行 `fsync` 并检查关闭结果，最后用 `linkat` 发布到新文件名。文件系统须支持硬链接。目标已存在时不覆盖。正常返回与异常退出路径均尝试清理临时名。
- 在发布窗口延迟处理 INT、TERM、HUP。强制终止、断电或清理本身失败仍可能遗留临时文件。未同步父目录，不承诺断电持久性。调用方须隔离可写目录，并在进程结束后检查退出码和完整报告。该机制不防御已控制宿主机或可并发篡改目录的进程。

## 独立复测

按 [命令参考](commands.zh-CN.md) 准备依赖和两套本地镜像后，在仓库根目录执行。

```sh
./tools/check.sh
./tools/linux.sh
./tools/policy-matrix.sh > build/policy-matrix.json
cmp build/policy-matrix.json experiments/phase-2/matrix.json
```

| 环境 | Debug | Release | ASan 与 UBSan |
|---|---:|---:|---:|
| macOS 原生 | 15/15 | 15/15 | 15/15 |
| Linux 断网容器 | 19/19 | 19/19 | 19/19 |

[进程测试](../tests/audit_contract.py)使用标准库检查完整 JSON、重复键、时间、权限、输入摘要、退出码和输出通道。覆盖错误选项、无效运行号、缺失输入、坏 JSON、重复键、旧文件、符号链接和包内输出。文件大小限制为 40 字节时强制触发写入中断，要求退出 2、无目标和临时文件残留。

[双架构矩阵](../tests/policy_matrix.py)每个架构构建 12 组双程序样例。核对 24 组共 240 项规则结论，再对正常组和多项拒绝组打乱输入、制造摘要不一致。每个架构用 6 个进程竞争同一输出，仅 1 个返回 0，另外 5 个返回 2，文件中的运行号必须属于胜者。矩阵摘要与 Phase 2 逐字节一致。Release CI 设置 `BG_VALIDATE_SCHEMA=1`，用 Python jsonschema 增加 Draft 2020-12 结构校验。

## 固定版本消费方复测

[原版契约](https://github.com/Zykis1024/ModelShield-CPP/tree/66ba940cd6c0f1a8fd0ab9a8005967b60bc0ca68/contracts/binaryguard/v1)来自提交 `66ba940cd6c0f1a8fd0ab9a8005967b60bc0ca68`。[复测脚本](../tests/modelshield_contract.py)要求受信任的干净检出，逐字节比较策略与报告 schema。以下命令假定该仓库已有 ARM64 的 `dist` 和 AMD64 的 `build/phase8-linux/dist`。两者均只读，不执行候选程序。

```sh
uv venv --python 3.12 build/contract-env
uv pip install --python build/contract-env/bin/python jsonschema==4.26.0
build/contract-env/bin/python -I -B tests/modelshield_contract.py \
  build/release/binaryguard ../ModelShield-CPP > build/consumer.json
```

| 输入 | 调用路径 | ARM64 | AMD64 |
|---|---|---|---|
| 实际候选包、原策略 | 原版 `release_gate.invoke` 启动进程 | pass / 0 | pass / 0 |
| 清单副本、无程序 | 原版 `release_gate.invoke` 启动进程 | error / 2 | error / 2 |
| 实际程序、临时策略移除 libc | 直接运行工具，再调用原版结构和语义校验器 | reject / 1 | reject / 1 |

每个架构另有 19 项反例。运行号错配、过期、未来时间、超时窗口、替身、错误版本、摘要错配、缺项、重复、缺规则、结论矛盾、部分错误报告、缺报告和工具锁异常均被预期的错误码拦截。完整原因见[实测记录](../experiments/phase-3/consumer.json)。

记录中的 `pass_example` 是已解析的历史报告，`report_sha256` 对应三次进程输出的原始字节。`test_only_pin` 仅标识这次本地工具构建。复测会生成新运行号、时间戳和摘要，不应逐字节比较整份历史记录。验证器接受报告不能单独授权发布。
