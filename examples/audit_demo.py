"""Compare three outcomes on owned Linux samples. Never execute either sample."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from audit_contract import POLICY, audit_case
from identity import ROLES, TARGETS, check, experiment, run
from policy_matrix import KEYS, invoke


def demonstrate(cli, root):
    machine = run("g++", "-dumpmachine").strip()
    arch, = [name for name, triple in TARGETS.items() if triple == machine]
    # The fixture generator uses readelf and sha256sum as an independent reference.
    experiment(cli, root, arch, "g++", "strip")
    source = root / arch / "stripped"
    reports = root / "reports"
    reports.mkdir()

    def audit(name, code, expected):
        manifest = root / name / "artifacts.json"
        result = invoke(cli, manifest, POLICY, code)
        if code == 2:
            check(result == "digest_mismatch", "expected an identity error")
            rows = []
        else:
            rows = result
            rejected = {}
            for row in rows:
                check(set(row["rules"]) == KEYS, "missing policy result")
                for key, rule in row["rules"].items():
                    if rule["decision"] == "reject":
                        rejected[row["role"], key] = rule["reason"]
            check(rejected == expected, "unexpected policy decision")
        audit_case(cli, manifest, POLICY, reports / (name + ".json"), code, rows)

    shutil.copytree(source, root / "pass")
    audit("pass", 0, {})
    print("PASS    exit 0   2 files matched, 10 rules passed")

    # Hold bytes constant across roles, including the dependency on libm.
    rejected = root / "reject"
    shutil.copytree(source, rejected)
    shutil.copyfile(rejected / ROLES["inference"], rejected / ROLES["publisher"])
    manifest = rejected / "artifacts.json"
    data = json.loads(manifest.read_bytes())
    publisher, server = data["artifacts"]
    check("libm.so.6" in server["needed"], "expected the math dependency")
    publisher.update(server, role="publisher", path=ROLES["publisher"])
    manifest.write_text(json.dumps(data))
    audit("reject", 1, {("publisher", "elf.dependencies"): "unlisted_dependency"})
    print("REJECT  exit 1   libm.so.6 allowed for inference, denied for publisher")

    # Change only the manifest. The CLI must not reuse the previous decisions.
    invalid = root / "error"
    shutil.copytree(rejected, invalid)
    publisher["sha256"] = "0" * 64
    (invalid / "artifacts.json").write_text(json.dumps(data))
    audit("error", 2, {})
    print("ERROR   exit 2   digest_mismatch, no artifact decisions")
    print("OK      3 fresh v1 reports verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="keep fixtures and reports in a new directory")
    args = parser.parse_args()
    if args.output is None:
        with tempfile.TemporaryDirectory(prefix="bg-demo-") as directory:
            demonstrate(args.cli, Path(directory))
    else:
        args.output.mkdir(mode=0o700)
        demonstrate(args.cli, args.output)
