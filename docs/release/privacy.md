# BinaryGuard · 公开前审查记录

本次快照以 [基线提交](https://github.com/Zykis1024/BinaryGuard/commit/f61c7f87361b807415b6d1b5d93fe623eacca119) 为界。审查时仓库为私有。本记录只说明核查范围和结果，不授权改变可见性或发布二进制。

| 核查面 | 快照 |
| --- | --- |
| Git 引用 | main 与 v0.5.0，共 7 个可达提交、114 个不同文件对象 |
| 身份与文件 | 作者和提交者使用 GitHub noreply 地址。未发现 LFS 指针、受跟踪的密钥文件或个人工作目录 |
| GitHub 记录 | 无 Issue、PR、相关评论、提交评论和 Webhook。仓库级 Actions 变量、密钥名称、环境和缓存清单均为空 |
| Actions | 查看 6 次运行的日志归档，逐项校验 2 个可用制品的 SHA-256 并递归检查内容 |
| 权限 | 默认令牌只读，禁止 Actions 批准 PR。工作流为 `contents: read`，检出不保留凭据。仓库允许所有 Actions，未在设置层强制 SHA 固定 |

## 结论与限制

- Gitleaks 历史扫描无命中，无忽略项。
- 复核 v0.5.0 预发布说明与 8 个附件。逐项将本地归档副本的 SHA-256 与 GitHub 资产摘要比较，全部一致。检查了双架构候选包、内部清单、可读 ELF 字符串、声明和外部记录。未发现私有审计对象、真实凭据或个人工作目录。
- 标签与旧附件未替换。旧包已有依赖声明，缺少本次新增的项目许可文件。改变可见性前需单独决定是否保留该预发布，核对历史附件说明与许可覆盖范围。
- 制品中的邮箱命中来自第三方声明或系统库。审查使用文件名、路径和凭据模式检查及 Gitleaks 8.30.1。仅静态检查归档内容，未执行下载的程序。未读取密钥值。结果不覆盖已过期制品、不可达对象、外部副本或未来变更，也不能排除未知格式的敏感信息。

## 如何复查

在受信任的完整检出中运行。先核对远端引用与本地引用，确认标签和分支齐全。只分享汇总结论，避免上传扫描原文。

```sh
git ls-remote --heads --tags origin
git rev-list --all --count
git rev-list --objects --all --no-object-names | git cat-file --batch-check='%(objecttype)' | grep -c '^blob$'
python3 -I tools/repository_check.py
gitleaks git . --log-opts="--all --full-history" --redact=100 --no-banner
```

提交检查会拒绝本地配置、常见模型和归档、ELF、LFS 指针、私钥正文、个人目录、链接、子模块及超过 5 MiB 的单文件。扫描历史和暂存区无法覆盖 GitHub 日志与附件，后者需另查。

## 更改可见性前

- [ ] 对目标提交重跑两项检查，人工复核新作者、文件名、截图元数据、示例、文档链接、忽略规则和所有可达引用。若发现凭据先撤销或轮换，再处理副本。
- [ ] 分页复查 Issues、PR、评论、发布说明、附件、日志与制品。核验摘要后在隔离目录静态检查嵌套归档。核对本次快照之后的新增记录和无法再取得的记录。
- [ ] 逐项检查 [第三方组件](../../THIRD_PARTY.md)、归属、对应源码和二进制分发条件。只发布可核验的脱敏摘要。
- [ ] 复核 [Actions 工作流](../../.github/workflows/ci.yml) 的权限、依赖固定、PR 来源和制品保留期，确认[私下反馈方式](../../SECURITY.md)可用。参照 [GitHub Actions 安全指南](https://docs.github.com/en/actions/reference/security/secure-use) 和 [GitHub 可见性说明](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility)，由维护者单独确认是否公开。
