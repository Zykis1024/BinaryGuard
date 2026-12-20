# Artifact I/O quality baseline

The v1 manifest verifier, standalone policy checks, inspection, and SARIF paths
now use one pinned parent and leaf abstraction. The parent is opened component
by component without following symlinks. A directory rename cannot redirect an
operation after pinning. This is a per-path guarantee, not an atomic snapshot
across an entire tree. Use a trusted, stable build workspace.

Manifest sizes are checked on the open descriptor before allocation. The
128 MiB program and 128 KiB document limits and final metadata check still
apply. Standalone checks without a declared size use the same bounded reader.

Report publication syncs the staged file, links it exclusively, removes the
staging name, then syncs the directory. A directory sync failure can leave a
complete but unconfirmed report. Consumers must check process status and use
a fresh output path after any publication error. Do not retry by deleting the
destination. Exit 2 cannot authorize a release.

Run `tools/check.sh` for debug, release and sanitizer coverage. The local macOS
baseline is 21 cases per configuration. The new snapshot test renames a pinned
directory, installs a replacement and checks both read and publication targets,
declared-size refusal and final link count. Linux CI additionally checks
linked fixtures. The existing v1 contract and pre-release archive are unchanged.
