"""Check IR preservation and aggregated attributes on a controlled module."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

opt, plugin, script = sys.argv[1:]
header = "declare void @imported()\ndefine available_externally void @external() { ret void }\n"
strong = header + ('define void @private_label() sspstrong sanitize_address "frame-pointer"="all" '
                   '{ ret void }\ndefine void @another() sspreq { ret void }\n')
mixed = strong + "define void @basic() ssp { ret void }\ndefine void @other() { ret void }\n"

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "sample.ll"
    for ir, code, counts in [(strong, 0, (2, 1, 1, 0, 0, 1, 1)),
                             (mixed, 1, (4, 1, 1, 1, 1, 1, 1)),
                             (header, 1, (0,) * 7), ("invalid", 2, None)]:
        path.write_text(ir)
        cmd = [sys.executable, "-I", script, "--opt", opt, "--plugin", plugin, path]
        p = subprocess.run(cmd, capture_output=True, timeout=45)
        if p.returncode != code or b"private_label" in p.stdout + p.stderr:
            raise AssertionError((p.returncode, p.stderr))
        if code == 2:
            if p.stdout:
                raise AssertionError("partial evidence")
            continue
        data = json.loads(p.stdout)
        if (data["passed"] != (code == 0) or data["ir_sha256"] != hashlib.sha256(ir.encode()).hexdigest()
                or tuple(data[k] for k in ("definitions", "strong", "required", "basic", "unspecified",
                                          "address_sanitizer", "frame_pointer_all")) != counts):
            raise AssertionError(data)
        cmd = [opt, "-S", path, "-o", "-"]
        baseline = subprocess.check_output(cmd, timeout=20)
        after = subprocess.run([*cmd, "-load-pass-plugin", plugin, "-passes=binaryguard-evidence"],
                               capture_output=True, check=True, timeout=20)
        if baseline != after.stdout:
            raise AssertionError("IR was modified")
