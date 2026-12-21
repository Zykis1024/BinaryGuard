"""Exercise whole-program policy and failure modes on owned inputs."""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build_chain import ROOT, require


def compile_unit(name, source, flag="-fstack-protector-strong"):
    out = Path(tmp) / f"{name}.bc"
    subprocess.run(["clang-18", "-x", "c", flag, "-emit-llvm", "-c", "-", "-o", out],
                   input=source.encode(), check=True)
    return out


def expect(code, *args):
    outcome = subprocess.run([sys.executable, "-I", ROOT / "tools/modules.py", *args],
                             capture_output=True, timeout=45)
    require(outcome.returncode == code)
    if code == 2:
        require(not outcome.stdout)
    else:
        import json
        result = json.loads(outcome.stdout)
        require(result["passed"] == (code == 0))
        return result


with tempfile.TemporaryDirectory() as tmp:
    first = compile_unit("entry", "extern int f(int); int main(void){return f(3);}")
    source = "int f(int x){return x+1;}"
    last = compile_unit("last", source)
    weak = compile_unit("weak", source, "-fno-stack-protector")
    empty = compile_unit("empty", "extern int g(void);")
    valid = expect(0, first, last, empty)
    require(valid["linked"]["definitions"] == 2 and valid["optimized"]["passed"])
    require(expect(1, first, weak)["failed_units"] == [1])
    expect(1, empty)
    expect(2, first, last, weak)
    expect(2, first, first)
    last.write_bytes(b"incomplete")
    expect(2, first, last)
    print("multi-unit checks passed")
