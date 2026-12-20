"""Package our own Linux release CLI, never load or execute a candidate ELF."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from runtime import TARGETS, POLICY, expected_rows
from audit_contract import audit_case

PACKAGES = ("libc6", "libstdc++6", "libgcc-s1", "libssl3t64", "libtinfo6", "libzstd1",
            "zlib1g", "g++", "binutils", "llvm-18-dev", "libssl-dev", "nlohmann-json3-dev",
            "cmake", "ninja-build")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args):
    return subprocess.check_output(args, env={**os.environ, "LC_ALL": "C"}, text=True).strip()


def metadata(tool, revision):
    info = json.loads(run(tool, "version", "--json"))
    arch = run("dpkg", "--print-architecture")
    if arch not in ("amd64", "arm64") or not info["audit_available"]:
        raise ValueError("unsupported build")
    elf = run("readelf", "-Whldn", tool)
    needed = sorted(re.findall(r"Shared library: \[([^\]]+)\]", elf))
    stack, = [line for line in elf.splitlines() if "GNU_STACK" in line]
    if not (re.search(r"Type:\s+DYN", elf) and "PIE" in elf and "GNU_RELRO" in elf
            and "BIND_NOW" in elf and " RW " in stack and "RPATH" not in elf
            and "RUNPATH" not in elf and "libcrypto.so.3" in needed):
        raise ValueError("unexpected release flags")
    # Resolve dependencies only for the locally built, trusted tool.
    resolved = run("ldd", tool)
    if "not found" in resolved:
        raise ValueError("incomplete runtime")
    libs = sorted({Path(p).name for p in re.findall(r"(/\S+) \(0x", resolved)})
    if not set(needed).issubset(libs):
        raise ValueError("unresolved dependency")
    packages = dict(line.split() for line in run(
        "dpkg-query", "-W", "-f=${Package} ${Version}\\n", *PACKAGES).splitlines())
    return dict(schema=1, tool=info, revision=revision, system="linux", architecture=arch,
                bytes=tool.stat().st_size, sha256=sha(tool), needed=needed, runtime=libs,
                build_id=re.search(r"Build ID: (\w+)", elf)[1], packages=packages,
                compiler=run("c++", "--version").splitlines()[0], preset="release",
                policy_sha256=sha(ROOT / "policies/modelshield-v1.json"),
                schema_sha256=sha(ROOT / "contracts/v1/report.schema.json"))


def pack(directory, target):
    # Normalize paths, timestamps, owners and modes, including the gzip header.
    with target.open("xb") as dest, gzip.GzipFile(filename="", fileobj=dest, mode="wb", mtime=0) as gz:
        with tarfile.open(mode="w|", fileobj=gz, format=tarfile.USTAR_FORMAT) as archive:
            for path in sorted(directory.rglob("*")):
                if path.is_dir():
                    continue
                item = tarfile.TarInfo(path.relative_to(directory.parent).as_posix())
                item.mode = 0o755 if path.name == "binaryguard" else 0o644
                item.size = path.stat().st_size
                with path.open("rb") as data:
                    archive.addfile(item, data)


def build(out, revision, samples):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("expected full source commit")
    cache = (ROOT / "build/release/CMakeCache.txt").read_text()
    if "CMAKE_BUILD_TYPE:STRING=Release\n" not in cache or "BINARYGUARD_SANITIZE:BOOL=OFF" not in cache:
        raise ValueError("expected release build")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        prefix = root / "stage"
        run("cmake", "--install", ROOT / "build/release", "--prefix", prefix, "--strip")
        info = metadata(prefix / "bin/binaryguard", revision)
        info["samples"] = {}
        for target in TARGETS:
            manifest = samples / target / "stripped/artifacts.json"
            rows = expected_rows(manifest)
            for index, tool in enumerate((ROOT / "build/release/binaryguard", prefix / "bin/binaryguard")):
                audit_case(tool, manifest, POLICY, root / f"{target}-{index}", 0, rows)
            info["samples"][target] = sha(manifest)
        name = f"binaryguard-{info['tool']['version']}-linux-{info['architecture']}"
        folder = prefix.rename(root / name)
        for source in ("policies/modelshield-v1.json", "policies/standalone.json", "contracts/v1/report.schema.json",
                       "docs/installation.md", "LICENSE", "THIRD_PARTY.md"):
            shutil.copyfile(ROOT / source, folder / Path(source).name)
        notices = folder / "notices"
        notices.mkdir()
        for package in ("llvm-18-dev", "nlohmann-json3-dev", "libssl-dev"):
            shutil.copyfile(Path("/usr/share/doc") / package / "copyright", notices / package)
        shutil.copyfile("/usr/share/common-licenses/Apache-2.0", notices / "Apache-2.0")
        (folder / "build.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n")
        entries = [f"{sha(p)}  {p.relative_to(folder)}\n"
                   for p in sorted(folder.rglob("*")) if p.is_file()]
        (folder / "SHA256SUMS").write_text("".join(entries))
        archive = root / (name + ".tar.gz")
        pack(folder, archive)
        repeat = root / "repeat.gz"
        pack(folder, repeat)
        if sha(archive) != sha(repeat):
            raise ValueError("unstable archive")
        out.mkdir(parents=True)
        shutil.copyfile(archive, out / archive.name)
        shutil.copyfile(folder / "build.json", out / (name + ".json"))
        (out / (archive.name + ".sha256")).write_text(f"{sha(archive)}  {archive.name}\n")
        print(name, sha(archive), info["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("revision")
    parser.add_argument("samples", type=Path)
    args = parser.parse_args()
    build(args.output, args.revision, args.samples.resolve())
