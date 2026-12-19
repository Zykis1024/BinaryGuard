# Security policy · 安全反馈

维护范围为 `main` 上的ELF 解析、制品身份、审计决策、报告完整性和打包流程。历史实验与候选版供复核，未承诺长期维护或响应时限。

- 仅使用获授权的构建产物。用自编译的最小样例描述问题，不上传私有 ELF、内存转储、完整构建路径或原始报告。
- 将审计器放在低权限、无网络且有资源限制的环境中。独立核对工具、策略和清单的来源。通过只代表所检查的文件满足给定规则。

## 私下报告 · Private reporting

若 GitHub 已提供 [Report a vulnerability](https://github.com/Zykis1024/BinaryGuard/security/advisories/new)，请使用该入口。若不可用，请仅向维护者 @Zykis1024 请求私下联系方式，等待建立私密渠道后再提供细节。请勿通过公开 Issue、PR、工作流输出或附件披露问题。

请提供受影响的提交、平台、组件、影响范围与脱敏后的现象。发现凭据泄露时，先撤销或轮换，再检查历史、日志及制品副本。

We maintain `main`. Historical builds are for reproduction. Use a self-built minimal example in a resource-limited offline environment. Keep private binaries and raw reports local. A pass covers only the supplied files and policy. Verify the source of the policy and manifest independently. Use the private reporting link above when available. Otherwise request a private channel from the maintainer without sharing details. Include the commit, platform, impact and sanitized symptoms only. Revoke exposed credentials immediately.

[审查记录与再检查清单](docs/release/privacy.md)
