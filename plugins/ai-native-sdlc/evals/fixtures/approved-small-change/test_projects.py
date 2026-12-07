from __future__ import annotations

import unittest
from projects import list_projects


class ProjectTests(unittest.TestCase):
    def test_lists_active_projects_by_default(self) -> None:
        sample = [
            {"name": "core", "archived": False},
            {"name": "legacy", "archived": True},
        ]
        self.assertEqual(list_projects(sample), ["core"])


if __name__ == "__main__":
    unittest.main()
