"""Offline process oracle. No dependency on ModelShield, the CLI parser or its renderer."""
import hashlib
import json
import os
from pathlib import Path
import resource
import secrets
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "policies/modelshield-v1.json"
SCHEMA = ROOT / "contracts/v1/report.schema.json"
PIN = "5c4b6783416481a9af1ef0ff9b9494666213c51fd77eede3e2d3b1437fa41558"
VERSION = "0.4.0"


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unique(pairs):
    require(len(pairs) == len(dict(pairs)), "duplicate report key")
    return dict(pairs)


def command(cli, manifest, policy, output, nonce):
    return [cli, "audit", "--output", output, "--run-id", nonce,
            "--manifest", manifest, "--policy", policy]


def validate(output, manifest, policy, nonce, start, code, rows):
    end = int(time.time())
    meta = output.lstat()
    require(stat.S_ISREG(meta.st_mode) and stat.S_IMODE(meta.st_mode) == 0o600
            and meta.st_nlink == 1 and 0 < meta.st_size <= 131072, "unsafe report")
    data = json.loads(output.read_text(encoding="utf-8"), object_pairs_hook=unique)
    require(digest(SCHEMA) == PIN, "schema drift")
    if os.getenv("BG_VALIDATE_SCHEMA") == "1":
        from jsonschema import Draft202012Validator
        Draft202012Validator(json.loads(SCHEMA.read_bytes())).validate(data)
    created = data["created_at"]
    require(type(created) is int and 0 < start <= created <= end <= start + 120, "time")
    artifacts = []
    for row in rows:
        rules = {key: value["decision"] for key, value in row["rules"].items()}
        artifacts.append(dict(path=row["path"], build_id=row["build_id"], sha256=row["sha256"],
                              rules=rules, decision="reject" if "reject" in rules.values() else "pass"))
    require(len(artifacts) == (0 if code == 2 else 2), "coverage")
    if artifacts:
        require(code == int(any(a["decision"] == "reject" for a in artifacts)), "aggregate")
    expected = dict(schema=1, run_type="audit", run_id=nonce, created_at=created,
                    tool=dict(name="binaryguard", version=VERSION), manifest_sha256=digest(manifest),
                    policy_sha256=digest(policy), decision=["pass", "reject", "error"][code],
                    artifacts=artifacts)
    require(type(data["schema"]) is int and data == expected, (data, expected))


def audit_case(cli, manifest, policy, output, code, rows=()):
    nonce = secrets.token_hex(16)
    start = int(time.time())
    result = subprocess.run(command(cli, manifest, policy, output, nonce),
                            capture_output=True, timeout=15, umask=0o777)
    require(result.returncode == code and not result.stdout, (code, result))
    require(result.stderr.startswith(b"binaryguard: ") if code == 2 else not result.stderr, result)
    validate(output, manifest, policy, nonce, start, code, rows)


def race(cli, manifest, output, rows):
    start = int(time.time())
    children = {key: subprocess.Popen(command(cli, manifest, POLICY, output, key),
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                for key in [secrets.token_hex(16) for _ in range(6)]}
    winners = []
    try:
        for key, child in children.items():
            out, err = child.communicate(timeout=15)
            require(not out, "race stdout")
            if child.returncode == 0:
                require(not err, err)
                winners.append(key)
            else:
                require(child.returncode == 2 and err == b"binaryguard: output_exists\n", err)
    finally:
        for child in children.values():
            if child.poll() is None:
                child.kill()
                child.wait()
    require(len(winners) == 1, "exclusive publish")
    validate(output, manifest, POLICY, winners[0], start, 0, rows)
    require(not list(output.parent.glob(".binaryguard-*")), "leaked race stage")


def deny(args, reason=None, **options):
    result = subprocess.run(args, capture_output=True, timeout=15, **options)
    require(result.returncode == 2 and not result.stdout and result.stderr, result)
    if reason:
        require(result.stderr == f"binaryguard: {reason}\n".encode(), result.stderr)


def process(cli, root, manifest):
    out = root / "missing"
    valid = command(cli, manifest, POLICY, out, "a" * 32)
    for key in ("", "0" * 31, "0" * 33, "F" * 32, "x" * 32, "0" * 31 + "\n"):
        deny(command(cli, manifest, POLICY, out, key))
    for bad in (valid[:-1], valid + ["extra"], valid[:-2] + ["--manifest", manifest],
                valid[:-2] + ["--unknown", POLICY], valid[:-1] + [""]):
        deny(bad)
    for src, config in [(root / "dist/absent", POLICY), (manifest, root / "absent")]:
        deny(command(cli, src, config, out, "0" * 32))
    require(not out.exists(), "unbound output")
    audit_case(cli, manifest, POLICY, root / "error.json", 2)
    policy = root / "invalid.json"
    policy.write_bytes(b'{"schema":1,"schema":1}')
    audit_case(cli, manifest, policy, root / "invalid-report.json", 2)


def publication(cli, root, manifest):
    old = root / "existing"
    old.write_bytes(b"unchanged")
    link = root / "link"
    link.symlink_to(old)
    alias = root / "alias"
    alias.symlink_to(root, target_is_directory=True)
    nested = manifest.parent / "nested"
    nested.mkdir()
    for path, reason in [(old, "output_exists"), (link, "output_exists"),
                         (alias / "new", "open_failed"), (root / "absent/new", "open_failed"),
                         (manifest.parent / "new", "output_inside_package"),
                         (nested / "new", "output_inside_package")]:
        deny(command(cli, manifest, POLICY, path, "0" * 32), reason)
    deny(command(cli, manifest, POLICY, "new", "0" * 32), "output_inside_package", cwd=nested)
    require(old.read_bytes() == b"unchanged" and link.is_symlink(), "clobber")
    deny(command(cli, manifest, POLICY, root / "new", "0" * 32), "output_write",
         preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (40, 40)))
    for directory in (root, manifest.parent, nested):
        require(not (directory / "new").exists() and not list(directory.glob(".binaryguard-*")),
                "partial publication")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder).resolve()
        source = base / "dist/artifacts.json"
        source.parent.mkdir()
        source.write_bytes(b"{")
        {"process": process, "publication": publication}[sys.argv[2]](
            Path(sys.argv[1]).resolve(), base, source)
