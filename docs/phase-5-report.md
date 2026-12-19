# Phase 5 · 三仓联合验收

**结论**　ModelShield 0.0.9 的 ARM64 和 AMD64 候选包都获得了 BinaryGuard 正式审计报告。ARM64 同时完成了原镜像与固定网关的真实推理复验。AMD64 的收据中 `joint` 为 null，未在 AMD64 主机重跑网关推理。本轮未部署或发布 ModelShield。

## 版本与制品

| 组件 | 固定来源 | 用途 |
|---|---|---|
| [BinaryGuard 0.5.0](https://github.com/Zykis1024/BinaryGuard/releases/tag/v0.5.0) | `6ac71b3ad375aca3874f95691a9303a98e3d7d5d` | 核对 GitHub 发行包与解包后工具 SHA-256，实际审计使用 Linux ARM64 工具 |
| [ModelShield 候选](https://github.com/Zykis1024/ModelShield-CPP/commit/277a0132b3cfb487336fd7302d820a7e9f14acbd) | `277a0132b3cfb487336fd7302d820a7e9f14acbd` | 两套 Phase 8 原始交付目录，未重编译或重新 strip |
| [ModelShield 门禁](https://github.com/Zykis1024/ModelShield-CPP/commit/2281c01c79aafbdf0d320b50f518b66a8d372f65) | `2281c01c79aafbdf0d320b50f518b66a8d372f65` | 按工具主机架构选择独立锁，校验目标、实际进程、镜像和联调证据 |
| [SecureLLM 网关](https://github.com/Zykis1024/SecureLLM-Infra-Lab/commit/8202146522ba5badfcbaac6eb1e5da0dbccd9d51) | `8202146522ba5badfcbaac6eb1e5da0dbccd9d51` | 原有 native 镜像及同一提交的干净检出 |

[ARM64 报告](../experiments/phase-5/arm64/report.json)与[收据](../experiments/phase-5/arm64/receipt.json)包含两个程序的 10 项判定及联合观测摘要。[AMD64 报告](../experiments/phase-5/amd64/report.json)与[收据](../experiments/phase-5/amd64/receipt.json)独立记录另外 10 项判定。两份收据均为 `mode=audit`、`binaryguard=pass`、`audited_release=true`，进程退出 0。原始清单及联调驱动中的 `pending` 描述审计前状态，保持原字节。

门禁在运行工具前后验证交付清单、已测试标记、镜像配置与单层文件库存。镜像中的服务摘要必须与被审计的服务文件一致，发布 CLI 不进入运行镜像。GNU readelf 独立复核 ELF，BinaryGuard 通过 LLVM 读取。两套收据的清单、归档、镜像配置、程序信息、模型及策略摘要均与历史候选对齐。收据另存实际工具摘要、运行号、时间窗口、退出码及报告原始摘要。

## 网关与推理

[脱敏观测](../experiments/phase-5/joint.json)来自 Qwen2.5-0.5B-Instruct Q4_K_M，CPU 两线程，最多输出 16 个 token。复验前后核对两个本地镜像 ID、源码标签和网关提交。正常包与坏签名包分别启动，后端仅在内部网络访问，网关只绑定本机回环地址。临时模型包、密钥与容器未归档。

| 用例 | 本轮结果 | 证据类型 |
|---|---|---|
| G01 | 默认 Mock，关闭本地后端时显式请求返回 422，默认接口不变 | 回环请求与网关测试 |
| G02 | stop 与 length 正常，模型只加载一次 | 真实推理 |
| G03 | 输入邮箱脱敏，合成后端只收到替换标记 | 实际脱敏事件与合成请求检查 |
| G04 | 输入策略拒绝 403，拒绝请求未进入推理 | 真实链路与计数 |
| G05 | 输出邮箱替换、命中拒绝标记返回 403 | 合成后端 |
| G06 | 未就绪、超时、结构异常映射到 503、504、502，无云端回退 | 真实坏包与合成异常 |
| G07 | 流式和超上下文请求返回 422，没有生成 | 真实链路与合成请求 |
| G08 | 显式路由与预算隔离 | 模拟云端，未调用付费服务 |
| G09 | 正常实例生成 127 次，坏签名实例返回 503，加载和推理尝试均为 0 | 真实包与故意损坏的签名副本 |
| G10 | 全量 pytest 通过 1,506 项，含 44 项 ModelShield 用例 | 固定网关检出 |

预热 2 对，正式 60 对交替直连与经网关请求，输出摘要 60/60 一致。正常实例共尝试 129 次，包含一次断连取消和一次上下文超限。单槽忙返回 503，释放后恢复正常。

| 路径 | 中位数 | P95 |
|---|---:|---:|
| 直连服务 | 314.45 ms | 331.34 ms |
| 经网关 | 324.10 ms | 344.33 ms |

逐对相减后取中位数为 **10.26 ms**，逐对相对差中位数为 **3.218%**。这是本轮短请求的端到端差值。BinaryGuard 仅在交付时运行。耗时不能外推至生产吞吐量。

## 拒绝路径

- [ARM64](../experiments/phase-5/arm64/negative.json) 和 [AMD64](../experiments/phase-5/amd64/negative.json) 各自用相同的自有 ELF 同时充当两个角色。`libm.so.6` 只对推理角色放行。两次均只有发布端依赖规则拒绝，完整报告退出 1。
- 两个目标分别验证错误架构、工具不可执行及工具摘要错误，均在门禁退出 2 且没有生成通过收据。另用错误运行号与清单摘要复核真实报告，消费方拒绝。ARM64 追加错误网关镜像、错误观测摘要两个拒绝用例。见[测试汇总](../experiments/phase-5/acceptance.json)。
- 两套原包副本各运行 5 项已有拒绝测试，覆盖错误提交、工具缺失、伪造 Build ID、漏报依赖与未批准依赖。以上检查与直接策略拒绝分别统计。

## 如何复核

在 BinaryGuard 根目录运行 `python3 -I tests/joint_record.py`。该测试只需标准库，核对报告摘要、运行窗口、规则、身份、拒绝样本和配对耗时。历史收据和观测均未签名。离线核对只证明归档内部一致性，不能提供新的发布授权。

要重做本轮实验，使用上表的可信检出、两份原始交付物和通过来源核验的 Linux 工具。先按[门禁说明](https://github.com/Zykis1024/ModelShield-CPP/blob/2281c01c79aafbdf0d320b50f518b66a8d372f65/contracts/binaryguard/v1/README.md)分别运行静态审计，再对已加载原始镜像的 ARM64 测试机执行复验。目录和文件路径使用绝对路径。网关使用项目已同步的 Python 3.12 环境。

```sh
(cd "$GATEWAY" && .venv/bin/python -m pytest -q --junitxml="$EVIDENCE/gateway.xml")
python3 -I "$MODEL_SHIELD/integration/modelshield/recheck.py" \
  --gateway "$GATEWAY" --dist "$ARM_DIST" --output "$EVIDENCE/joint.json"
```

在有 GNU readelf、两套 GNU 交叉工具链与 Python 3.12、jsonschema 4.26.0 的隔离 Linux 环境运行[联合检查](../tools/joint.py)。本轮采用只读挂载和断网容器。输出目录须为新目录。脚本固定消费方关键文件摘要和历史候选，验证两套收据，保留正反例并只汇总 JUnit 计数和摘要。JUnit 和网关观测应由本轮可信流程提供。原始 JUnit 可能含本机信息，不随仓库分发。

```sh
python3 -I tools/joint.py --modelshield "$MODEL_SHIELD" --arm64 "$ARM_DIST" \
  --amd64 "$AMD_DIST" --tool "$TOOL" --joint "$EVIDENCE/joint.json" \
  --junit "$EVIDENCE/gateway.xml" --output "$EVIDENCE/new-run"
```

Phase 3 的历史脚本仍要求当时尚未锁定工具的 ModelShield 提交。当前三仓复验使用上述新入口。
