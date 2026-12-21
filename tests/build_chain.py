"""Replay with independent inputs and reject both policy and identity drift."""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build_chain import STEPS, build, digest, replay, require


def rejects(fn, error=ValueError):
    try:
        fn()
    except error:
        return
    raise AssertionError("negative control accepted")


with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp) / "bundle"
    expected = build(folder)
    replay(folder, expected)
    rejects(lambda: replay(folder, "0" * 64))
    for name in ("evidence.c", "unit.bc", "unit.o", "sample", "standalone.json", "receipt.json"):
        path = folder / name
        data = path.read_bytes()
        path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        rejects(lambda: replay(folder, digest(folder / "receipt.json")))
        path.write_bytes(data)
    weak = [s.copy() for s in STEPS]
    weak[0][2] = "-fno-stack-protector"
    rejects(lambda: build(Path(temp) / "weak", weak))
    require(not (Path(temp) / "weak/unit.o").exists())
    lazy = [s.copy() for s in STEPS]
    lazy[-1][1] = lazy[-1][1].replace("now", "lazy")
    rejects(lambda: build(Path(temp) / "lazy", lazy), subprocess.CalledProcessError)
    require((Path(temp) / "lazy/sample").exists() and not (Path(temp) / "lazy/receipt.json").exists())
    print("replayed chain", expected)
