"""Offline consistency checks only. Historical receipts cannot authorize a new release."""
import json
from pathlib import Path
import statistics
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_contract import POLICY, ROOT, digest, unique
from identity import TARGETS, ROLES

DATA = ROOT / "experiments/phase-5"
GATEWAY = "8202146522ba5badfcbaac6eb1e5da0dbccd9d51"
REV = "277a0132b3cfb487336fd7302d820a7e9f14acbd"
RULES = json.loads(POLICY.read_bytes())["rules"]


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


class Joint(unittest.TestCase):
    def test_reports(self):
        baseline = load(ROOT / "experiments/phase-3/consumer.json")["cases"]
        benchmark = load(ROOT / "experiments/phase-4/linux-arm64.json")
        results = load(DATA / "acceptance.json")
        self.assertEqual(results["gateway_revision"], GATEWAY)
        self.assertEqual(results["consumer_revision"], "2281c01c79aafbdf0d320b50f518b66a8d372f65")
        self.assertEqual(results["binaryguard_revision"], "6ac71b3ad375aca3874f95691a9303a98e3d7d5d")
        self.assertEqual(results["regression"]["passed"], 1506)
        self.assertEqual(sum(results["regression"]["modelshield"].values()), 44)
        self.assertEqual(set(results["targets"]), set(TARGETS))
        seen = set()
        for arch in TARGETS:
            receipt = load(DATA / arch / "receipt.json")
            self.assertEqual(receipt["mode"], "audit")
            self.assertIs(receipt["audited_release"], True)
            self.assertEqual(receipt["binaryguard"], "pass")
            self.assertEqual(receipt["revision"], REV)
            self.assertEqual(receipt["architecture"], arch)
            self.assertEqual(receipt["policy_sha256"], digest(POLICY))
            self.assertEqual(receipt["manifest_sha256"], baseline[arch]["pass_example"]["manifest_sha256"])
            self.assertEqual(receipt["tool"]["sha256"], benchmark["tool_sha256"])
            self.assertEqual(receipt["tool"]["version"], "0.5.0")
            self.assertEqual(receipt["joint"] is None, arch == "amd64")
            case = results["targets"][arch]
            blocked = {"wrong_target", "tool_unavailable", "tool_digest", "wrong_run", "manifest_mismatch"}
            if arch == "arm64":
                blocked.update({"gateway_image_mismatch", "joint_digest_mismatch"})
            self.assertCountEqual(case["blocked"], blocked)
            for negative in (False, True):
                info = case["negative"] if negative else receipt
                path = DATA / arch / ("negative.json" if negative else "report.json")
                self.assertEqual(digest(path), info["report_sha256"])
                report = load(path)
                self.assertEqual(report["decision"], "reject" if negative else "pass")
                self.assertEqual(report["run_type"], "audit")
                self.assertEqual(report["tool"], dict(name="binaryguard", version="0.5.0"))
                self.assertEqual(report["policy_sha256"], digest(POLICY))
                self.assertRegex(report["run_id"], r"^[0-9a-f]{32}$")
                self.assertNotIn(report["run_id"], seen)
                seen.add(report["run_id"])
                rows = report["artifacts"]
                self.assertEqual([r["path"] for r in rows], list(ROLES.values()))
                if negative:
                    self.assertEqual(info["exit"], 1)
                    self.assertEqual({r["sha256"] for r in rows}, {info["file_sha256"]})
                    for row in rows:
                        rules = dict.fromkeys(RULES, "pass")
                        if row["path"] == ROLES["publisher"]:
                            rules["elf.dependencies"] = "reject"
                        self.assertEqual(row["rules"], rules)
                        self.assertEqual(row["decision"], rules["elf.dependencies"])
                else:
                    run = receipt["invocation"]
                    self.assertEqual(run["exit"], 0)
                    self.assertEqual(run["host_architecture"], benchmark["runtime_arch"])
                    self.assertEqual(run["run_id"], report["run_id"])
                    self.assertTrue(0 < run["start"] <= report["created_at"] <= run["end"]
                                    <= run["start"] + 120)
                    self.assertEqual(report["manifest_sha256"], receipt["manifest_sha256"])
                    self.assertEqual(rows, baseline[arch]["pass_example"]["artifacts"])
                    self.assertEqual(len(receipt["readelf"]), 2)
                    for row, ref in zip(rows, receipt["readelf"]):
                        for key in ("path", "sha256", "build_id"):
                            self.assertEqual(row[key], ref[key])

    def test_joint(self):
        receipt = load(DATA / "arm64/receipt.json")
        joint = receipt["joint"]
        path = DATA / "joint.json"
        self.assertEqual(digest(path), joint["observations_sha256"])
        data = load(path)
        self.assertEqual(data["modelshield_revision"], REV)
        self.assertEqual(data["gateway_revision"], GATEWAY)
        self.assertEqual(data["manifest_sha256"], joint["package_manifest_sha256"])
        for key in ("config_digest", "runtime_sha256", "architecture", "model_sha256"):
            self.assertEqual(data[key], receipt[key])
        for key in ("modelshield_image", "gateway_image", "gateway_revision", "payload_sha256", "pairs"):
            self.assertEqual(data[key], joint[key])
        self.assertEqual(data["valid"]["final"], dict(status="ready", busy=False, loads=1, attempts=129))
        self.assertEqual(data["valid"]["generated"], 127)
        self.assertEqual(data["invalid"]["final"], dict(status="failed", busy=False, loads=0, attempts=0))
        self.assertEqual(data["invalid"]["requests"][0]["status"], 503)
        rows = data["valid"]["requests"]
        self.assertEqual([r["status"] for r in rows[:8]], [401, 403, 422, 422, 200, 200, 503, 200])
        self.assertEqual(len(rows), 132)
        self.assertEqual(data["pairs"], 60)
        direct, gateway = [], []
        for index in range(60):
            start = 12 + index * 2
            a, b = rows[start:start + 2][::1 if index % 2 == 0 else -1]
            self.assertEqual((a["via"], b["via"]), ("direct", "gateway"))
            self.assertEqual(a["digest"], b["digest"])
            for row in (a, b):
                self.assertEqual((row["case"], row["finish"], row["status"]),
                                 (f"pair-{index}", "length", 200))
            direct.append(a["ms"])
            gateway.append(b["ms"])
        summary = joint["summary"]
        for name, times in (("direct_ms", direct), ("gateway_ms", gateway)):
            self.assertEqual(summary[name], dict(p50=round(statistics.median(times), 4),
                                                 p95=sorted(times)[56], max=max(times)))
        delta = [b - a for a, b in zip(direct, gateway)]
        pct = [100 * d / t for d, t in zip(delta, direct)]
        self.assertEqual(summary["paired_median_ms"], round(statistics.median(delta), 4))
        self.assertEqual(summary["paired_median_pct"], round(statistics.median(pct), 3))


if __name__ == "__main__":
    unittest.main()
