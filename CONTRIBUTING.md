# Contributing · 贡献指南

请先阅读[行为准则](CODE_OF_CONDUCT.md)、[安全反馈](SECURITY.md)和 [README](README.md) 的构建说明。普通问题提供可重复的合成示例，敏感问题使用私密渠道。

## 提交前检查 · Before opening a PR

从 `main` 创建小范围变更。暂存拟提交文件后，在仓库根目录运行以下命令。文件检查读取 Git 暂存区，构建和测试读取工作区。

```sh
git diff --cached --check
python3 -I tools/repository_check.py
./tools/check.sh debug
python3 -I tests/joint_record.py
python3 -I tests/documentation.py
```

策略变更须验证通过、拒绝和错误退出路径。报告字段变更需核对 v1 Schema、消费端兼容性与两种架构的样例。历史联合收据保留原样。

在 PR 中说明目的、兼容性、失败行为和实际测试环境，标明未运行的检查。引入依赖时同步更新 [THIRD_PARTY.md](THIRD_PARTY.md) 和打包清单。只提交有权按 [Apache-2.0](LICENSE) 贡献的代码和资料。审查规则、忽略项和 CI 权限的修改需写明理由。

Start with a focused change from `main`. Stage intended files and run the commands above. Describe compatibility, negative tests and any checks skipped. Use synthetic examples. Read the [code of conduct](CODE_OF_CONDUCT.md) and [security policy](SECURITY.md) before posting. Submit only material you can contribute under the project license and document new dependencies.
