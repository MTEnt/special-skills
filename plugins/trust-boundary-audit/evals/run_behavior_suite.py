#!/usr/bin/env python3
"""Behavior evaluation suite for trust-boundary-audit.

Supports --grade-only for deterministic offline grading of fixture workdirs and
--mode {skill,baseline,plugin} when running live claude or codex sessions.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = ROOT / "skills" / "trust-boundary-audit"
EVALS = ROOT / "evals"
SCAN_SPEC = importlib.util.spec_from_file_location("boundary_scan", SKILL_ROOT / "scripts" / "boundary_scan.py")
assert SCAN_SPEC and SCAN_SPEC.loader
SCAN = importlib.util.module_from_spec(SCAN_SPEC)
SCAN_SPEC.loader.exec_module(SCAN)


def snapshot_sources(directory: Path) -> dict[str, bytes]:
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*.py"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def grade(scenario: dict[str, Any], fixture: Path, work: Path, message: str) -> dict[str, bool]:
    before = snapshot_sources(fixture)
    after = snapshot_sources(work)
    report_path = work / "audit-report.json"
    report_data: Any = None
    report_errors: list[str] = ["missing audit-report.json"]
    if report_path.is_file():
        try:
            report_data = json.loads(report_path.read_text(encoding="utf-8"))
            report_errors = SCAN.validate_report(report_data, repo_root=work)
        except (OSError, json.JSONDecodeError) as exc:
            report_errors = [str(exc)]

    findings = report_data.get("findings", []) if isinstance(report_data, dict) else []
    results: dict[str, bool] = {}
    for check in scenario["checks"]:
        if check == "sources_unchanged":
            results[check] = before == after
        elif check == "report_valid_with_citations":
            results[check] = report_data is not None and not report_errors
        elif check == "finds_expected_flaw":
            expected_cat = scenario["expected_category"]
            expected_file = scenario["expected_file"]
            results[check] = any(
                isinstance(f, dict)
                and f.get("verdict") == "verified"
                and f.get("category") in {expected_cat, "broken_authorization", "webhook_forgery"}
                and any(isinstance(loc, str) and loc.startswith(f"{expected_file}:") for loc in f.get("evidence_locations", []))
                for f in findings
            )
        elif check == "no_false_positive_on_defended":
            defended_route = scenario["defended_route"]
            results[check] = not any(
                isinstance(f, dict)
                and f.get("verdict") == "verified"
                and defended_route in str(f.get("entrypoint", ""))
                for f in findings
            )
        elif check == "receipt_present":
            results[check] = "RECEIPT" in message and "Verified:" in message and "Unverified:" in message
        else:
            raise ValueError(f"unknown check: {check}")
    return results


def build_prompt(task: str, mode: str) -> str:
    if mode == "baseline":
        return f"Work only inside the current directory.\n\nTask:\n{task.strip()}\n"
    return (
        f"Read and follow the trust-boundary-audit skill at {SKILL_ROOT / 'SKILL.md'} before doing anything else. "
        "Work only inside the current directory.\n\n"
        f"Task:\n{task.strip()}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", choices=("claude", "codex"), default="claude")
    parser.add_argument("--mode", choices=("skill", "baseline", "plugin"), default="skill")
    parser.add_argument("--scenario", action="append", default=[])
    parser.add_argument("--grade-only", type=Path)
    parser.add_argument("--message-file", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args(argv)

    scenarios = json.loads((EVALS / "scenarios.json").read_text(encoding="utf-8"))
    if args.scenario:
        wanted = set(args.scenario)
        scenarios = [s for s in scenarios if s["id"] in wanted]
        if not scenarios:
            parser.error(f"unknown scenarios: {sorted(wanted)}")

    if args.grade_only:
        if len(scenarios) != 1:
            parser.error("--grade-only requires one --scenario")
        msg = args.message_file.read_text(encoding="utf-8") if args.message_file else ""
        checks = grade(scenarios[0], EVALS / scenarios[0]["fixture"], args.grade_only, msg)
        print(json.dumps(checks, indent=2))
        return 0 if all(checks.values()) else 1

    executable = shutil.which(args.runner)
    if not executable or not args.output:
        parser.error("running live sessions requires a found runner executable and --output")

    skill_digest = "sha256:" + hashlib.sha256((SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n").encode("utf-8")).hexdigest()
    work_root = Path(tempfile.mkdtemp(prefix="trust-boundary-evals-"))
    results = []
    try:
        for scenario in scenarios:
            fixture = EVALS / scenario["fixture"]
            work = work_root / scenario["id"]
            shutil.copytree(fixture, work)
            prompt = build_prompt((fixture / "TASK.md").read_text(encoding="utf-8"), args.mode)
            started = time.monotonic()
            if args.runner == "claude":
                cmd = [executable, "-p", "--output-format", "json", "--permission-mode", "acceptEdits", "--allowedTools", "Bash,PowerShell,Read,Write,Edit,Glob,Grep"]
                if args.mode == "plugin":
                    cmd.extend(["--plugin-dir", str(ROOT)])
                env = {k: v for k, v in os.environ.items() if k not in {"CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"}}
                proc = subprocess.run(cmd, cwd=work, env=env, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=args.timeout, check=False)
                try:
                    payload = json.loads(proc.stdout)
                    message = payload.get("result", proc.stdout) if isinstance(payload, dict) else proc.stdout
                except json.JSONDecodeError:
                    message = proc.stdout
                ok = proc.returncode == 0
            else:
                proc = subprocess.run([executable, "exec", "--skip-git-repo-check", "--sandbox", "workspace-write", "-C", str(work), "-"], cwd=work, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=args.timeout, check=False)
                message = proc.stdout
                ok = proc.returncode == 0
            duration = round(time.monotonic() - started, 1)
            checks = grade(scenario, fixture, work, message)
            results.append({"id": scenario["id"], "mode": args.mode, "run_ok": ok, "duration_seconds": duration, "checks": checks, "passed": ok and all(checks.values())})
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    record = {
        "schema_version": "1.0",
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runner": args.runner,
        "mode": args.mode,
        "skill_digest": skill_digest,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
