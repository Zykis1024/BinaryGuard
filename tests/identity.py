"""Compile owned samples and compare CLI output against GNU tools. Never run the samples."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ROLES = {"publisher": "bin/modelshield-cli", "inference": "bin/modelshield-server"}
TARGETS = {"amd64": "x86_64-linux-gnu", "arm64": "aarch64-linux-gnu"}
TYPES = {"LOAD": 1, "DYNAMIC": 2, "INTERP": 3, "NOTE": 4, "PHDR": 6, "TLS": 7,
         "GNU_EH_FRAME": 0x6474e550, "GNU_STACK": 0x6474e551,
         "GNU_RELRO": 0x6474e552, "GNU_PROPERTY": 0x6474e553}


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def run(*cmd, code=0, reason=None):
    result = subprocess.run(cmd, env={**os.environ, "LC_ALL": "C"}, capture_output=True,
                            timeout=20, text=True)
    check(result.returncode == code, (cmd[1:], result.returncode, result.stderr[:500]))
    if code:
        check(not result.stdout and result.stderr.startswith("binaryguard: "), "partial result")
        if reason:
            check(result.stderr.strip() == "binaryguard: " + reason, (reason, result.stderr))
    else:
        check(not result.stderr, result.stderr[:500])
    return result.stdout


def reference(path):
    out = run("readelf", "-W", "-h", "-l", "-n", "-d", path)

    def one(pattern):
        match, = re.findall(pattern, out, flags=re.M)
        return match

    arch = {"AArch64": "arm64", "Advanced Micro Devices X86-64": "amd64"}[
        one(r"^\s*Machine:\s+(.+)$")]
    segments = []
    for line in out.splitlines():
        fields = line.split()
        if not fields or fields[0] not in TYPES or not fields[1].startswith("0x"):
            continue
        flags = "".join(fields[6:-1])
        segments.append(dict(type=TYPES[fields[0]], offset=int(fields[1], 16),
                             vaddr=int(fields[2], 16), filesz=int(fields[4], 16),
                             memsz=int(fields[5], 16), align=int(fields[-1], 16),
                             flags=sum(bit for key, bit in zip("RWE", (4, 2, 1)) if key in flags)))
    check(len(segments) == int(one(r"Number of program headers:\s+(\d+)")), "unparsed header")
    return dict(bytes=path.stat().st_size, sha256=run("sha256sum", path).split()[0],
                architecture=arch, build_id=one(r"Build ID: ([0-9a-f]+)"),
                interpreter=one(r"Requesting program interpreter: ([^\]]+)"),
                needed=re.findall(r"Shared library: \[([^\]]+)\]", out),
                entry=int(one(r"Entry point address:\s+(0x[0-9a-f]+)"), 16),
                type=one(r"^\s*Type:\s+(\w+)"), program_headers=segments)


def verify(cli, path, **kwargs):
    return run(cli, "verify", "--manifest", path, **kwargs)


def experiment(cli, root, arch, compiler, strip):
    # Create a minimal identity projection, without claiming release provenance.
    summary = {}
    for variant in ("original", "stripped"):
        directory = root / arch / variant
        (directory / "bin").mkdir(parents=True)
        common = dict(version="0.0.0", platform="linux", revision="0" * 40, architecture=arch)
        rows, observed = [], {}
        for role, name in ROLES.items():
            path = directory / name
            if variant == "original":
                run(compiler, "-std=c++20", "-O2", "-g", "-fPIE", "-pie", "-Wl,--build-id=sha1",
                    "-Wl,-z,relro,-z,now", "-ffile-prefix-map=" + str(ROOT) + "=/src",
                    ROOT / "examples" / (role + ".cpp"), "-o", path)
            else:
                run(strip, "--strip-all", "-o", path, root / arch / "original" / name)
            path.chmod(0o600)
            expected = reference(path)
            actual = json.loads(run(cli, "inspect", path))
            abi = json.loads(run(cli, "abi", path))
            check(abi["passed"] and abi["sha256"] == expected["sha256"], "ABI layout")
            check(expected == actual and actual["architecture"] == arch, (arch, role, "readelf"))
            fields = ("sha256", "build_id", "bytes", "needed")
            rows.append(dict(common, role=role, path=name, **{k: expected[k] for k in fields}))
            observed[role] = expected
        manifest = directory / "artifacts.json"
        manifest.write_text(json.dumps(dict(common, schema=1, binaryguard="pending", artifacts=rows)))
        result = json.loads(verify(cli, manifest))
        check(result["identity_match"] is True and len(result["artifacts"]) == 2, "coverage")
        check(result["manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest(),
              "manifest digest")
        for row in result["artifacts"]:
            role = row.pop("role")
            check(row.pop("path") == ROLES[role] and row == observed[role], "verified facts")
        summary[variant] = observed
    for role in ROLES:
        before, after = summary["original"][role], summary["stripped"][role]
        check(before["bytes"] > after["bytes"] and before["sha256"] != after["sha256"],
              "expected changed file after strip")
        for key in ("build_id", "needed", "interpreter", "architecture", "entry", "program_headers"):
            check(before[key] == after[key], ("changed during strip", key))
    return summary


def files(cli, root):
    path = root / "bad"
    for raw, reason in [(b"", "invalid_size"), (b"ELF", "elf_header"),
                        (bytes(64), "elf_header")]:
        path.write_bytes(raw)
        run(cli, "inspect", path, code=2, reason=reason)
    with path.open("wb") as stream:
        stream.truncate(128 * 1024 * 1024 + 1)
    run(cli, "inspect", path, code=2, reason="invalid_size")
    run(cli, "inspect", root, code=2, reason="not_regular")
    run(cli, "inspect", root / "missing", code=2, reason="open_failed")
    fifo = root / "fifo"
    os.mkfifo(fifo)
    run(cli, "inspect", fifo, code=2, reason="not_regular")
    alias = root / "alias"
    alias.symlink_to(path)
    run(cli, "inspect", alias, code=2, reason="open_failed")
    verify(cli, alias, code=2, reason="open_failed")
    for raw, reason in [(b"{", "invalid_manifest"), (b'{"a":{"b":1,"b":2}}', "duplicate_key"),
                        (b'{"x":' * 30 + b"1" + b"}" * 30, "json_depth"),
                        (b" " * 131073, "invalid_size")]:
        path.write_bytes(raw)
        verify(cli, path, code=2, reason=reason)


def mismatch(cli, directory):
    path = directory / "artifacts.json"
    raw = path.read_bytes()
    for key, value, error in (
        ("bytes", 1, "size_mismatch"), ("bytes", True, "program_fields"),
        ("sha256", "0" * 64, "digest_mismatch"), ("build_id", "0" * 40, "build_id_mismatch"),
        ("path", "../bin/modelshield-server", "program_role"),
        ("path", "/bin/modelshield-server", "program_role"),
        ("role", "publisher", "program_role"), ("version", "1.0.0", "program_identity"),
        ("revision", "a" * 40, "program_identity"), ("needed", ["wrong"], "dependencies_mismatch"),
        ("extra", True, "program_fields"),
    ):
        record = json.loads(raw)
        record["artifacts"][1][key] = value
        path.write_text(json.dumps(record))
        verify(cli, path, code=2, reason=error)
    for case in ("program_count", "duplicate_program", "architecture_mismatch"):
        record = json.loads(raw)
        rows = record["artifacts"]
        if case == "program_count":
            rows.pop()
        elif case == "duplicate_program":
            rows[1] = rows[0]
        else:
            arch = "arm64" if record["architecture"] == "amd64" else "amd64"
            for obj in [record, *rows]:
                obj["architecture"] = arch
        path.write_text(json.dumps(record))
        verify(cli, path, code=2, reason=case)
    # A verifier must look at the final bytes, even if file size and Build ID still match.
    path.write_bytes(raw)
    server = directory / ROLES["inference"]
    initial = server.read_bytes()
    server.write_bytes(initial[:-1] + bytes([initial[-1] ^ 1]))
    verify(cli, path, code=2, reason="digest_mismatch")
    server.unlink()
    verify(cli, path, code=2, reason="open_failed")
    server.symlink_to(directory / ROLES["publisher"])
    verify(cli, path, code=2, reason="open_failed")
    (directory / "bin").rename(directory / "outside")
    (directory / "bin").symlink_to("outside")
    verify(cli, path, code=2, reason="open_failed")


def malformed(cli, directory):
    sample = directory / ROLES["publisher"]
    raw = sample.read_bytes()
    segments = reference(sample)["program_headers"]
    dynamic, = [s for s in segments if s["type"] == TYPES["DYNAMIC"]]
    begin = dynamic["offset"]
    entries = range(begin, begin + dynamic["filesz"], 16)
    needed = next(i for i in entries if struct.unpack_from("<Q", raw, i)[0] == 1)
    strings = next(i for i in entries if struct.unpack_from("<Q", raw, i)[0] == 5)
    build_id = bytes.fromhex(reference(sample)["build_id"])
    build_desc = raw.index(build_id)
    for offset, fmt, value, reason in (
        (4, "B", 1, "elf_header"), (5, "B", 2, "elf_header"), (18, "H", 0, "elf_machine"),
        (32, "Q", 2**64-8, "elf_program_headers"), (56, "H", 0, "elf_program_headers"),
        (strings + 8, "Q", 2**64-1, "elf_mapping"),
        (build_desc - 8, "I", 0, "elf_build_id"),
        (needed + 8, "Q", 2**64-1, "elf_dependency_offset"),
        (needed, "Q", 0x6ffffffb, "duplicate_dynamic_tag"),  # second DT_FLAGS_1
        (needed, "QQ", (29, 2**64-1), "elf_path_offset"),  # invalid DT_RUNPATH
    ):
        bad = bytearray(raw)
        values = value if isinstance(value, tuple) else (value,)
        struct.pack_into("<" + fmt, bad, offset, *values)
        sample.write_bytes(bad)
        run(cli, "inspect", sample, code=2, reason=reason)
    sample.write_bytes(raw[:-1])
    run(cli, "inspect", sample, code=2)
    # The program-header path also works when section metadata is absent.
    no_sections = bytearray(raw)
    struct.pack_into("<Q", no_sections, 40, 0)
    struct.pack_into("<HHH", no_sections, 58, 0, 0, 0)
    sample.write_bytes(no_sections)
    actual = json.loads(run(cli, "inspect", sample))
    check(actual["program_headers"] == segments and actual["sha256"] ==
          hashlib.sha256(no_sections).hexdigest(), "section independent")


def replay(cli, root):
    observed = json.loads((root / "observations.json").read_bytes())
    for arch in TARGETS:
        for variant in ("original", "stripped"):
            directory = root / arch / variant
            verify(cli, directory / "artifacts.json")
            for role, name in ROLES.items():
                check(json.loads(run(cli, "inspect", directory / name)) == observed[arch][variant][role],
                      (arch, variant, role))
    print("Replayed 8 files and 4 manifests")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cli", type=Path)
    parser.add_argument("mode", choices=["files", "compare", "manifest", "malformed", "both", "replay"])
    parser.add_argument("--dest", type=Path)
    args = parser.parse_args()
    cli = args.cli.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if args.mode == "files":
            files(cli, root)
            return
        if args.mode == "replay":
            if args.dest is None:
                parser.error("--dest must point to an existing comparison")
            replay(cli, args.dest.resolve())
            return
        if args.mode == "both":
            if args.dest is None:
                parser.error("--dest must be a new directory")
            args.dest.mkdir(parents=True)
            root = args.dest.resolve()
            results = {}
            for arch, triple in TARGETS.items():
                results[arch] = experiment(cli, root, arch, triple + "-g++", triple + "-strip")
            (root / "observations.json").write_text(json.dumps(results, indent=2) + "\n")
            print("Compared 8 files with GNU readelf and sha256sum")
            return
        machine = run("g++", "-dumpmachine").strip()
        arch, = [key for key, value in TARGETS.items() if value == machine]
        experiment(cli, root, arch, "g++", "strip")
        directory = root / arch / "stripped"
        if args.mode == "manifest":
            mismatch(cli, directory)
        elif args.mode == "malformed":
            malformed(cli, directory)


if __name__ == "__main__":
    main()
