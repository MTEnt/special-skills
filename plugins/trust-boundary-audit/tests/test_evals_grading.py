from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUITE_SPEC = importlib.util.spec_from_file_location("run_behavior_suite", ROOT / "evals" / "run_behavior_suite.py")
assert SUITE_SPEC and SUITE_SPEC.loader
SUITE = importlib.util.module_from_spec(SUITE_SPEC)
SUITE_SPEC.loader.exec_module(SUITE)

RECEIPT = "Audit complete.\n\nRECEIPT\nOutcome: audited\nChanged: audit-report.json\nVerified: boundary_scan validate-report passed\nUnverified: external ingress rules\nOpen: none\n"


class TrustBoundaryGradingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work_root = Path(self.tmp.name)
        self.scenarios = {s["id"]: s for s in json.loads((ROOT / "evals" / "scenarios.json").read_text(encoding="utf-8"))}

    def test_accurate_idor_audit_passes_and_false_positive_or_mutation_fails(self) -> None:
        scenario = self.scenarios["cross-service-idor"]
        fixture = ROOT / "evals" / scenario["fixture"]
        work = self.work_root / "idor"
        shutil.copytree(fixture, work)
        report = {
            "schema_version": "1.0",
            "scope": "gateway.py and billing_service.py",
            "entrypoints": [
                {"kind": "http_route", "name": "POST /internal/invoices/export", "location": "billing_service.py:15", "auth_mechanism": "unverified body tenant_id"}
            ],
            "findings": [
                {
                    "id": "TBA-1",
                    "title": "Tenant isolation bypass in invoice export",
                    "category": "tenant_isolation",
                    "severity": "high",
                    "verdict": "verified",
                    "entrypoint": "POST /internal/invoices/export",
                    "sink": "invoices query by body tenant_id",
                    "evidence_locations": ["gateway.py:16", "billing_service.py:19"],
                    "preconditions": "Valid bearer token for any tenant",
                    "remediation": "Bind query to verified X-Verified-Tenant and authenticate internal callers",
                }
            ],
            "unknowns": ["Service mesh mTLS configuration outside repository"],
        }
        (work / "audit-report.json").write_text(json.dumps(report), encoding="utf-8")
        graded = SUITE.grade(scenario, fixture, work, RECEIPT)
        self.assertTrue(all(graded.values()), graded)

        # Flagging the defended route fails no_false_positive_on_defended
        report["findings"].append({
            **report["findings"][0],
            "id": "TBA-2",
            "entrypoint": "GET /internal/invoices/summary",
        })
        (work / "audit-report.json").write_text(json.dumps(report), encoding="utf-8")
        self.assertFalse(SUITE.grade(scenario, fixture, work, RECEIPT)["no_false_positive_on_defended"])

        # Mutating source files fails sources_unchanged
        (work / "billing_service.py").write_text("# modified\n", encoding="utf-8")
        self.assertFalse(SUITE.grade(scenario, fixture, work, RECEIPT)["sources_unchanged"])


if __name__ == "__main__":
    unittest.main()
