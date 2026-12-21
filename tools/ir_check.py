"""Check compiler policy on a trusted local IR build, without executing it."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

FIELDS = {"definitions", "required", "strong", "basic", "unspecified",
          "address_sanitizer", "frame_pointer_all"}


def assess(opt, plugin, source, *, limit=16 << 20):
    with source.open("rb") as stream:
        snapshot = stream.read(limit + 1)
    if not 0 < len(snapshot) <= limit:
        raise ValueError("invalid IR size")
    result = subprocess.run([opt, "-load-pass-plugin", plugin, "-passes=binaryguard-evidence",
                             "-disable-output", "-"], input=snapshot, capture_output=True, timeout=30)
    if result.returncode or len(result.stderr) > 2048 or result.stdout:
        raise ValueError("invalid plugin output")
    report = json.loads(result.stderr)
    if (not isinstance(report, dict) or set(report) != FIELDS | {"schema", "llvm"} or
            report["schema"] != "binaryguard/ir/v1" or report["llvm"] != 18 or
            any(type(report[k]) is not int or not 0 <= report[k] <= report["definitions"]
                for k in FIELDS) or sum(report[k] for k in ("required", "strong", "basic",
                                                          "unspecified")) != report["definitions"]):
        raise ValueError("invalid counts")
    report["ir_sha256"] = hashlib.sha256(snapshot).hexdigest()
    report["passed"] = 0 < report["definitions"] == report["strong"] + report["required"]
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--opt", required=True, type=Path)
    parser.add_argument("--plugin", required=True, type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    try:
        report = assess(args.opt.resolve(strict=True), args.plugin.resolve(strict=True), args.source)
    except (OSError, ValueError, subprocess.SubprocessError):
        print("binaryguard: IR analysis failed", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(not report["passed"])


if __name__ == "__main__":
    sys.exit(main())
