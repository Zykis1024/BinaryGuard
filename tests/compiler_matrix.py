"""Differential checks on locally compiled, never executed GNU/Linux samples."""
from itertools import product
import json
from pathlib import Path
import resource
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from identity import ROOT, TARGETS, check, reference, run
from scan import POLICY, invoke


def matrix(cli, folder):
    rows, times = [], []
    for arch, family, opt, lang, binding in product(
            TARGETS, ("gcc", "clang"), ("-O0", "-O2"), ("c", "cpp"), ("now", "lazy")):
        triple = TARGETS[arch]
        cpp = lang == "cpp"
        compiler = ([triple + ("-g++" if cpp else "-gcc")] if family == "gcc"
                    else ["clang++-18" if cpp else "clang-18", "--target=" + triple])
        full, small = folder / "full", folder / "small"
        source = ROOT / "examples" / ("publisher.cpp" if cpp else "chain.c")
        run(*compiler, opt, "-g", "-fPIE", "-pie", "-Wl,--build-id=sha1,-z,relro,-z," + binding,
            "-Wl,-z,noexecstack,--as-needed", source, "-o", full)
        run(triple + "-strip", "--strip-all", "-o", small, full)
        both = []
        for path in (full, small):
            path.chmod(0o600)
            expected = reference(path)
            start = time.monotonic_ns()
            actual = json.loads(run(cli, "inspect", path))
            times.append((time.monotonic_ns() - start) / 1e6)
            check(actual == expected and actual["architecture"] == arch, "readelf mismatch")
            abi = json.loads(run(cli, "abi", path))
            check(abi["passed"] and abi["sha256"] == actual["sha256"], "layout")
            report = invoke(cli, ["--policy", POLICY, path], int(binding == "lazy"))
            row, = report["artifacts"]
            changed = [k for k, v in row["rules"].items() if v["status"] != "pass"]
            check(changed == (["elf.full_relro"] if binding == "lazy" else []) and
                  row["sha256"] == expected["sha256"], "policy mismatch")
            both.append(actual)
        left, right = both
        check(left["bytes"] > right["bytes"] and left["sha256"] != right["sha256"]
              and all(left[k] == right[k] for k in left if k not in {"sha256", "bytes"}),
              "unexpected strip delta")
        rows.append(dict(arch=arch, family=family, lang=lang, opt=opt, binding=binding,
                         build_id=left["build_id"], full=left["sha256"], small=right["sha256"]))
    # Retaining an unused dependency must be visible even on a fully hardened link.
    for triple in TARGETS.values():
        extra = folder / "unused"
        run(triple + "-gcc", "-fPIE", "-pie", "-Wl,-z,relro,-z,now,--no-as-needed",
            ROOT / "examples/chain.c", "-lm", "-o", extra)
        extra.chmod(0o600)
        rejected, = invoke(cli, ["--policy", POLICY, extra], 1)["artifacts"]
        check("libm.so.6" in reference(extra)["needed"] and
              rejected["denied"] == ["libm.so.6"], "ignored unused dependency")
    return dict(schema="binaryguard/compiler-matrix/v1", pairs=rows, inspected=len(times),
                median_inspect_ms=round(statistics.median(times), 3),
                peak_child_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(matrix(Path(sys.argv[1]).resolve(strict=True), Path(folder)), sort_keys=True))
