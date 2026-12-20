"""Verify a trusted release build in a clean, offline Ubuntu container."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from audit_contract import POLICY, SCHEMA, VERSION, digest, require, validate
from identity import ROLES, TARGETS

IMAGE = "ubuntu:24.04@sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18"
# Commands and member names are fixed. Input files are never executed.
RUN = """
cd /pkg
printf '%s  %s.tar.gz\\n' "$2" "$1" | sha256sum -c - >/dev/null || exit 77
tar -xzf "$1.tar.gz" -C /tmp
cd "/tmp/$1"
sha256sum -c SHA256SUMS >/dev/null
test -s LICENSE && test -s THIRD_PARTY.md && test -s standalone.json || exit 79
cmp_build=$(sha256sum build.json)
test "${cmp_build%% *}" = "$3"
printf '%s  bin/binaryguard\\n' "$4" | sha256sum -c - >/dev/null || exit 78
mkdir /tmp/reports
for arch in amd64 arm64; do
    bin/binaryguard audit --manifest /samples/$arch/stripped/artifacts.json \\
        --policy "$PWD/modelshield-v1.json" --run-id "$5" --output /tmp/reports/$arch.json
    test "$(stat -c '%a' /tmp/reports/$arch.json)" = 600
    cat /tmp/reports/$arch.json
    shift
done
"""


def expected_rows(manifest):
    rules = {name: {"decision": "pass"} for name in json.loads(POLICY.read_bytes())["rules"]}
    rows = sorted(json.loads(manifest.read_bytes())["artifacts"], key=lambda row: row["path"])
    require([r["path"] for r in rows] == sorted(ROLES.values()), "unexpected program paths")
    return [dict(row, rules=rules) for row in rows]


def verify(package, samples, work):
    archive, = package.glob("*.tar.gz")
    name = archive.name[:-7]
    record = package / (name + ".json")
    info = json.loads(record.read_bytes())
    arch = info["architecture"]
    require(name == f"binaryguard-{VERSION}-linux-{arch}" and arch in TARGETS, "package name")
    require(digest(POLICY) == info["policy_sha256"] and digest(SCHEMA) == info["schema_sha256"],
            "contract drift")
    checksum = digest(archive)
    require((package / (archive.name + ".sha256")).read_text() == f"{checksum}  {archive.name}\n",
            "checksum mismatch")
    ids = [secrets.token_hex(16) for _ in TARGETS]

    def launch(archive_pin, tool_pin, missing=False):
        args = ["docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--user", f"{os.getuid()}:{os.getgid()}",
                "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=64m",
                "--mount", f"type=bind,src={package},dst=/pkg,readonly",
                "--mount", f"type=bind,src={samples},dst=/samples,readonly"]
        if missing:
            # Shadow a single required library only in this throwaway mount namespace.
            empty = work / "unavailable"
            empty.touch(mode=0o644)
            args.extend(["--mount", f"type=bind,src={empty},dst=/usr/lib/{TARGETS[arch]}/libstdc++.so.6,readonly"])
        return subprocess.run([*args, IMAGE, "sh", "-ec", RUN, "verify", name,
                               archive_pin, digest(record), tool_pin, *ids],
                              capture_output=True, timeout=120)

    start = int(time.time())
    good = launch(checksum, info["sha256"])
    require(good.returncode == 0, good.stderr[:500])
    reports = good.stdout.splitlines()
    require(len(reports) == 2, "report count")
    results = {}
    for target, line, nonce in zip(TARGETS, reports, ids):
        manifest = samples / target / "stripped/artifacts.json"
        require(digest(manifest) == info["samples"][target], "fixture changed after packaging")
        report = work / target
        report.write_bytes(line + b"\n")
        report.chmod(0o600)
        validate(report, manifest, POLICY, nonce, start, 0, expected_rows(manifest))
        results[target] = dict(manifest_sha256=digest(manifest), decision="pass")
    for expected, result in [(77, launch("0" * 64, info["sha256"])),
                             (78, launch(checksum, "0" * 64)),
                             (127, launch(checksum, info["sha256"], True))]:
        require(result.returncode == expected and not result.stdout, (expected, result.stderr[:500]))
        if expected == 127:
            require(b"libstdc++.so.6" in result.stderr and b"binaryguard:" in result.stderr, result.stderr)
    receipt = dict(schema=1, revision=info["revision"], runtime=IMAGE, architecture=arch,
                   archive_sha256=checksum, tool_sha256=info["sha256"], samples=results,
                   blocked={"archive_digest": 77, "tool_digest": 78, "unavailable_libstdcxx": 127})
    with (package / (name + ".validation.json")).open("x") as output:
        print(json.dumps(receipt, indent=2, sort_keys=True), file=output)
    print(arch, "two targets passed, three controls blocked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("samples", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        verify(args.package.resolve(), args.samples.resolve(), Path(tmp).resolve())
