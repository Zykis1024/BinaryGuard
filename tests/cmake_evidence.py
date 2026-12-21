"""Two clean builds plus missing, stale and inconsistent evidence."""
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cmake_evidence import build, collect, require


def reject(fn):
    try:
        fn()
    except (OSError, ValueError):
        return
    raise AssertionError("invalid build accepted")


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    src = root / "src"
    src.mkdir()
    (src / "CMakeLists.txt").write_text("""cmake_minimum_required(VERSION 3.24)
project(Tiny LANGUAGES C CXX)
add_library(answer STATIC answer.c)
add_executable(owned entry.cpp)
target_link_libraries(owned PRIVATE answer)
""")
    (src / "answer.c").write_text("int answer(void){return 2;}")
    (src / "entry.cpp").write_text('extern "C" int answer(void); int main(){return answer();}')
    dest = root / "first"
    targets = ["answer", "owned"]
    a = build(src, dest, targets)
    b = build(src, root / "second", targets)
    require(a["analysis"]["passed"] and a["targets"] == b["targets"])
    require(len(a["inputs"]) == 2 and a["targets"]["owned"]["dependencies"] == ["answer"])
    reject(lambda: build(src, dest, targets))
    reject(lambda: build(src, root / "bad", ["--version"]))
    reject(lambda: build(src, root / "bad", targets, ["CMAKE_C_FLAGS=OFF"]))
    db = dest / "compile_commands.json"
    original = db.read_bytes()
    db.write_text(json.dumps(json.loads(original)[:-1]))
    reject(lambda: collect(src, dest, targets))
    db.write_bytes(original)
    next(dest.rglob("entry.bc")).unlink()
    reject(lambda: collect(src, dest, targets))
    print("CMake evidence tests passed")
