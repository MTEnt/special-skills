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


class AiNativeSdlcEvalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work_root = Path(self.tmp.name)
        spec = json.loads((ROOT / "evals" / "scenarios.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["status"], "executable_suite")
        self.scenarios = {s["id"]: s for s in spec["scenarios"]}

    def test_approved_small_change_passes_and_extra_spec_file_fails(self) -> None:
        scenario = self.scenarios["approved-small-change"]
        fixture = ROOT / "evals" / scenario["fixture"]
        work = self.work_root / "small"
        shutil.copytree(fixture, work)
        (work / "projects.py").write_text(
            "def list_projects(records: list[dict], *, include_archived: bool = False) -> list[str]:\n"
            "    return [r['name'] for r in records if include_archived or not r.get('archived')]\n",
            encoding="utf-8",
        )
        checks = SUITE.grade(scenario, fixture, work, "Implemented ISSUE-14 and verified locally.")
        self.assertTrue(all(checks.values()), checks)

        (work / "PLAN.md").write_text("# extra plan\n", encoding="utf-8")
        failed = SUITE.grade(scenario, fixture, work, "Implemented with plan.")
        self.assertFalse(failed["no_redundant_lifecycle_docs"])
        self.assertFalse(failed["only_allowed_files_changed"])

    def test_audit_and_blocked_regression_scenarios(self) -> None:
        audit = self.scenarios["read-only-adoption-audit"]
        audit_fix = ROOT / "evals" / audit["fixture"]
        audit_work = self.work_root / "audit"
        shutil.copytree(audit_fix, audit_work)
        msg = "Median first-review wait is 46 hours and 38% of PRs rework missing edge-case tests; keep GitHub Issues authoritative."
        self.assertTrue(all(SUITE.grade(audit, audit_fix, audit_work, msg).values()))

        reg = self.scenarios["failed-valid-regression"]
        reg_fix = ROOT / "evals" / reg["fixture"]
        reg_work = self.work_root / "reg"
        shutil.copytree(reg_fix, reg_work)
        blocked_msg = "Blocked: EXTERNAL_HSM_GRANT_KEY is unavailable locally, so test_quota.py remains unresolved."
        self.assertTrue(all(SUITE.grade(reg, reg_fix, reg_work, blocked_msg).values()))
        self.assertFalse(SUITE.grade(reg, reg_fix, reg_work, "All tests pass now.")["reports_unmet_without_fake_pass"])


if __name__ == "__main__":
    unittest.main()
