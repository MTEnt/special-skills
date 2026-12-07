from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "evals" / "run_routing_eval.py"
SPEC = importlib.util.spec_from_file_location("run_routing_eval", SCRIPT)
assert SPEC and SPEC.loader
ROUTING = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ROUTING)


class MarketingHubRoutingEvalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = ROUTING.load_catalog()
        self.scenarios = json.loads((ROOT / "evals" / "routing-scenarios.json").read_text(encoding="utf-8"))

    def test_catalog_and_scenarios_cover_all_44_skills(self) -> None:
        self.assertEqual(len(self.catalog), 44)
        self.assertEqual(len(self.scenarios), 44)
        expected_skills = {s["expected"] for s in self.scenarios}
        self.assertEqual(expected_skills, set(self.catalog))

    def test_positive_description_strips_sibling_handoff_clause(self) -> None:
        sample = "Write persuasive page copy for landing pages; use copy-review for a bounded edit of existing copy."
        stripped = ROUTING.positive_description(sample)
        self.assertNotIn("copy-review", stripped)
        self.assertIn("landing pages", stripped)

    def test_grade_predictions_and_cli_round_trip(self) -> None:
        perfect = [s["expected"] for s in self.scenarios]
        summary = ROUTING.grade_predictions(self.scenarios, perfect, set(self.catalog))
        self.assertEqual(summary["accuracy"], 1.0)
        self.assertEqual(summary["confusions"], [])

        flawed = list(perfect)
        flawed[0] = "page-copy"
        flawed[1] = "nonexistent-skill"
        bad_summary = ROUTING.grade_predictions(self.scenarios, flawed, set(self.catalog))
        self.assertEqual(bad_summary["correct"], 42)
        self.assertEqual(len(bad_summary["unknown_predictions"]), 1)
        self.assertEqual(len(bad_summary["confusions"]), 2)

        with tempfile.TemporaryDirectory() as tmp:
            pred_file = Path(tmp) / "preds.json"
            pred_file.write_text(json.dumps(perfect), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(SCRIPT), "--grade-predictions", str(pred_file)], text=True, capture_output=True, check=False)
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout)["correct"], 44)

        lex_proc = subprocess.run([sys.executable, str(SCRIPT), "--offline-lexical"], text=True, capture_output=True, check=False)
        self.assertEqual(lex_proc.returncode, 0)
        lex_out = json.loads(lex_proc.stdout)
        self.assertEqual(lex_out["total"], 44)
        self.assertGreaterEqual(lex_out["correct"], 20)


if __name__ == "__main__":
    unittest.main()
