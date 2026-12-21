"""Replay an owned, single-translation-unit Linux build. Never execute the output."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from ir_check import assess

INPUTS = ("chain.c", "evidence.c", "standalone.json")
PRODUCTS = ("unit.bc", "unit.o", "sample")
STEPS = [
    ["-O2", "-fPIE", "-fstack-protector-strong", "-emit-llvm", "-c", "chain.c", "-o", "unit.bc"],
    ["-O2", "-fPIE", "-c", "unit.bc", "-o", "unit.o"],
    ["-pie", "-Wl,-z,now,-z,relro,-z,noexecstack,--build-id=sha1", "unit.o", "-o", "sample"],
]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(ok):
    if not ok:
        raise ValueError("inconsistent build evidence")


def build(folder, steps=STEPS):
    def run(*args):
        return subprocess.run(args, check=True, cwd=folder, capture_output=True, timeout=45).stdout

    folder.mkdir(mode=0o700)
    for name in INPUTS:
        shutil.copyfile(ROOT / ("policies" if name.endswith("json") else "examples") / name,
                        folder / name)
    release = ROOT / "build/release"
    cli, plugin = release / "binaryguard", release / "libbg_ir.so"
    clang, opt = (Path(shutil.which(x) or x).resolve(strict=True) for x in ("clang-18", "opt-18"))
    linker = run(clang, "-print-prog-name=ld").decode().strip()
    tools = dict(compiler=clang, linker=Path(shutil.which(linker) or linker),
                 opt=opt, plugin=plugin, scanner=cli)
    run(clang, *steps[0])
    ir = assess(opt, plugin, folder / "unit.bc")
    require(ir["passed"] and ir["definitions"] == 2)
    run(clang, *steps[1])
    run(clang, *steps[2])
    (folder / "sample").chmod(0o600)
    elf = json.loads(run(cli, "inspect", "sample"))
    abi = json.loads(run(cli, "abi", "sample"))
    scan = json.loads(run(cli, "scan", "--policy", "standalone.json", "sample"))
    hashes = {n: digest(folder / n) for n in INPUTS + PRODUCTS}
    row, = scan["artifacts"]
    require(abi["passed"] and scan["decision"] == "pass" and
            hashes["sample"] == elf["sha256"] == abi["sha256"] == row["sha256"] and
            hashes["unit.bc"] == ir["ir_sha256"] and
            hashes["standalone.json"] == scan["policy_sha256"])
    receipt = dict(schema="binaryguard/build-chain/v1", files=hashes,
                   tools={k: digest(v) for k, v in tools.items()}, commands=steps,
                   ir=ir, elf=elf, abi=abi, scan=scan)
    (folder / "receipt.json").write_text(json.dumps(receipt, sort_keys=True) + "\n")
    return digest(folder / "receipt.json")


def replay(folder, expected):
    # No path, command or build input is taken from the candidate receipt.
    with tempfile.TemporaryDirectory() as tmp:
        clean = Path(tmp) / "build"
        require(build(clean) == expected)
        for name in (*INPUTS, *PRODUCTS, "receipt.json"):
            path = folder / name
            require(not path.is_symlink() and path.is_file() and
                    path.stat().st_size == (clean / name).stat().st_size and
                    digest(clean / name) == digest(path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dest", type=Path)
    parser.add_argument("--replay", metavar="TRUSTED_SHA256")
    args = parser.parse_args()
    if args.replay is None:
        print(build(args.dest.resolve()))
    else:
        replay(args.dest.resolve(), args.replay)
