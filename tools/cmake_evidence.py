"""Collect an owned CMake/Ninja build in a new directory without running its products."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_chain import ROOT, digest, require
from modules import audit


def read(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 16 << 20)
    return json.loads(path.read_bytes())


def inside(base, name):
    path = base / name
    require(not path.is_symlink() and path.is_file())
    path = path.resolve(strict=True)
    require(path.is_relative_to(base))
    return path


def collect(source, folder, targets):
    reply = folder / ".cmake/api/v1/reply"
    index, = reply.glob("index-*.json")
    model = read(inside(reply, read(index)["reply"]["codemodel-v2"]["jsonFile"]))
    require(model["paths"] == dict(source=str(source), build=str(folder)))
    config, = model["configurations"]
    require(config["name"] == "Release")
    commands = read(folder / "compile_commands.json")
    records, bitcode, artifacts = [], [], {}
    for target in targets:
        item, = [i for i in config["targets"] if i["name"] == target]
        info = read(inside(reply, item["jsonFile"]))
        require(info["name"] == target and info["type"] in
                ("EXECUTABLE", "SHARED_LIBRARY", "STATIC_LIBRARY"))
        artifact, = info["artifacts"]
        product = inside(folder, artifact["path"])
        artifacts[target] = dict(path=artifact["path"], sha256=digest(product),
                                 kind=info["type"], dependencies=sorted(
                                     d["id"].split("::")[0] for d in info.get("dependencies", [])))
        marker = f"CMakeFiles/{target}.dir/"
        selected = [c for c in commands if marker in c.get("output", "")]
        sources = [s for s in info["sources"] if "compileGroupIndex" in s]
        require(0 < len(sources) == len(selected))
        for entry in sources:
            group = info["compileGroups"][entry["compileGroupIndex"]]
            require(group["language"] in ("C", "CXX") and not entry.get("isGenerated"))
            src = inside(source, entry["path"])
            row, = [c for c in selected if Path(c["file"]).resolve() == src]
            require(Path(row["directory"]) == folder)
            args = shlex.split(row["command"])
            driver = "clang++-18" if group["language"] == "CXX" else "clang-18"
            require(Path(args[0]).name == driver and "-save-temps=obj" in args)
            obj = inside(folder, row["output"])
            require(obj == inside(folder, args[args.index("-o")+1]))
            bc = inside(folder, obj.parent / (src.stem + ".bc"))
            require(bc not in bitcode)
            bitcode.append(bc)
            records.append(dict(target=target, source=str(src.relative_to(source)), source_sha256=digest(src),
                                command_sha256=hashlib.sha256(row["command"].encode()).hexdigest(),
                                object_sha256=digest(obj), ir_sha256=digest(bc)))
    analysis = audit(bitcode)
    require([r["ir_sha256"] for r in records] == [u["ir_sha256"] for u in analysis["units"]])
    return dict(schema="binaryguard/cmake/v1", targets=artifacts, inputs=records, analysis=analysis,
                commands_sha256=digest(folder / "compile_commands.json"), ninja_sha256=digest(folder / "build.ninja"),
                compilers={name: digest(Path(shutil.which(name))) for name in ("clang-18", "clang++-18")})


def build(source, folder, targets, options=(), jobs=2):
    require(1 <= len(targets) <= 32 and len(set(targets)) == len(targets) and 1 <= jobs <= 8)
    require(all(re.fullmatch("[A-Za-z0-9_][A-Za-z0-9_.+-]*", t) for t in targets))
    require(all(re.fullmatch("[A-Z][A-Z0-9_]*=(ON|OFF)", opt)
                and not opt.startswith(("CMAKE_", "BG_")) for opt in options))
    source = source.resolve(strict=True)
    folder.mkdir(mode=0o700)
    folder = folder.resolve()
    query = folder / ".cmake/api/v1/query"
    query.mkdir(parents=True)
    (query / "codemodel-v2").touch()
    config = ["cmake", "-S", source, "-B", folder, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
              "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", "-DCMAKE_C_COMPILER=clang-18",
              "-DCMAKE_CXX_COMPILER=clang++-18", "-DCMAKE_C_FLAGS=-fstack-protector-strong",
              "-DCMAKE_CXX_FLAGS=-fstack-protector-strong", "-DBG_TARGETS=" + ";".join(targets),
              "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + str(ROOT / "tools/capture.cmake"),
              *["-D" + opt for opt in options]]
    for command in (config, ["cmake", "--build", folder, "--parallel", str(jobs), "--target", *targets]):
        subprocess.run(command, check=True, stdout=sys.stderr, timeout=1800)
    return collect(source, folder, targets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("targets", nargs="+")
    parser.add_argument("-D", action="append", default=[])
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    try:
        data = build(args.source, args.folder, args.targets, args.D, args.jobs)
    except (ValueError, KeyError, OSError, IndexError, subprocess.SubprocessError):
        print("binaryguard: incomplete CMake build", file=sys.stderr)
        return 2
    print(json.dumps(data, sort_keys=True))
    return int(not data["analysis"]["passed"])


if __name__ == "__main__":
    sys.exit(main())
