"""Linux end-to-end batch measurements. Only the trusted CLI is executed."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "policies/standalone.json"
SIZES = (1, 8, 32, 64)
ROUNDS = 32


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summary(rows):
    if len(rows) != ROUNDS:
        raise ValueError("incomplete trials")
    stats = {}
    for n in SIZES:
        key = str(n)
        samples = [row[key] for row in rows]
        if not all(type(value) is int and value > 0 for pair in samples for value in pair):
            raise ValueError("invalid timing")
        times = sorted(t for t, rss in samples)
        median = statistics.median(times)
        stats[key] = dict(median_ms=round(median / 1e6, 3),
                          p95_ms=round(times[math.ceil(0.95 * len(times))-1] / 1e6, 3),
                          files_per_second=round(n * 1e9 / median, 1),
                          peak_rss_kib=max(rss for t, rss in samples))
    return stats


def measure(cli, tmp, meter):
    if platform.system() != "Linux":
        raise ValueError("Linux host required for wait4 RSS units")
    subprocess.run(["c++", "-O2", "-std=c++20", ROOT / "tools/measure_process.cpp", "-o", meter],
                   check=True)
    build = tmp / "example"
    for cmd in (["cmake", "-S", ROOT / "examples/standalone", "-B", build,
                 "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release"],
                ["cmake", "--build", build, "--target", "reading"]):
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    sample = build / "reading"
    targets = [shutil.copyfile(sample, tmp / f"reading-{i:02}") for i in range(max(SIZES))]
    sha = digest(sample)
    policy = digest(POLICY)

    def trial(n):
        p = subprocess.run([meter, cli, "scan", "--policy", POLICY, *targets[:n]],
                           capture_output=True, timeout=125, check=True)
        report, usage = p.stdout.splitlines()
        data = json.loads(report)
        if (p.stderr or data["decision"] != "pass" or data["policy_sha256"] != policy or
                data["summary"] != dict(files=n, errors=0, warnings=0) or
                [r["name"] for r in data["artifacts"]] != [f.name for f in targets[:n]] or
                any(r["sha256"] != sha or len(r["rules"]) != 6 for r in data["artifacts"])):
            raise ValueError("invalid audited batch")
        return list(map(int, usage.split()))

    for n in SIZES:
        trial(n)
    rows = []
    for i in range(ROUNDS):
        start = i % len(SIZES)
        order = SIZES[start:] + SIZES[:start]
        rows.append({str(n): trial(n) for n in order})
    return dict(system=platform.system(), machine=platform.machine(), cli_sha256=digest(cli),
                policy_sha256=policy, sample_sha256=sha, sample_bytes=sample.stat().st_size,
                units=["elapsed_ns", "max_rss_kib"], stats=summary(rows), trials=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--cli", type=Path)
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    if args.replay:
        stored = json.loads(args.replay.read_bytes())
        results = summary(stored["trials"])
        if stored["stats"] != results or stored["policy_sha256"] != digest(POLICY):
            raise ValueError("measurement or policy drift")
        print(json.dumps(results, sort_keys=True))
    else:
        # The offline container mounts /tmp with noexec. Only our trusted meter
        # belongs in the executable build directory.
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory(dir=ROOT / "build") as out:
            print(json.dumps(measure(args.cli.resolve(), Path(temp), Path(out) / "meter"), sort_keys=True))
