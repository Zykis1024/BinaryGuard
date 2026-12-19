"""Run the real ModelShield release gate against the two immutable Phase 8 bundles."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from audit_contract import POLICY, VERSION, audit_case, digest, require
from identity import TARGETS, experiment, ROLES

REVISION = "277a0132b3cfb487336fd7302d820a7e9f14acbd"
GATEWAY = "8202146522ba5badfcbaac6eb1e5da0dbccd9d51"


CONSUMER = {
    "tools/release_gate.py": "0f07a722911f3934203c1ab58cd29d1bcd01de7530f6af4e9206dc63c085213b",
    "tools/guard_contract.py": "34b8edfc73188183b0569ea755a584cffcc255be38d833d21b1ee62116922f11",
    "tools/release.py": "b2eae5168a14df0228be29d58350e3ec0c8e0fad5edb960c7ff306427311a83e",
    "integration/modelshield/peer.py": "9baf6176ef05d85e792418ac19b8064e5afff43294bea74494c3564bcc414d6c",
    "integration/modelshield/report.py": "b3d86918f3cbd2376e0d490ff45b67d4ac0de5d091a102331dc570dd8d2635d3",
    "integration/modelshield/run.py": "3cd10cfecab61ddcf5193ffd3192c0975db094aead93bd6fe5dff940ad33606a",
    "integration/modelshield/recheck.py": "72f5611735a2b0cce8cade31dfdc4d527c542b689020bd13e3e27595ebec0c88",
    "contracts/binaryguard/v1/lock.json": "0d575513858094a160d8e5680198181b758126a396b1c27ea580e21149efe909",
    "contracts/binaryguard/v1/lock.amd64.json": "2f945a9f3f08d57adb5bd163814338f049f0ed35a5706ec0460d882ff1a452c9",
    "contracts/binaryguard/v1/manifest.schema.json": "fa3af86cf69f2f3107acc37c67be81d0e5ab2937d184221398cd102fc7341f76",
    "contracts/binaryguard/v1/report.schema.json": "5c4b6783416481a9af1ef0ff9b9494666213c51fd77eede3e2d3b1437fa41558",
}


def regression(path):
    tests = list(ET.parse(path).iter("testcase"))
    require(tests and all(not any(t.find(tag) is not None for tag in ("skipped", "failure", "error"))
                          for t in tests), "gateway suite incomplete")
    groups = Counter(t.get("name").split("[")[0] for t in tests
                     if t.get("classname").endswith("test_modelshield"))
    require(len(groups) == 7 and sum(groups.values()) == 44 and len(tests) == 1506,
            "unexpected test inventory for pinned gateway")
    return dict(passed=len(tests), modelshield=groups, junit_sha256=digest(path))


def rejection(tool, work, arch, output):
    # Identical owned ELF in both roles. libm is permitted only for inference.
    target = TARGETS[arch]
    experiment(tool, work, arch, target + "-g++", target + "-strip")
    directory = work / arch / "stripped"
    manifest = directory / "artifacts.json"
    data = json.loads(manifest.read_bytes())
    publisher, server = data["artifacts"]
    require("libm.so.6" in server["needed"], "fixture missing math dependency")
    shutil.copyfile(directory / server["path"], directory / publisher["path"])
    publisher.update(server, path=ROLES["publisher"], role="publisher")
    manifest.write_text(json.dumps(data))
    rows = []
    for row in data["artifacts"]:
        rules = {key: {"decision": "pass"} for key in json.loads(POLICY.read_bytes())["rules"]}
        if row["role"] == "publisher":
            rules["elf.dependencies"]["decision"] = "reject"
        rows.append(dict(row, rules=rules))
    path = work / (arch + "-rejected.json")
    audit_case(tool, manifest, POLICY, path, 1, rows)
    shutil.copyfile(path, output / "negative.json")
    return dict(exit=1, decision="reject", rule="elf.dependencies", role="publisher",
                file_sha256=server["sha256"], report_sha256=digest(path))


def audit(args, gate, arch, work):
    path = getattr(args, arch).resolve()
    evidence = args.modelshield / "experiments/phase-10"
    reference = json.loads((evidence / (arch + ".json")).read_bytes())
    require(digest(path / "SHA256SUMS") == reference["checksums_sha256"], "different bundle")
    current = reference["joint"]
    if current:
        require(digest(args.joint) != current["observations_sha256"], "historical observations")
    output = args.output / arch
    common = [sys.executable, "-I", "-B", gate.ROOT / "tools/release_gate.py", "audit",
              "--dist", path, "--revision", REVISION, "--out", output]

    def execute(tool=args.tool, target=arch, image=None, sha=None, reason=None):
        cmd = common + ["--tool", tool, "--target-architecture", target]
        if current:
            cmd += ["--joint", args.joint, "--gateway-revision", GATEWAY,
                    "--gateway-image", image or current["gateway_image"],
                    "--joint-sha256", sha or digest(args.joint)]
        result = subprocess.run(cmd, capture_output=True, timeout=180)
        if reason:
            require(result.returncode == 2 and not output.exists() and not result.stdout
                    and json.loads(result.stderr) == dict(error=reason, audited_release=False),
                    (reason, result.stderr[:180]))
            return reason
        require(result.returncode == 0 and not result.stderr and json.loads(result.stdout) ==
                dict(mode="audit", binaryguard="pass", audited_release=True), result.stderr[:180])

    disabled = work / "disabled"
    shutil.copyfile(args.tool, disabled)
    disabled.chmod(0o400)
    blocked = [
        execute(target="amd64" if arch == "arm64" else "arm64", reason="wrong_target"),
        execute(tool=disabled, reason="tool_unavailable"),
        execute(tool=POLICY, reason="tool_digest"),
    ]
    if current:
        blocked.extend([execute(image="sha256:" + "0" * 64, reason="gateway_image_mismatch"),
                        execute(sha="0" * 64, reason="joint_digest_mismatch")])
    execute()
    receipt, _ = gate.load(output / "receipt.json")
    report, sha = gate.load(output / "report.json")
    require(receipt["report_sha256"] == sha and receipt["audited_release"] is True
            and receipt["binaryguard"] == "pass" and receipt["mode"] == "audit", "unbound report")
    for key in ("architecture", "revision", "manifest_sha256", "runtime_sha256", "checksums_sha256",
                "policy_sha256", "config_digest", "model_sha256", "version", "readelf"):
        require(receipt[key] == reference[key], "candidate drift: " + key)
    run = receipt["invocation"]
    programs = {r["path"]: r for r in receipt["readelf"]}
    context = dict(run_id=run["run_id"], start=run["start"], end=run["end"], programs=programs,
                   mode="audit", version=VERSION, manifest_sha=receipt["manifest_sha256"],
                   policy_sha=receipt["policy_sha256"])
    require(gate.validate(report, run["exit"], **context) == "pass", "invalid result")
    for key, value, reason in (("run_id", "0"*32, "wrong_run"),
                               ("manifest_sha", "0"*64, "manifest_mismatch")):
        try:
            gate.validate(report, 0, **(context | {key: value}))
        except gate.Failure as exc:
            require(str(exc) == reason, "different refusal")
            blocked.append(reason)
        else:
            raise AssertionError("accepted " + reason)
    return dict(blocked=blocked, negative=rejection(args.tool, work, arch, output))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("modelshield", "arm64", "amd64", "tool", "joint", "junit", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    for source, sha in CONSUMER.items():
        require(digest(args.modelshield / source) == sha, "consumer drift: " + source)
    sys.path.insert(0, str(args.modelshield.resolve() / "tools"))
    import release_gate as gate
    require(digest(POLICY) == digest(gate.POLICY), "policy drift")
    require(args.tool.is_absolute() and not args.tool.is_symlink()
            and digest(args.tool) == gate.configuration()[1]["binaryguard"]["sha256"], "tool")
    summary = dict(schema=1, gateway_revision=GATEWAY, regression=regression(args.junit),
                   binaryguard_revision="6ac71b3ad375aca3874f95691a9303a98e3d7d5d",
                   consumer_revision="2281c01c79aafbdf0d320b50f518b66a8d372f65", targets={})
    args.output.mkdir()
    for arch in TARGETS:
        with tempfile.TemporaryDirectory() as tmp:
            summary["targets"][arch] = audit(args, gate, arch, Path(tmp))
    shutil.copyfile(args.joint, args.output / "joint.json")
    (args.output / "acceptance.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
