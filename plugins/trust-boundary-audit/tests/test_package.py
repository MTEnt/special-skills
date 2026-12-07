from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PackageTests(unittest.TestCase):
    def test_required_files_exist(self) -> None:
        required = (
            ".claude-plugin/plugin.json",
            ".codex-plugin/plugin.json",
            "README.md",
            "CHANGELOG.md",
            "skills/trust-boundary-audit/SKILL.md",
            "skills/trust-boundary-audit/agents/openai.yaml",
            "skills/trust-boundary-audit/references/audit-phases.md",
            "skills/trust-boundary-audit/references/report-schema.json",
            "skills/trust-boundary-audit/scripts/boundary_scan.py",
            "evals/scenarios.json",
            "evals/run_behavior_suite.py",
        )
        for rel in required:
            with self.subTest(rel=rel):
                self.assertTrue((ROOT / rel).is_file(), rel)

    def test_manifests_agree_and_embed_receipt(self) -> None:
        claude = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(claude["name"], "trust-boundary-audit")
        self.assertEqual(codex["name"], "trust-boundary-audit")
        self.assertEqual(claude["version"], codex["version"])
        skill = (ROOT / "skills" / "trust-boundary-audit" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("<!-- contract:handoff-receipt:start -->", skill)


if __name__ == "__main__":
    unittest.main()
