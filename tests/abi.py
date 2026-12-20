"""Synthetic metadata only. Files contain no instructions and are never run."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile


def sample(arm=False, *, wrong_loader=False, entry=0x450, align=4096, delta=0,
           second=4096, textrel=0, declared=False, late=False):
    data = bytearray(8192)
    elf = b"\x7fELF\x02\x01\x01" + bytes(9)
    struct.pack_into("<16sHHIQQQIHHHHHH", data, 0, elf, 3, 183 if arm else 62,
                     1, entry, 64, 0, 0, 64, 56, 5, 0, 0, 0)
    loader = b"/lib/ld-linux-aarch64.so.1\0" if arm != wrong_loader else b"/lib64/ld-linux-x86-64.so.2\0"
    data[400:400 + len(loader)] = loader
    struct.pack_into("<III4s20s", data, 448, 4, 20, 3, b"GNU\0", bytes(range(20)))
    headers = [(3, 4, 400, 400, len(loader), 1), (4, 4, 448, 448, 36, 4),
               (1, 5, 0, 0, 2048, align), (1, 6, second, second, 512, 4096),
               (2, 6, second, second + delta, 64, 8)]
    if late:
        headers[0], headers[2] = headers[2], headers[0]
    for i, (kind, flags, offset, address, size, alignment) in enumerate(headers):
        struct.pack_into("<IIQQQQQQ", data, 64 + i * 56, kind, flags, offset,
                         address, address, size, size, alignment)
    struct.pack_into("<QQQQQQQQ", data, second, 5, 600, 10, 1, 22 if declared else 30, textrel, 0, 0)
    return data


def exercise(cli, path):
    for reason, options in [(None, {}), (None, dict(arm=True)),
                            ("executable_entry", dict(entry=2048)),
                            ("canonical_interpreter", dict(wrong_loader=True)),
                            ("canonical_interpreter", dict(late=True)),
                            ("congruent_loads", dict(align=3)),
                            ("mapped_dynamic", dict(delta=8)),
                            ("separate_wx_pages", dict(second=3072)),
                            ("no_text_relocations", dict(textrel=4)),
                            ("no_text_relocations", dict(declared=True))]:
        raw = sample(**options)
        path.write_bytes(raw)
        result = subprocess.run([cli, "abi", path], capture_output=True, timeout=10)
        if not result.stdout:
            raise AssertionError((options, result.stderr))
        report = json.loads(result.stdout)
        failed = [name for name, passed in report["checks"].items() if not passed]
        if (result.returncode != int(bool(reason)) or result.stderr or report["passed"] != (not reason)
                or report["sha256"] != hashlib.sha256(raw).hexdigest()
                or failed != ([reason] if reason else [])):
            raise AssertionError((reason, report))
    path.write_bytes(b"invalid")
    result = subprocess.run([cli, "abi", path], capture_output=True, timeout=10)
    if result.returncode != 2 or result.stdout:
        raise AssertionError("malformed input")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        exercise(sys.argv[1], Path(d).resolve() / "metadata")
