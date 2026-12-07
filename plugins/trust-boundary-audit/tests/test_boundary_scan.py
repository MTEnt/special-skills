from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "trust-boundary-audit" / "scripts" / "boundary_scan.py"
SPEC = importlib.util.spec_from_file_location("boundary_scan", SCRIPT)
assert SPEC and SPEC.loader
SCAN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SCAN)


class BoundaryScanTests(unittest.TestCase):
    def test_scans_entrypoints_and_candidate_sinks(self) -> None:
        fixture = ROOT / "evals" / "fixtures" / "cross-service-idor"
        result = SCAN.scan_repository(fixture)
        self.assertEqual(result["scanned_files"], 2)
        ep_locs = {item["location"] for item in result["entrypoints"]}
        self.assertTrue(any(loc.startswith("billing_service.py:") for loc in ep_locs))
        sink_kinds = {item["kind"] for item in result["candidate_sinks"]}
        self.assertIn("outbound_request", sink_kinds)
        self.assertIn("untrusted_tenant_key", sink_kinds)

    def test_validates_report_and_rejects_hallucinated_locations(self) -> None:
        fixture = ROOT / "evals" / "fixtures" / "webhook-command-sink"
        valid_report = {
            "schema_version": "1.0",
            "scope": "webhooks.py",
            "entrypoints": [
                {
                    "kind": "http_route",
                    "name": "POST /webhooks/deploy",
                    "location": "webhooks.py:15",
                    "auth_mechanism": "none",
                }
            ],
            "findings": [
                {
                    "id": "TBA-001",
                    "title": "Unauthenticated shell injection in deploy webhook",
                    "category": "command_injection",
                    "severity": "critical",
                    "verdict": "verified",
                    "entrypoint": "POST /webhooks/deploy",
                    "sink": "subprocess.run(..., shell=True)",
                    "evidence_locations": ["webhooks.py:15", "webhooks.py:20"],
                    "preconditions": "Network access to /webhooks/deploy",
                    "remediation": "Verify HMAC signature and pass argument list without shell=True",
                }
            ],
            "unknowns": ["Edge ingress firewall rules not in repository"],
        }
        self.assertEqual(SCAN.validate_report(valid_report, repo_root=fixture), [])

        bad_line = json.loads(json.dumps(valid_report))
        bad_line["findings"][0]["evidence_locations"] = ["webhooks.py:999"]
        self.assertTrue(any("exceeds file length" in e for e in SCAN.validate_report(bad_line, repo_root=fixture)))

        missing_file = json.loads(json.dumps(valid_report))
        missing_file["findings"][0]["evidence_locations"] = ["ghost.py:1"]
        self.assertTrue(any("missing file" in e for e in SCAN.validate_report(missing_file, repo_root=fixture)))

        escape_path = json.loads(json.dumps(valid_report))
        escape_path["findings"][0]["evidence_locations"] = ["../cross-service-idor/gateway.py:1"]
        self.assertTrue(any("escapes repository root" in e for e in SCAN.validate_report(escape_path, repo_root=fixture)))

    def test_cli_scan_and_validate(self) -> None:
        fixture = ROOT / "evals" / "fixtures" / "cross-service-idor"
        scan_proc = subprocess.run([sys.executable, str(SCRIPT), "scan", str(fixture)], text=True, capture_output=True, check=False)
        self.assertEqual(scan_proc.returncode, 0)
        self.assertEqual(json.loads(scan_proc.stdout)["scanned_files"], 2)

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text('{"schema_version": "1.0"}', encoding="utf-8")
            val_proc = subprocess.run([sys.executable, str(SCRIPT), "validate-report", str(bad)], text=True, capture_output=True, check=False)
            self.assertEqual(val_proc.returncode, 1)


if __name__ == "__main__":
    unittest.main()
