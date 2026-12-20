"""Exercise the standalone contract on disposable, locally built Linux programs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "policies/standalone.json"
SOURCE = "examples/standalone/CMakeLists.txt"


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(cli, args, status=0):
    p = subprocess.run([cli, "scan", *args], text=True, capture_output=True, timeout=15)
    check(p.returncode == status, (status, p.returncode, p.stderr[:120]))
    if status == 2:
        check(not p.stdout and p.stderr.startswith("binaryguard: "), "partial result")
        return
    check(not p.stderr and str(ROOT) not in p.stdout, "diagnostics leaked")
    report = json.loads(p.stdout)
    check(report["schema"] == "binaryguard/scan/v1" and "run_id" not in report, "wrong scope")
    check(report["decision"] == ("pass" if not status else "reject"), "decision")
    return report


def invalid(cli, root):
    cfg = json.loads(POLICY.read_bytes())
    path = root / "invalid.json"
    for options in ([], ["--unknown"], ["--policy", POLICY], ["--policy", POLICY, "--policy", POLICY, "x"],
                    ["--policy", POLICY, "--source", SOURCE, "x"],
                    ["--policy", POLICY, "--baseline-file", "x", "a", "b"],
                    ["--policy", POLICY, "--baseline-policy", POLICY, "--baseline-file", "x", "a"],
                    ["--policy", POLICY, "a", "sub/a"], ["--policy", POLICY, "absent"],
                    ["--policy", POLICY, *[f"app{i}" for i in range(65)]]):
        invoke(cli, options, 2)
    # Assert parsing fails before the first executable is opened.
    for text in ['{"schema":1,"schema":1}', POLICY.read_text().replace('"allow"', '"allow":[],"allow"'),
                 (ROOT / "policies/modelshield-v1.json").read_text(),
                 json.dumps(dict(cfg, extra=1)), json.dumps(dict(cfg, allow=["bad/lib"])),
                 json.dumps(dict(cfg, allow=["libc.so.6"] * 2)), json.dumps(dict(cfg, rules={})),
                 json.dumps(dict(cfg, rules={**cfg["rules"], "elf.pie": "off"})),
                 json.dumps(dict(cfg, interpreters={"amd64": "/lib/x", "arm64": "/../bad"}))]:
        path.write_text(text)
        p = subprocess.run([cli, "scan", "--policy", path, "absent"], capture_output=True, timeout=5)
        check(p.returncode == 2 and not p.stdout and b"open_failed" not in p.stderr, "policy accepted")


def linked(cli, root, fixtures, schema):
    if not fixtures:
        fixtures = root / "fixtures"
        subprocess.run(["cmake", "-S", ROOT / "examples/standalone", "-B", fixtures, "-G", "Ninja",
                        "-DCMAKE_BUILD_TYPE=Release"], check=True, timeout=40)
        subprocess.run(["cmake", "--build", fixtures], check=True, timeout=40)
    clean, extra = fixtures / "reading", fixtures / "calibrated"
    base = ["--policy", POLICY]
    clean_report = invoke(cli, [*base, clean])
    row, = clean_report["artifacts"]
    check(row["sha256"] == digest(clean) and len(row["rules"]) == 6 and
          clean_report["policy_sha256"] == digest(POLICY), "identities")
    check(all(r["status"] == "pass" for r in row["rules"].values()), "clean rules")
    if schema:
        from jsonschema import Draft202012Validator
        contract = json.loads((ROOT / "contracts/v1/report.schema.json").read_bytes())
        check(not Draft202012Validator(contract).is_valid(clean_report), "standalone accepted as v1")
    rejected = invoke(cli, [*base, "--baseline-file", clean, extra], 1)
    current, = rejected["artifacts"]
    diff = current["comparison"]
    check(current["denied"] == ["libm.so.6"] and diff["needed_added"] == ["libm.so.6"] and
          diff["before_sha256"] == digest(clean) and diff["before_decision"] == "pass" and
          list(diff["rule_changes"]) == ["elf.dependencies"], "build delta")
    check(invoke(cli, [*base, extra, clean], 1) == invoke(cli, [*base, clean, extra], 1),
          "non-deterministic ordering")
    changed = root / "changed.json"
    cfg = json.loads(POLICY.read_bytes())
    cfg["allow"].append("libm.so.6")
    changed.write_text(json.dumps(cfg))
    more = invoke(cli, ["--policy", changed, "--baseline-policy", POLICY, extra])
    check(more["policy_diff"]["allow_added"] == ["libm.so.6"] and
          more["policy_diff"]["before_sha256"] == digest(POLICY) and
          more["artifacts"][0]["comparison"]["before_decision"] == "reject", "policy delta")
    cfg["allow"].pop()
    cfg["rules"]["elf.dependencies"] = "warning"
    changed.write_text(json.dumps(cfg))

    def publish(filename, files, policy, expected):
        target = root / filename
        opts = ["--policy", policy, "--source", SOURCE, "--sarif", target, *files]
        data = invoke(cli, opts, expected)
        sarif = json.loads(target.read_bytes())
        check(stat.S_IMODE(target.stat().st_mode) == 0o600, "SARIF mode")
        if schema:
            from jsonschema import Draft4Validator
            Draft4Validator(json.loads(schema.read_bytes())).validate(sarif)
        check(sarif["version"] == "2.1.0" and str(root) not in target.read_text(), "SARIF")
        run, = sarif["runs"]
        check(len(run["tool"]["driver"]["rules"]) == 6 and
              run["properties"]["policySha256"] == digest(policy), "SARIF provenance")
        original = digest(target)
        invoke(cli, opts, 2)
        check(digest(target) == original, "overwritten")
        return data["summary"], run["results"]

    check(publish("clean.sarif", [clean], POLICY, 0)[1] == [], "false positive")
    counts, alerts = publish("blocked.sarif", [clean, extra], POLICY, 1)
    alert, = alerts
    check(counts == dict(files=2, errors=1, warnings=0) and alert["level"] == "error" and
          alert["ruleId"] == "elf.dependencies" and alert["properties"]["sha256"] == digest(extra)
          and alert["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == SOURCE, "alert")
    counts, warnings = publish("warning.sarif", [extra], changed, 0)
    check(counts["warnings"] == 1 and warnings[0]["level"] == "warning" and
          warnings[0]["partialFingerprints"] == alert["partialFingerprints"], "warning")
    bad = root / "absent.sarif"
    for source in ("/abs", "a/../b", "file:evil", "a%2fb", "a//b", "x#y"):
        invoke(cli, [*base, "--source", source, "--sarif", bad, clean], 2)
    link = root / "link"
    link.symlink_to(clean)
    for missing in (root / "zmissing", link, POLICY):
        invoke(cli, [*base, "--source", SOURCE, "--sarif", bad, clean, missing], 2)
        check(not bad.exists(), "partial SARIF")
    # Race on one output. Only one no-replace publication can succeed.
    args = [cli, "scan", *base, "--source", SOURCE, "--sarif", bad, clean]
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda _: subprocess.run(args, capture_output=True, timeout=15).returncode,
                              range(4)))
    check(sorted(codes) == [0, 2, 2, 2] and json.loads(bad.read_text())["runs"], "publish race")

    # Mutate only a disposable fixture in memory. Never execute the file.
    raw = bytearray(clean.read_bytes())
    start, = struct.unpack_from("<Q", raw, 32)
    stride, count = struct.unpack_from("<HH", raw, 54)
    for i in range(count):
        offset = start + i * stride
        kind, flags = struct.unpack_from("<II", raw, offset)
        if kind == 1 and flags & 1:
            struct.pack_into("<I", raw, offset + 4, flags | 2)
            break
    wx = root / "wx"
    wx.write_bytes(raw)
    finding = invoke(cli, [*base, wx], 1)["artifacts"][0]["rules"]["elf.no_wx"]
    check(finding == dict(status="error", reason="writable_executable_load"), "W+X")
    many = []
    for i in range(64):
        many.append(shutil.copyfile(clean, root / f"file{i}"))
    check(invoke(cli, [*base, *many])["summary"] == dict(files=64, errors=0, warnings=0), "batch")
    print("PASS  6 rules, 64-file batch, build and policy comparisons, SARIF and atomic publication")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cli", type=Path)
    parser.add_argument("case", choices=("invalid", "linked"))
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--schema", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        if args.case == "invalid":
            invalid(args.cli.resolve(), Path(tmp).resolve())
        else:
            linked(args.cli.resolve(), Path(tmp).resolve(), args.fixtures, args.schema)
