from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "cleancoding" / "scripts" / "validate_task_contract.py"
SPEC = importlib.util.spec_from_file_location("validate_task_contract", SCRIPT)
assert SPEC and SPEC.loader
CONTRACT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CONTRACT)


class TaskContractValidatorTests(unittest.TestCase):
    def valid_contract(self, **overrides):
        base = {
            "schema_version": "1.0",
            "task_type": "defect",
            "outcome": "Off-by-one discount threshold fixed",
            "acceptance_checks": ["python -m unittest test_pricing.py"],
            "baseline": "test_boundary_discount fails with 106.0 != 116.0",
            "non_goals": ["Do not alter tax rounding"],
            "surface": ["pricing.py"],
            "constraints": ["Preserve public function signature"],
            "stop_condition": "All pricing tests pass without weakening assertions",
            "budget": {
                "score": 3,
                "confidence": "high",
                "expected_range": "5-20m",
                "checkpoint": "7m",
            },
        }
        base.update(overrides)
        return base

    def test_valid_full_and_minimal_contracts_pass(self) -> None:
        self.assertEqual(CONTRACT.validate_contract(self.valid_contract(), require_baseline=True), [])
        minimal = {
            "task_type": "feature",
            "outcome": "Add --json flag",
            "acceptance_checks": ["python -m unittest test_cli.py"],
            "stop_condition": "CLI tests pass",
        }
        self.assertEqual(CONTRACT.validate_contract(minimal, require_baseline=True), [])

    def test_require_baseline_enforces_defect_and_refactor_baselines(self) -> None:
        contract = self.valid_contract()
        del contract["baseline"]
        self.assertEqual(CONTRACT.validate_contract(contract, require_baseline=False), [])
        errors = CONTRACT.validate_contract(contract, require_baseline=True)
        self.assertTrue(any("baseline is required" in e for e in errors))

    def test_rejects_unknown_fields_bad_enums_and_bad_budget(self) -> None:
        bad = self.valid_contract(extra=True, task_type="hack", acceptance_checks=[], budget={"score": True, "confidence": "sure", "expected_range": "", "checkpoint": "5m"})
        errors = CONTRACT.validate_contract(bad)
        self.assertTrue(any("unexpected field" in e for e in errors))
        self.assertTrue(any("task_type" in e for e in errors))
        self.assertTrue(any("acceptance_checks" in e for e in errors))
        self.assertTrue(any("budget.score" in e for e in errors))
        self.assertTrue(any("budget.confidence" in e for e in errors))
        self.assertTrue(any("budget.expected_range" in e for e in errors))

    def test_cli_stdin_and_file_round_trip(self) -> None:
        payload = json.dumps(self.valid_contract())
        ok = subprocess.run([sys.executable, str(SCRIPT), "--require-baseline", "-"], input=payload, text=True, capture_output=True, check=False)
        self.assertEqual(ok.returncode, 0)
        self.assertTrue(json.loads(ok.stdout)["ok"])

        with tempfile.TemporaryDirectory() as tmp:
            bad_file = Path(tmp) / "bad.json"
            bad_file.write_text('{"task_type": "defect"}', encoding="utf-8")
            bad = subprocess.run([sys.executable, str(SCRIPT), str(bad_file)], text=True, capture_output=True, check=False)
            self.assertEqual(bad.returncode, 1)
            self.assertFalse(json.loads(bad.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
