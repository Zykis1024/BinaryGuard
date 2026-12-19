"""Opt-in, read-only process interoperability test with a trusted ModelShield checkout."""
import argparse
import copy
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_contract import POLICY, SCHEMA, VERSION, command, digest, require

COMMIT = "66ba940cd6c0f1a8fd0ab9a8005967b60bc0ca68"


def check_source(repo):
    def git(*args):
        return subprocess.check_output(["git", "--no-optional-locks", "-C", repo, *args],
                                       text=True).strip()
    require(git("rev-parse", "HEAD") == COMMIT and not git("status", "--porcelain"),
            "expected clean ModelShield checkout at " + COMMIT)


def controls(gate, report, context, invoke, directory):
    """Change one property or consumer expectation, verify the exact rejection."""
    blocked = {}

    def expect(label, reason, operation):
        try:
            operation()
        except gate.Failure as failure:
            require(str(failure) == reason, (label, failure, reason))
            blocked[label] = reason
        else:
            raise AssertionError("unexpected acceptance: " + label)

    def mutation(label, reason, edit, code=0, **overrides):
        changed = copy.deepcopy(report)
        edit(changed)
        expect(label, reason, lambda: gate.validate(changed, code, **(context | overrides)))

    noop = lambda r: None
    mutation("replay", "wrong_run", noop, run_id=secrets.token_hex(16))
    mutation("past", "stale_report", lambda r: r.update(created_at=context["start"] - 1))
    mutation("future", "stale_report", lambda r: r.update(created_at=context["end"] + 1))
    mutation("over_budget", "stale_report", noop, end=context["start"] + 121)
    mutation("fixture", "wrong_run_type", lambda r: r.update(run_type="fixture"))
    mutation("tool_version", "tool_mismatch", noop, version="0.0.0")
    mutation("manifest", "manifest_mismatch", noop, manifest_sha="0" * 64)
    mutation("policy", "policy_mismatch", noop, policy_sha="0" * 64)
    mutation("digest", "artifact_mismatch", lambda r: r["artifacts"][0].update(sha256="0" * 64))
    mutation("missing", "coverage", lambda r: r["artifacts"].pop())
    mutation("duplicate", "coverage", lambda r: r["artifacts"].__setitem__(1, r["artifacts"][0]))
    mutation("rule", "unexpected_fields", lambda r: r["artifacts"][0]["rules"].pop("elf.pie"))
    mutation("item", "item_decision", lambda r: r["artifacts"][0].update(decision="reject"))
    mutation("aggregate", "aggregate_decision", lambda r: r.update(decision="reject"), 1)
    mutation("partial", "partial_error", lambda r: r.update(decision="error"), 2)
    mutation("exit", "exit_mismatch", noop, 1)
    expect("no_report", "missing_or_unsafe_file", lambda: gate.load(directory / "absent"))
    expect("tool_digest", "tool_digest", lambda: invoke(dict(version=VERSION, sha256="0" * 64)))
    expect("no_pin", "binaryguard_unpinned", lambda: invoke(None))
    return blocked


def exercise(gate, tool, pin, dist, arch, policy, lock, work):
    manifest = dist / "artifacts.json"
    data, msha = gate.load(manifest)
    gate.schema_check("manifest", data)
    programs = gate.inventory(data, policy)
    require(data["architecture"] == arch, "wrong candidate")
    receipt = dict(manifest_sha256=msha, policy_sha256=lock["policy_sha256"])

    def invoke(test_pin):
        return gate.invoke(tool, test_pin, dist, programs, receipt)

    start = int(time.time())
    decision, raw, passed_sha = invoke(pin)
    end = int(time.time())
    require(decision == "pass", decision)
    passed = json.loads(raw)
    context = dict(mode="audit", version=VERSION, run_id=passed["run_id"], start=start, end=end,
                   programs=programs, manifest_sha=msha, policy_sha=receipt["policy_sha256"])
    require(gate.validate(passed, 0, **context) == "pass", "control")
    blocked = controls(gate, passed, context, invoke, work)

    # Only the manifest is present. Both document hashes are available, neither ELF is.
    empty = work / "incomplete"
    empty.mkdir()
    (empty / manifest.name).write_bytes(manifest.read_bytes())
    decision, raw, error_sha = gate.invoke(tool, pin, empty, programs, receipt)
    require(decision == "error" and json.loads(raw)["artifacts"] == [], "partial error")

    # invoke() deliberately fixes the policy. Use the original schema and semantic
    # validators directly for this stricter test-only policy, never patch the lock.
    config = copy.deepcopy(policy)
    config["common"].remove("libc.so.6")
    stricter = work / "strict.json"
    stricter.write_text(json.dumps(config))
    out = work / "reject.json"
    nonce = secrets.token_hex(16)
    start = int(time.time())
    result = subprocess.run(command(tool, manifest, stricter, out, nonce),
                            cwd=work, capture_output=True, timeout=120)
    end = int(time.time())
    require(result.returncode == 1 and not result.stdout and not result.stderr, result)
    reject, reject_sha = gate.load(out)
    gate.schema_check("report", reject)
    context.update(start=start, end=end, run_id=nonce, policy_sha=digest(stricter))
    require(gate.validate(reject, result.returncode, **context) == "reject", "expected rejection")
    require(all(row["rules"]["elf.dependencies"] == "reject" for row in reject["artifacts"]),
            "dependency check")
    require(digest(manifest) == msha and digest(tool) == pin["sha256"], "input drift")
    return dict(pass_example=passed, strict_policy_sha256=digest(stricter),
                report_sha256={"pass": passed_sha, "error": error_sha, "reject": reject_sha},
                blocked=blocked)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binaryguard", type=Path)
    parser.add_argument("modelshield", type=Path)
    args = parser.parse_args()
    repo = args.modelshield.resolve(strict=True)
    tool = args.binaryguard.resolve(strict=True)
    check_source(repo)
    sys.path.insert(0, str(repo / "tools"))
    import release_gate as gate
    policy, lock = gate.configuration()
    require(lock["binaryguard"] is None, "expected unpinned consumer")
    require(POLICY.read_bytes() == gate.POLICY.read_bytes() and
            SCHEMA.read_bytes() == (gate.CONTRACT / SCHEMA.name).read_bytes(), "contract drift")
    pin = dict(version=VERSION, sha256=digest(tool))
    tempfile.tempdir = str(Path(tempfile.gettempdir()).resolve())
    cases = {}
    for arch, dist in (("arm64", repo / "dist"), ("amd64", repo / "build/phase8-linux/dist")):
        with tempfile.TemporaryDirectory() as tmp:
            cases[arch] = exercise(gate, tool, pin, dist, arch, policy, lock, Path(tmp))
    check_source(repo)
    print(json.dumps(dict(modelshield_commit=COMMIT, test_only_pin=pin,
                          schema_sha256=digest(SCHEMA), cases=cases), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
