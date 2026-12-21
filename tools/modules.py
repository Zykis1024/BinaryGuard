"""Check owned translation units before and after LLVM linking and O2."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_chain import ROOT, digest, require
from ir_check import assess


def audit(files):
    require(1 <= len(files) <= 128)
    plugin = ROOT / "build/release/libbg_ir.so"
    opt, link = (Path(shutil.which(name) or name).resolve(strict=True)
                 for name in ("opt-18", "llvm-link-18"))
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        units, inputs, identities = [], [], set()
        total = 0
        for i, source in enumerate(files):
            require(source.is_file() and not source.is_symlink())
            stat = source.stat()
            identities.add((stat.st_dev, stat.st_ino))
            total += stat.st_size
            require(len(identities) == i+1 and 0 < stat.st_size <= 16 << 20 and total <= 128 << 20)
            name = f"unit{i}.bc"
            with source.open("rb") as src:
                data = src.read(stat.st_size+1)
            require(len(data) == stat.st_size)
            (folder / name).write_bytes(data)
            units.append(assess(opt, plugin, folder / name))
            inputs.append(name)
        for command in ([link, *inputs, "-o", "linked.bc"],
                        [opt, "-passes=default<O2>", "linked.bc", "-o", "optimized.bc"]):
            subprocess.run(command, check=True, cwd=folder, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=120)
        linked, optimized = (assess(opt, plugin, folder / name, limit=128 << 20)
                             for name in ("linked.bc", "optimized.bc"))
        # A declaration-only TU has no obligations. The linked image must have definitions.
        failed = [i for i, unit in enumerate(units) if unit["definitions"] and not unit["passed"]]
        return dict(schema="binaryguard/modules/v1", units=units, linked=linked, optimized=optimized,
                    failed_units=failed, tools={t.name: digest(t) for t in (plugin, opt, link)},
                    passed=not failed and linked["passed"] and optimized["passed"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    try:
        report = audit(parser.parse_args().files)
    except (OSError, subprocess.SubprocessError, ValueError):
        print("binaryguard: invalid module set", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(not report["passed"])


if __name__ == "__main__":
    sys.exit(main())
