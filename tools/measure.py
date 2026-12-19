"""Linux-only, end-to-end timings of an installed trusted CLI. No candidate execution."""
import argparse
import json
import math
import os
from pathlib import Path
import platform
import secrets
import subprocess
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from audit_contract import POLICY, command, digest, require, validate
from identity import TARGETS
from runtime import expected_rows


def sample(meter, tool, path, work, rows):
    key = secrets.token_hex(16)
    out = work / key
    start = int(time.time())
    result = subprocess.run([meter, *command(tool, path, POLICY, out, key)],
                            env={"PATH": os.defpath, "LC_ALL": "C"},
                            capture_output=True, timeout=125)
    require(result.returncode == 0 and not result.stderr, "process")
    elapsed, rss = map(int, result.stdout.split())
    require(elapsed > 0 and rss > 0, "measurement")
    validate(out, path, POLICY, key, start, 0, rows)
    out.unlink()
    return dict(ns=elapsed, rss_kib=rss)


def summary(samples):
    ns = sorted(row["ns"] for row in samples if "ns" in row)
    if not ns:
        return {"failures": len(samples)}
    return dict(median_ns=statistics.median(ns), p95_ns=ns[math.ceil(0.95 * len(ns)) - 1],
                peak_rss_kib=max(row.get("rss_kib", 0) for row in samples),
                failures=len(samples) - len(ns))


def snapshot(path, arch):
    data = json.loads(path.read_bytes())
    require(data["architecture"] == arch, "wrong architecture")
    items = []
    for row in expected_rows(path):
        file = path.parent / row["path"]
        require(file.stat().st_size == row["bytes"] and digest(file) == row["sha256"], "drift")
        items.append({k: row[k] for k in ("path", "bytes", "sha256")})
    return dict(manifest_sha256=digest(path), files=items)


def benchmark(meter, prefix, manifests, count, work):
    tool = prefix / "bin/binaryguard"
    info = json.loads((prefix / "build.json").read_bytes())
    require(digest(tool) == info["sha256"] and digest(POLICY) == info["policy_sha256"], "pin")
    cases = {}
    for arch, path in manifests.items():
        cases[arch] = dict(**snapshot(path, arch), warmup=[], samples=[])
    # Alternate the order to reduce drift from a fixed first or second position.
    for index in range(count + 2):
        for arch in list(cases)[::1 if index % 2 == 0 else -1]:
            path = manifests[arch]
            try:
                row = sample(meter, tool, path, work, expected_rows(path))
            except (subprocess.TimeoutExpired, AssertionError, OSError, ValueError) as error:
                row = {"failure": type(error).__name__}
            cases[arch]["warmup" if index < 2 else "samples"].append(row)
    failed = False
    for arch, data in cases.items():
        require(all(data[k] == v for k, v in snapshot(manifests[arch], arch).items()), "input drift")
        data["summary"] = summary(data["samples"])
        failed |= bool(data["summary"]["failures"] or summary(data["warmup"])["failures"])
    require(digest(tool) == info["sha256"] and digest(POLICY) == info["policy_sha256"], "drift")
    cpu = Path("/proc/cpuinfo").read_text()
    model = next((line.split(":", 1)[1].strip() for line in cpu.splitlines()
                  if line.startswith(("model name", "Hardware", "CPU part"))), "unknown")
    record = dict(schema=1, tool=info["tool"], tool_sha256=info["sha256"],
                  policy_sha256=digest(POLICY), machine=platform.machine(), kernel=platform.release(),
                  cpu=model, available_cpus=len(os.sched_getaffinity(0)), timer="steady_clock (fork to wait4)",
                  runtime_arch=info["architecture"], rss="wait4.ru_maxrss (KiB)", targets=cases)
    print(json.dumps(record, indent=2, sort_keys=True))
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("meter", type=Path)
    parser.add_argument("prefix", type=Path)
    for target in TARGETS:
        parser.add_argument("--" + target, type=Path, required=True)
    parser.add_argument("--count", type=int, default=40)
    args = parser.parse_args()
    if sys.platform != "linux" or args.count < 30:
        parser.error("Linux and at least 30 samples per target required")
    with tempfile.TemporaryDirectory() as tmp:
        paths = {key: getattr(args, key).resolve() for key in TARGETS}
        sys.exit(benchmark(args.meter.resolve(), args.prefix.resolve(), paths, args.count, Path(tmp).resolve()))
