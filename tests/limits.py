"""Resource boundaries, exception recovery and repeated library calls on owned fixtures."""
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_contract import POLICY, audit_case, command, deny, require
from identity import ROLES, TARGETS, experiment, run
from policy_matrix import invoke

LIMIT = 128 * 1024


def boundaries(cli, cycles, root):
    dist = root / "dist"
    dist.mkdir()
    manifest = dist / "artifacts.json"
    policy = root / "policy.json"
    out = root / "out"
    manifest.write_bytes(b"{")
    run(cycles, manifest, POLICY, out)
    require(not out.exists() and not list(root.glob(".binaryguard-*")), "cycle residue")
    for size in (0, LIMIT + 1):
        for bad in (policy, manifest):
            policy.write_bytes(POLICY.read_bytes())
            manifest.write_bytes(b"{")
            bad.write_bytes(b" " * size)
            deny(command(cli, manifest, policy, out, "f" * 32), "invalid_size")
            require(not out.exists(), "unbound report")
    policy.write_bytes(POLICY.read_bytes().ljust(LIMIT))
    for index, raw in enumerate((b"{", b'{"k":' * 26 + b'0' + b'}' * 26,
                                 b'{"schema":1,"schema":2}', b'{"schema":1}\x00')):
        manifest.write_bytes(raw)
        audit_case(cli, manifest, policy, root / f"error-{index}", 2)


def recover(cli, root):
    machine = run("g++", "-dumpmachine").strip()
    arch, = [key for key, target in TARGETS.items() if target == machine]
    experiment(cli, root, arch, "g++", "strip")
    dist = root / arch / "stripped"
    path = dist / ROLES["inference"]
    original = path.read_bytes()
    manifest = dist / "artifacts.json"
    raw = manifest.read_bytes()
    policy = root / "policy.json"
    expected = invoke(cli, manifest, POLICY, 0)
    for size in (0, 1, 63, 64, len(original) // 2, len(original) - 1, 128 * 1024**2 + 1):
        with path.open("wb") as stream:
            stream.write(original[:size])
            stream.truncate(size)
        audit_case(cli, manifest, POLICY, root / f"truncated-{size}", 2)
    path.write_bytes(original)
    for index, length in enumerate((-1, 0, True, 1.5, 128 * 1024**2 + 1, 2**64)):
        data = json.loads(raw)
        data["artifacts"][1]["bytes"] = length
        manifest.write_text(json.dumps(data))
        audit_case(cli, manifest, POLICY, root / f"length-{index}", 2)
    manifest.write_bytes(raw.ljust(LIMIT))
    audit_case(cli, manifest, policy, root / "recovered", 0, expected)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder).resolve()
        cli = Path(sys.argv[1]).resolve()
        boundaries(cli, Path(sys.argv[2]).resolve(), base)
        if sys.platform == "linux":
            recover(cli, base)
        require(not list(base.rglob(".binaryguard-*")), "staging residue")
