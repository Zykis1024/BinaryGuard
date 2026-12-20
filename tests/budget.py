"""Exercise aggregate byte accounting on inert ABI fixtures."""
import hashlib
import json
from pathlib import Path
import platform
from statistics import median
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from abi import sample

SIZES = [1, 8, 32, 64]


def run(cli, root, record):
    raw = sample()
    raw[600:611] = b"\0libc.so.6\0"
    struct.pack_into("<QQQQ", raw, 4096 + 16, 10, 11, 1, 1)
    files = [root / f"fixture-{n:02d}" for n in range(64)]
    for path in files:
        path.write_bytes(raw)
    sarif = root / "output.sarif"
    cmd = [cli, "scan", "--policy", ROOT / "policies/standalone.json", "--max-bytes"]

    def check(args, reject=False):
        start = time.monotonic_ns()
        proc = subprocess.run([*cmd, *args], capture_output=True, timeout=15)
        duration = time.monotonic_ns() - start
        if reject:
            if proc.returncode != 2 or proc.stdout or sarif.exists() or not proc.stderr:
                raise AssertionError("partial publication")
            return None
        # Missing hardening declarations intentionally yield a complete rejection.
        if proc.returncode != 1 or proc.stderr:
            raise AssertionError(proc.stderr)
        return duration, proc.stdout

    for invalid in ("0", "+1", "01", "1x", "536870913", str(2**80)):
        check([invalid, files[0]], True)
    check(["8192", "--max-bytes", "8192", files[0]], True)
    for batch in (files[:2], files, [files[0], "--baseline-file", files[0]]):
        limit = len(raw) * (64 if len(batch) == 64 else 2)
        check([str(limit - 1), *batch, "--sarif", sarif, "--source", "src/main.cpp"], True)
        check([str(limit), *batch])
    rows, reference = [], {}
    for i in range(12 if record else 2):
        for count in SIZES[i % 4:] + SIZES[:i % 4]:
            batch = files[:count]
            if i % 2:
                batch.reverse()
            elapsed, data = check([str(len(raw) * count), *batch])
            parsed = json.loads(data)
            if (parsed["summary"]["files"] != count or parsed["decision"] != "reject" or
                    reference.setdefault(count, data) != data):
                raise AssertionError("batch drift")
            rows.append([count, elapsed])
    if record:
        metrics = dict(machine=platform.machine(), os=platform.system(), bytes=len(raw),
                       fixture=hashlib.sha256(raw).hexdigest(), samples_ns=rows)
        Path(record).write_text(json.dumps(metrics, indent=2) + "\n")
        print({n: round(median(t for count, t in rows if count == n) / 1e6, 3) for n in SIZES})


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(sys.argv[1], Path(tmp).resolve(), sys.argv[2] if len(sys.argv) == 3 else None)
