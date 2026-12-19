"""Build unexecuted, owned ELF fixtures. Derive each identity from independent GNU tools."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_contract import audit_case, race
from identity import ROOT, ROLES, TARGETS, check, reference, run

POLICY = ROOT / "policies/modelshield-v1.json"
PIN = "2552f0389627e406b818d3678f148207ea9e3a32baf2208bb51f193b7b073cf0"
KEYS = {"elf.pie", "elf.full_relro", "elf.nx_stack", "elf.no_search_path", "elf.dependencies"}
NON_PIE = ["-fno-pie", "-no-pie"]
LAZY = ["-Wl,-z,lazy"]
EXEC_STACK = ["-Wl,-z,execstack"]
SEARCH = ["-Wl,--enable-new-dtags,-rpath,/fixture"]
EXTRA = ["-Wl,--no-as-needed", "-latomic", "-Wl,--as-needed"]
# Expected failures are independent of BinaryGuard output.
CASES = {
    "baseline": ([], {}),
    "non_pie": (NON_PIE, {"elf.pie": "not_dyn"}),
    "partial_relro": (LAZY, {"elf.full_relro": "lazy_binding"}),
    "no_relro": (["-Wl,-z,norelro"], {"elf.full_relro": "missing_relro"}),
    "stack": (EXEC_STACK, {"elf.nx_stack": "executable_stack"}),
    "rpath": (["-Wl,--disable-new-dtags,-rpath,/fixture"], {"elf.no_search_path": "rpath"}),
    "runpath": (SEARCH, {"elf.no_search_path": "runpath"}),
    "empty_runpath": (["-Wl,--enable-new-dtags,-rpath="], {"elf.no_search_path": "runpath"}),
    "extra_library": (EXTRA, {"elf.dependencies": "unlisted_dependency"}),
    "interpreter": (["-Wl,--dynamic-linker=/lib/fixture.so"], {"elf.dependencies": "wrong_interpreter"}),
    "role": ([], {}),
    "combined": (NON_PIE + LAZY + EXEC_STACK + SEARCH + EXTRA,
                 {"elf.pie": "not_dyn", "elf.full_relro": "lazy_binding",
                  "elf.nx_stack": "executable_stack", "elf.no_search_path": "runpath",
                  "elf.dependencies": "unlisted_dependency"}),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(cli, manifest, policy, expected):
    args = [cli, "check", "--manifest", manifest, "--policy", policy]
    result = subprocess.run(args, text=True, capture_output=True, timeout=15)
    check(result.returncode == expected, (expected, result.returncode, result.stderr[:300]))
    if expected == 2:
        check(not result.stdout and result.stderr.startswith("binaryguard: "), "partial check")
        return result.stderr.strip().split(": ", 1)[1]
    check(not result.stderr, result.stderr[:300])
    data = json.loads(result.stdout)
    check(data["mode"] == "check" and "run_type" not in data, "non-audit output")
    check(data["manifest_sha256"] == digest(manifest) and data["policy_sha256"] == digest(policy),
          "unbound check")
    check(data["decision"] == ("reject" if expected else "pass"), "aggregate")
    source = json.loads(manifest.read_bytes())
    check(all(data[k] == source[k] for k in ("revision", "version")), "source metadata")
    rows = data["artifacts"]
    check([r["path"] for r in rows] == sorted(ROLES.values()), "coverage or order")
    return rows


def invalid(cli, root):
    path = root / "policy.json"
    missing = root / "absent"
    # All invalid policies must fail before the nonexistent input is opened.
    for reason, edit in [
        ("policy_rules", lambda p: p["rules"].pop()),
        ("policy_rules", lambda p: p["rules"].append("elf.unknown")),
        ("policy_duplicate", lambda p: p["rules"].append("elf.pie")),
        ("policy_fields", lambda p: p.update(skip=True)),
        ("policy_fields", lambda p: p["programs"].pop(ROLES["publisher"])),
        ("policy_schema", lambda p: p.update(schema=True)),
        ("policy_architectures", lambda p: p["architectures"].append("other")),
        ("policy_role", lambda p: p["programs"][ROLES["publisher"]].update(role="inference")),
        ("policy_loader", lambda p: p["loaders"].update(arm64="../lib")),
        ("policy_library", lambda p: p["common"].append("*")),
        ("policy_library", lambda p: p["common"].append(p["loaders"]["amd64"])),
        ("invalid_policy", lambda p: p["common"].append(1)),
    ]:
        config = json.loads(POLICY.read_bytes())
        edit(config)
        path.write_text(json.dumps(config))
        check(invoke(cli, missing, path, 2) == reason, reason)
    for raw, reason in [(b'{"a":0,"a":1}', "duplicate_key"), (b"{", "invalid_policy"),
                        (POLICY.read_bytes() + b"\0x", "invalid_json"),
                        (b"x" * 131073, "invalid_size")]:
        path.write_bytes(raw)
        check(invoke(cli, missing, path, 2) == reason, reason)


def matrix(cli, root, arch, compiler, strip):
    directory = root / arch
    (directory / "bin").mkdir(parents=True)
    manifest = directory / "artifacts.json"
    common = dict(platform="linux", architecture=arch, version="0.0.0", revision="0" * 40)
    summary = {}
    for case, (flags, failures) in CASES.items():
        records = []
        for role, name in ROLES.items():
            target = directory / name
            # Hold the binary constant to isolate the role-dependent libm exception.
            if case == "role" and role == "inference":
                shutil.copyfile(directory / ROLES["publisher"], target)
            else:
                source = "inference" if case == "role" else role
                run(compiler, "-std=c++20", "-O2", "-fPIE", "-pie", "-fno-builtin-sqrt",
                    "-Wl,--build-id=sha1,-z,relro,-z,now,-z,noexecstack",
                    ROOT / "examples" / (source + ".cpp"), *flags, "-o", target)
                run(strip, "--strip-all", target)
            target.chmod(0o600)
            ref = reference(target)
            check(ref["architecture"] == arch, "target")
            if case == "empty_runpath":
                check("Library runpath: []" in run("readelf", "-Wd", target), "empty tag")
            records.append(dict(common, path=name, role=role,
                                **{k: ref[k] for k in ("bytes", "sha256", "build_id", "needed")}))
        if case == "role":
            check(records[0]["sha256"] == records[1]["sha256"] and
                  "libm.so.6" in records[0]["needed"], "role control")
        config = dict(common, schema=1, binaryguard="pending", artifacts=records)
        manifest.write_text(json.dumps(config))
        exit_code = int(bool(failures) or case == "role")
        try:
            rows = invoke(cli, manifest, POLICY, exit_code)
        except AssertionError:
            print(arch, case, [(row["role"], row["needed"]) for row in records], file=sys.stderr)
            indicators = ("Type:", "GNU_RELRO", "GNU_STACK", "FLAGS", "PATH", "interpreter:")
            for name in ROLES.values():
                output = run("readelf", "-Whld", directory / name)
                print([line.strip() for line in output.splitlines()
                       if any(key in line for key in indicators)], file=sys.stderr)
            raise
        audit_case(cli, manifest, POLICY, root / f"{arch}-{case}.json", exit_code, rows)
        summary[case] = {}
        for row, record in zip(rows, records):
            check(all(row[k] == record[k] for k in ("role", "architecture", "sha256", "build_id")),
                  "wrong artifact")
            expected = failures
            if case == "role" and row["role"] == "publisher":
                expected = {"elf.dependencies": "unlisted_dependency"}
            rules = row["rules"]
            check(set(rules) == KEYS and all(v["reason"] and v["decision"] in ("pass", "reject")
                                            for v in rules.values()), "incomplete results")
            rejected = {k: v["reason"] for k, v in rules.items() if v["decision"] == "reject"}
            check(rejected == expected, (case, arch, row["role"], rejected, expected))
            check(row["decision"] == ("reject" if rejected else "pass"), "artifact decision")
            summary[case][row["role"]] = rejected
        if case == "baseline":
            race(cli, manifest, root / f"{arch}-race.json", rows)
            custom = json.loads(POLICY.read_bytes())
            custom["programs"][ROLES["inference"]]["additional"] = []
            stricter = directory / "stricter.json"
            stricter.write_text(json.dumps(custom))
            first, second = invoke(cli, manifest, stricter, 1)
            check(first["decision"] == "pass" and second["rules"]["elf.dependencies"]["decision"]
                  == "reject", "policy not applied")
        if case in ("baseline", "combined"):
            check(invoke(cli, manifest, POLICY, exit_code) == rows, "non-deterministic")
            shuffled = json.loads(POLICY.read_bytes())
            shuffled["rules"].reverse()
            shuffled["common"].reverse()
            policy_path = directory / "shuffled.json"
            policy_path.write_text(json.dumps(shuffled))
            records.reverse()
            for record in records:
                record["needed"].reverse()
            manifest.write_text(json.dumps(config))
            check(invoke(cli, manifest, policy_path, exit_code) == rows, "order changed decisions")
            audit_case(cli, manifest, policy_path, root / f"{arch}-{case}-order.json", exit_code, rows)
            records[-1]["sha256"] = "0" * 64
            manifest.write_text(json.dumps(config))
            check(invoke(cli, manifest, POLICY, 2) == "digest_mismatch", "input error precedence")
            audit_case(cli, manifest, POLICY, root / f"{arch}-{case}-error.json", 2)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cli", type=Path)
    parser.add_argument("mode", choices=["invalid", "native", "both"])
    args = parser.parse_args()
    check(digest(POLICY) == PIN, "unexpected policy revision")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if args.mode == "invalid":
            invalid(args.cli, root)
            return
        if args.mode == "native":
            triple = run("g++", "-dumpmachine").strip()
            arch, = [k for k, v in TARGETS.items() if v == triple]
            matrix(args.cli, root, arch, "g++", "strip")
            return
        results = {arch: matrix(args.cli, root, arch, target + "-g++", target + "-strip")
                   for arch, target in TARGETS.items()}
        print(json.dumps({"policy_sha256": PIN, "rules_per_program": len(KEYS),
                          "rejected_rules": results}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
