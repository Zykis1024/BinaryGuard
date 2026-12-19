"""Independently recompute the saved benchmark and check its input identities."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def verify(record, baseline):
    check(set(record["targets"]) == {"amd64", "arm64"}, "target coverage")
    check(record["policy_sha256"] == hashlib.sha256(
        (ROOT / "policies/modelshield-v1.json").read_bytes()).hexdigest(), "policy")
    for arch, case in record["targets"].items():
        report = baseline["cases"][arch]["pass_example"]
        check(case["manifest_sha256"] == report["manifest_sha256"], "candidate changed")
        files = case["files"]
        check(len(files) == 2 and all(f["bytes"] > 0 for f in files), "file size")
        for item, program in zip(files, report["artifacts"]):
            check(all(item[k] == program[k] for k in ("path", "sha256")), "file identity")
        samples = case["samples"]
        n = len(samples)
        check(n >= 30 and len(case["warmup"]) == 2, "insufficient samples")
        for row in samples + case["warmup"]:
            check(set(row) == {"ns", "rss_kib"} and
                  all(type(x) is int and x > 0 for x in row.values()), "failed measurement")
        ns = sorted(row["ns"] for row in samples)
        expected = dict(failures=0, median_ns=(ns[(n - 1) // 2] + ns[n // 2]) / 2,
                        p95_ns=ns[(95 * n - 1) // 100],
                        peak_rss_kib=max(row["rss_kib"] for row in samples))
        check(expected == case["summary"], "summary mismatch")
        print(arch, n, expected)


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/phase-4/linux-arm64.json"
    verify(json.loads(path.read_bytes()),
           json.loads((ROOT / "experiments/phase-3/consumer.json").read_bytes()))
