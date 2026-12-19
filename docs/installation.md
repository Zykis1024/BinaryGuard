# BinaryGuard Linux 候选包

按运行工具的 CPU 选择 amd64 或 arm64，两个版本都可静态审计两种目标。运行基线为 Ubuntu 24.04。先从受信任的发行记录独立确认来源、源码提交、压缩包和工具的 SHA-256。随包摘要可用于核对传输完整性，不能代替来源验证。

在下载目录中设置对应的文件名和独立取得的摘要，解包到新的私有目录。

```sh
set -eu
name=binaryguard-0.5.0-linux-arm64
printf '%s  %s\n' "${ARCHIVE_SHA256:?}" "$name.tar.gz" | sha256sum -c -
dest=$(mktemp -d)
tar -xzf "$name.tar.gz" -C "$dest"
cd "$dest/$name"
sha256sum -c SHA256SUMS
printf '%s  %s\n' "${TOOL_SHA256:?}" bin/binaryguard | sha256sum -c -
bin/binaryguard version --json
```

`build.json` 记录工具版本、构建环境、直接依赖与运行库。运行库由系统提供。缺少依赖时停止验收，不从待检目录加载库。只将经核实的 `bin/binaryguard` 文件摘要用作后续工具锁。策略和报告格式仍须与消费方分别核对。

```sh
out=$(mktemp -d)
bin/binaryguard audit --manifest "${MANIFEST:?}" --policy "$PWD/modelshield-v1.json" \
  --run-id "${RUN_ID:?}" --output "$out/report.json"
```

调用方生成新运行号并检查本次进程状态、报告时间、摘要、完整性及结论。退出 0 表示通过，1 表示拒绝，2 或异常终止表示错误。版本候选本身不授予发布权限。
