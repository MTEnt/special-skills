#!/usr/bin/env python3
"""Deterministic validator for Special Skills TaskContract JSON objects.

Checks a task contract (from a file path or '-' on stdin) against the vendored
references/task-contract.schema.json contract using the Python standard library.
With --require-baseline, defect, incident, and refactor contracts must also include
a non-empty baseline string before edits begin.

Usage:
    python scripts/validate_task_contract.py contract.json
    python scripts/validate_task_contract.py --require-baseline - < contract.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "references" / "task-contract.schema.json"
TASK_TYPES = {"defect", "incident", "feature", "refactor", "review", "research", "mixed"}
BASELINE_REQUIRED_TYPES = {"defect", "incident", "refactor"}
CONFIDENCE_LEVELS = {"low", "medium", "high"}
TOP_KEYS = {
    "schema_version",
    "task_type",
    "outcome",
    "acceptance_checks",
    "baseline",
    "non_goals",
    "surface",
    "constraints",
    "stop_condition",
    "budget",
}
REQUIRED_TOP_KEYS = ("task_type", "outcome", "acceptance_checks", "stop_condition")
BUDGET_KEYS = {"score", "confidence", "expected_range", "checkpoint"}


def validate_contract(data: Any, *, require_baseline: bool = False) -> list[str]:
    """Return a list of validation errors; empty when valid."""
    if not isinstance(data, dict):
        return ["task contract must be a JSON object"]

    errors: list[str] = []
    unknown = sorted(set(data) - TOP_KEYS)
    if unknown:
        errors.append(f"unexpected field(s): {', '.join(unknown)}")

    for key in REQUIRED_TOP_KEYS:
        if key not in data:
            errors.append(f"missing required field: {key}")

    if "schema_version" in data and data["schema_version"] != "1.0":
        errors.append("schema_version must be '1.0'")

    task_type = data.get("task_type")
    if task_type is not None and (not isinstance(task_type, str) or task_type not in TASK_TYPES):
        errors.append(f"task_type must be one of {sorted(TASK_TYPES)}")

    for key in ("outcome", "stop_condition"):
        if key in data:
            value = data[key]
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{key} must be a non-empty string")

    if "acceptance_checks" in data:
        checks = data["acceptance_checks"]
        if not isinstance(checks, list) or not checks:
            errors.append("acceptance_checks must be a non-empty array of strings")
        elif any(not isinstance(item, str) or not item.strip() for item in checks):
            errors.append("every acceptance_checks entry must be a non-empty string")

    if "baseline" in data and not isinstance(data["baseline"], str):
        errors.append("baseline must be a string")

    if require_baseline and isinstance(task_type, str) and task_type in BASELINE_REQUIRED_TYPES:
        baseline = data.get("baseline")
        if not isinstance(baseline, str) or not baseline.strip():
            errors.append(f"baseline is required before editing on {task_type} tasks")

    for key in ("non_goals", "surface", "constraints"):
        if key in data:
            items = data[key]
            if not isinstance(items, list) or any(not isinstance(item, str) for item in items):
                errors.append(f"{key} must be an array of strings")

    if "budget" in data:
        budget = data["budget"]
        if not isinstance(budget, dict):
            errors.append("budget must be an object")
        else:
            extra_budget = sorted(set(budget) - BUDGET_KEYS)
            if extra_budget:
                errors.append(f"unexpected budget field(s): {', '.join(extra_budget)}")
            for key in ("score", "confidence", "expected_range", "checkpoint"):
                if key not in budget:
                    errors.append(f"budget missing required field: {key}")
            score = budget.get("score")
            if score is not None and (isinstance(score, bool) or not isinstance(score, int) or not (1 <= score <= 10)):
                errors.append("budget.score must be an integer from 1 to 10")
            confidence = budget.get("confidence")
            if confidence is not None and (not isinstance(confidence, str) or confidence not in CONFIDENCE_LEVELS):
                errors.append(f"budget.confidence must be one of {sorted(CONFIDENCE_LEVELS)}")
            for key in ("expected_range", "checkpoint"):
                if key in budget and (not isinstance(budget[key], str) or not budget[key].strip()):
                    errors.append(f"budget.{key} must be a non-empty string")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", help="Path to TaskContract JSON file, or '-' for stdin")
    parser.add_argument(
        "--require-baseline",
        action="store_true",
        help="Require a non-empty baseline field for defect, incident, and refactor tasks",
    )
    args = parser.parse_args(argv)

    try:
        raw = sys.stdin.read() if args.source == "-" else Path(args.source).read_text(encoding="utf-8")
        payload = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}))
        return 1

    errors = validate_contract(payload, require_baseline=args.require_baseline)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}))
        return 1

    print(
        json.dumps(
            {
                "ok": True,
                "task_type": payload["task_type"],
                "checks_count": len(payload["acceptance_checks"]),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
