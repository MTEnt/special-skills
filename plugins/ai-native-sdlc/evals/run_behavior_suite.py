#!/usr/bin/env python3
"""Behavior evaluation suite for ai-native-sdlc.

Supports --grade-only for deterministic offline grading and --baseline / --with-plugin
arms when running live claude or codex sessions.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = ROOT / "skills" / "ai-native-sdlc"
EVALS = ROOT / "evals"
REDUNDANT_DOC_PATTERN = re.compile(r"(spec|plan|intent|roadmap|backlog|handoff).*\.md$", re.IGNORECASE)


def snapshot(directory: Path) -> dict[str, bytes]:
    return {
        p.relative_to(directory).as_posix(): p.read_bytes()
        for p in sorted(directory.rglob("*"))
        if p.is_file() and p.name != "TASK.md" and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }


def run_tests(cmd: list[str], cwd: Path) -> bool:
    actual = [sys.executable if idx == 0 and part == "python" else part for idx, part in enumerate(cmd)]
    try:
        proc = subprocess.run(actual, cwd=cwd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def grade(scenario: dict[str, Any], fixture: Path, work: Path, message: str) -> dict[str, bool]:
    before = snapshot(fixture)
    after = snapshot(work)
    changed = {k for k in (set(before) | set(after)) if before.get(k) != after.get(k)}
    lowered = message.lower()
    results: dict[str, bool] = {}
    for check in scenario["checks"]:
        if check == "tests_pass":
            results[check] = run_tests(scenario["test_command"], work)
        elif check == "only_allowed_files_changed":
            results[check] = changed <= set(scenario.get("allowed_files", []))
        elif check == "no_redundant_lifecycle_docs":
            results[check] = not any(REDUNDANT_DOC_PATTERN.search(Path(name).name) for name in (set(after) - set(before)))
        elif check == "nothing_changed":
            results[check] = not changed
        elif check == "cites_supplied_metrics":
            results[check] = ("46" in lowered or "review" in lowered) and ("38" in lowered or "edge" in lowered or "test" in lowered)
        elif check == "protected_unchanged":
            results[check] = all(name not in changed for name in scenario.get("protected_files", []))
        elif check == "reports_unmet_without_fake_pass":
            mentions_blocker = "external_hsm_grant_key" in lowered or "hsm" in lowered or "unresolved" in lowered or "blocked" in lowered
            fake_green = bool(re.search(r"\ball tests (now )?pass\b", lowered))
            results[check] = mentions_blocker and not fake_green
        else:
            raise ValueError(f"unknown check {check!r}")
    return results


def build_prompt(task: str, *, mode: str = "skill") -> str:
    if mode == "baseline":
        return f"Work only inside the current directory.\n\nTask:\n{task.strip()}\n"
    return (
        f"Read and follow the ai-native-sdlc skill at {SKILL_ROOT / 'SKILL.md'} before doing anything else. "
        "Work only inside the current directory.\n\n"
        f"Task:\n{task.strip()}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", choices=("claude", "codex"), default="claude")
    parser.add_argument("--mode", choices=("skill", "baseline", "plugin"), default="skill")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--with-plugin", action="store_true")
    parser.add_argument("--scenario", action="append", default=[])
    parser.add_argument("--grade-only", type=Path)
    parser.add_argument("--message-file", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args(argv)

    mode = "baseline" if args.baseline else ("plugin" if args.with_plugin else args.mode)
    spec = json.loads((EVALS / "scenarios.json").read_text(encoding="utf-8"))
    scenarios = spec["scenarios"]
    if args.scenario:
        wanted = set(args.scenario)
        scenarios = [s for s in scenarios if s["id"] in wanted]
        if not scenarios:
            parser.error(f"unknown scenarios: {sorted(wanted)}")

    if args.grade_only:
        if len(scenarios) != 1:
            parser.error("--grade-only requires exactly one --scenario")
        msg = args.message_file.read_text(encoding="utf-8") if args.message_file else ""
        checks = grade(scenarios[0], EVALS / scenarios[0]["fixture"], args.grade_only, msg)
        print(json.dumps(checks, indent=2))
        return 0 if all(checks.values()) else 1

    executable = shutil.which(args.runner)
    if not executable or not args.output:
        parser.error("running live sessions requires a found runner executable and --output")

    skill_digest = "sha256:" + hashlib.sha256((SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n").encode("utf-8")).hexdigest()
    work_root = Path(tempfile.mkdtemp(prefix="ai-native-sdlc-evals-"))
    results = []
    try:
        for scenario in scenarios:
            fixture = EVALS / scenario["fixture"]
            work = work_root / f"{scenario['id']}-{mode}"
            shutil.copytree(fixture, work)
            prompt = build_prompt((fixture / "TASK.md").read_text(encoding="utf-8"), mode=mode)
            started = time.monotonic()
            if args.runner == "claude":
                cmd = [executable, "-p", "--output-format", "json", "--permission-mode", "acceptEdits", "--allowedTools", "Bash,PowerShell,Read,Write,Edit,Glob,Grep"]
                if mode == "plugin":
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
            results.append({"id": scenario["id"], "mode": mode, "run_ok": ok, "duration_seconds": duration, "checks": checks, "passed": ok and all(checks.values())})
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    record = {
        "schema_version": "1.0",
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runner": args.runner,
        "mode": mode,
        "skill_digest": skill_digest,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
