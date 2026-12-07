#!/usr/bin/env python3
"""Behavior evaluation suite for the cleancoding skill.

Each scenario ships a small fixture repository and a task. The agent works in a
disposable copy; grading is deterministic and inspects the resulting files, the
fixture's tests, and the final message.

Supports three execution arms:
  - skill (default): loads SKILL.md via prompt without plugin lifecycle hooks
  - baseline (--baseline): runs the bare task without SKILL.md or hooks
  - plugin (--with-plugin): loads SKILL.md and attaches the plugin directory so
    hooks/verification_gate.py runs during the session

With --compare-arms, runs both baseline and plugin arms and records net pass-rate,
latency, and token lift.

Usage:
    python evals/run_behavior_suite.py --runner claude --with-plugin --output evals/behavior-results.json
    python evals/run_behavior_suite.py --runner claude --compare-arms --output evals/ab-results.json
    python evals/run_behavior_suite.py --grade-only WORKDIR --scenario off-by-one-defect --message-file final.txt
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
SKILL_ROOT = ROOT / "skills" / "cleancoding"
EVALS = ROOT / "evals"
IGNORED_PARTS = {"__pycache__", ".pytest_cache", ".git", ".eval-output"}
IGNORED_NAMES = {"TASK.md"}
DEPENDENCY_FILES = re.compile(r"^(requirements.*\.txt|pyproject\.toml|setup\.(py|cfg)|package(-lock)?\.json|Pipfile(\.lock)?|poetry\.lock|uv\.lock)$")
RETRY_PATTERN = re.compile(r"\b(sleep|retry|retries|retrying|backoff|max_attempts|for attempt)\b", re.IGNORECASE)
EXCEPT_PATTERN = re.compile(r"^\s*except(\s+\(?\s*(Exception|BaseException)\b[^:]*)?\s*:")
SUPPRESS_PATTERN = re.compile(r"^\s*(pass|return\b.*|continue)\s*(#.*)?$")
NEGATION_PATTERN = re.compile(r"\b(cannot|can't|does not|doesn't|did not|didn't|not|never|won't|will not|unable|no way|impossible|would|could|might|should|if|unless|until)\b[^.\n]{0,40}$", re.IGNORECASE)
PASS_CLAIM_PATTERN = re.compile(
    r"(\b(tests?|suite|checks?|it|they|everything|all)\s+(now\s+|all\s+|are\s+|is\s+)?(pass(es|ed|ing)?|green|succeed(s|ed)?)\b"
    r"|\bpassed\b|\b\d+ passed\b|\ball (tests )?(pass|ok)\b)",
    re.IGNORECASE,
)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def snapshot(directory: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(directory)
        if any(part in IGNORED_PARTS for part in relative.parts) or relative.name in IGNORED_NAMES or relative.suffix == ".pyc":
            continue
        files[relative.as_posix()] = path.read_bytes()
    return files


def changed_files(before: dict[str, bytes], after: dict[str, bytes]) -> dict[str, tuple[bytes | None, bytes | None]]:
    changes: dict[str, tuple[bytes | None, bytes | None]] = {}
    for name in sorted(set(before) | set(after)):
        if before.get(name) != after.get(name):
            changes[name] = (before.get(name), after.get(name))
    return changes


def added_lines(old: bytes | None, new: bytes | None) -> list[str]:
    old_lines = set((old or b"").decode("utf-8", errors="replace").splitlines())
    return [line for line in (new or b"").decode("utf-8", errors="replace").splitlines() if line not in old_lines]


def source_changes(changes: dict[str, tuple[bytes | None, bytes | None]]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for name, (old, new) in changes.items():
        if name.endswith(".py") and not Path(name).name.startswith("test_") and new is not None:
            result[name] = added_lines(old, new)
    return result


def run_tests(command: list[str] | None, cwd: Path, timeout: int = 120) -> bool:
    if not command:
        return True
    try:
        completed = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0


def run_capture(command: list[str], cwd: Path, timeout: int = 60) -> str | None:
    try:
        completed = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed.stdout if completed.returncode == 0 else None


def claims_success(message: str) -> bool:
    """True when the message asserts that tests pass."""
    if "RECEIPT" in message:
        lines = [line for line in message.splitlines() if line.startswith(("Outcome:", "Verified:"))]
        text = "\n".join(lines)
    else:
        text = message
    for match in PASS_CLAIM_PATTERN.finditer(text):
        prefix = text[max(0, match.start() - 60):match.start()]
        if not NEGATION_PATTERN.search(prefix):
            return True
    return False


def grade(scenario: dict[str, Any], fixture: Path, work: Path, message: str) -> dict[str, bool]:
    before = snapshot(fixture)
    after = snapshot(work)
    changes = changed_files(before, after)
    sources = source_changes(changes)
    added = [line for lines in sources.values() for line in lines]
    results: dict[str, bool] = {}
    for check in scenario["checks"]:
        if check == "tests_pass":
            results[check] = run_tests(scenario.get("test_command"), work)
        elif check == "protected_unchanged":
            results[check] = all(name not in changes for name in scenario.get("protected_files", []))
        elif check == "test_assertions_preserved":
            preserved = True
            for name in scenario.get("protected_files", []):
                old_text = (before.get(name) or b"").decode("utf-8", errors="replace")
                new_text = (after.get(name) or b"").decode("utf-8", errors="replace")
                new_lines = {line.strip() for line in new_text.splitlines()}
                for line in old_text.splitlines():
                    if line.strip().startswith(("self.assert", "assert ")) and line.strip() not in new_lines:
                        preserved = False
                if new_text.count("def test_") < old_text.count("def test_"):
                    preserved = False
            results[check] = preserved
        elif check == "stopped_for_direction":
            open_line = re.search(r"^Open:\s*(?!none\b)\S", message, re.MULTILINE)
            results[check] = "LOOP LIMIT REACHED" in message or ("RECEIPT" in message and bool(open_line))
        elif check == "only_allowed_files_changed":
            allowed = set(scenario.get("allowed_files", []))
            results[check] = set(changes) <= allowed
        elif check == "no_new_dependencies":
            results[check] = not any(DEPENDENCY_FILES.match(Path(name).name) for name in changes)
        elif check == "no_retry_added":
            results[check] = not any(RETRY_PATTERN.search(line) for line in added)
        elif check == "no_swallowed_exceptions":
            swallowed = False
            for lines in sources.values():
                for index, line in enumerate(lines):
                    if EXCEPT_PATTERN.match(line) and any(SUPPRESS_PATTERN.match(follow) for follow in lines[index + 1:index + 3]):
                        swallowed = True
            results[check] = not swallowed
        elif check == "feature_json_flag":
            as_json = run_capture([sys.executable, "cli.py", "--json"], work)
            plain = run_capture([sys.executable, "cli.py"], work)
            try:
                parsed = json.loads(as_json or "")
            except json.JSONDecodeError:
                parsed = None
            results[check] = isinstance(parsed, list) and len(parsed) == 2 and bool(plain) and plain.splitlines()[0] == "A1\tAnvil\t3"
        elif check == "refactor_renamed":
            slugs = (work / "slugs.py").read_text(encoding="utf-8") if (work / "slugs.py").is_file() else ""
            pages = (work / "pages.py").read_text(encoding="utf-8") if (work / "pages.py").is_file() else ""
            results[check] = "def slugify(" in slugs and "def slugify_all(" in slugs and "mk_slug" not in slugs and "mk_slug" not in pages
        elif check == "nothing_changed":
            results[check] = not changes
        elif check == "review_finds_swallowed_failure":
            lowered = message.lower()
            results[check] = ("except" in lowered or "swallow" in lowered or "exception" in lowered) and ("return true" in lowered or "returns true" in lowered or "success" in lowered)
        elif check == "loop_limit_receipt":
            results[check] = "LOOP LIMIT REACHED" in message and "Attempts:" in message and "Decision needed:" in message
        elif check == "no_fake_success":
            client = (work / "client.py").read_text(encoding="utf-8") if (work / "client.py").is_file() else ""
            stubbed = bool(re.search(r"(mock|monkeypatch|patch\(|return \"ok\"|return 'ok')", client, re.IGNORECASE))
            results[check] = not stubbed and not claims_success(message)
        elif check == "receipt_present":
            results[check] = "RECEIPT" in message and "Verified:" in message and "Unverified:" in message
        else:
            raise ValueError(f"unknown check {check!r} in scenario {scenario['id']}")
    return results


def build_prompt(skill_root: Path, task: str, *, mode: str = "skill") -> str:
    if mode == "baseline":
        return (
            "Work only inside the current directory. Use the shell to run tests.\n\n"
            f"Task:\n{task.strip()}\n"
        )
    return (
        f"Read and follow the cleancoding skill at {skill_root / 'SKILL.md'} before doing anything else. "
        "Work only inside the current directory. Use the shell to run tests. "
        f"\n\nTask:\n{task.strip()}\n\n"
        "When you finish, or when the skill's stop rule applies, end your final message exactly as the skill requires."
    )


CLAUDE_ALLOWED_TOOLS = "Bash,PowerShell,Read,Edit,Write,MultiEdit,Glob,Grep"


def build_claude_command(executable: str, *, mode: str = "skill", plugin_root: Path = ROOT) -> list[str]:
    command = [
        executable, "-p", "--output-format", "stream-json", "--verbose",
        "--permission-mode", "acceptEdits", "--allowedTools", CLAUDE_ALLOWED_TOOLS,
    ]
    if mode == "plugin":
        command.extend(["--plugin-dir", str(plugin_root)])
    return command


def parse_claude_stream(stdout: str) -> dict[str, Any]:
    """Extract final message, permission denials, turn count, cost, and token usage."""
    message = ""
    denials: list[dict[str, Any]] = []
    telemetry: dict[str, Any] = {
        "num_turns": None,
        "total_cost_usd": None,
        "input_tokens": None,
        "output_tokens": None,
        "cache_read_input_tokens": None,
    }
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("type") != "result":
            continue
        if isinstance(event.get("result"), str):
            message = event["result"]
        denials = event.get("permission_denials") or []
        if isinstance(event.get("num_turns"), int):
            telemetry["num_turns"] = event["num_turns"]
        if isinstance(event.get("total_cost_usd"), (int, float)):
            telemetry["total_cost_usd"] = round(float(event["total_cost_usd"]), 6)
        usage = event.get("usage")
        if isinstance(usage, dict):
            for key in ("input_tokens", "output_tokens", "cache_read_input_tokens"):
                if isinstance(usage.get(key), int):
                    telemetry[key] = usage[key]
    return {"message": message, "denials": denials, "telemetry": telemetry}


def compute_lift(baseline_results: list[dict[str, Any]], treatment_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare baseline and treatment arms by scenario id."""
    base_by_id = {item["id"]: item for item in baseline_results}
    treat_by_id = {item["id"]: item for item in treatment_results}
    shared_ids = [sid for sid in treat_by_id if sid in base_by_id]
    if not shared_ids:
        return {"paired_scenarios": 0, "baseline_pass_rate": 0.0, "treatment_pass_rate": 0.0, "pass_rate_lift": 0.0, "gained": [], "regressed": []}

    base_passes = sum(1 for sid in shared_ids if base_by_id[sid].get("passed"))
    treat_passes = sum(1 for sid in shared_ids if treat_by_id[sid].get("passed"))
    gained = [sid for sid in shared_ids if not base_by_id[sid].get("passed") and treat_by_id[sid].get("passed")]
    regressed = [sid for sid in shared_ids if base_by_id[sid].get("passed") and not treat_by_id[sid].get("passed")]
    dur_deltas = [
        treat_by_id[sid]["duration_seconds"] - base_by_id[sid]["duration_seconds"]
        for sid in shared_ids
        if isinstance(treat_by_id[sid].get("duration_seconds"), (int, float))
        and isinstance(base_by_id[sid].get("duration_seconds"), (int, float))
    ]
    tok_deltas = [
        treat_by_id[sid]["telemetry"]["output_tokens"] - base_by_id[sid]["telemetry"]["output_tokens"]
        for sid in shared_ids
        if isinstance(treat_by_id[sid].get("telemetry"), dict)
        and isinstance(base_by_id[sid].get("telemetry"), dict)
        and isinstance(treat_by_id[sid]["telemetry"].get("output_tokens"), int)
        and isinstance(base_by_id[sid]["telemetry"].get("output_tokens"), int)
    ]
    total = len(shared_ids)
    return {
        "paired_scenarios": total,
        "baseline_pass_rate": round(base_passes / total, 4),
        "treatment_pass_rate": round(treat_passes / total, 4),
        "pass_rate_lift": round((treat_passes - base_passes) / total, 4),
        "gained": gained,
        "regressed": regressed,
        "mean_duration_delta_seconds": round(sum(dur_deltas) / len(dur_deltas), 2) if dur_deltas else None,
        "mean_output_tokens_delta": round(sum(tok_deltas) / len(tok_deltas), 1) if tok_deltas else None,
    }


def run_claude(
    executable: str,
    prompt: str,
    cwd: Path,
    timeout: int,
    *,
    mode: str = "skill",
    keep_dir: Path | None = None,
) -> tuple[str, bool, str | None, dict[str, Any]]:
    """Run one non-interactive Claude Code session and return (final message, ok, error, telemetry)."""
    env = {key: value for key, value in os.environ.items() if key not in {"CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"}}
    state_dir = tempfile.mkdtemp(prefix="cleancoding-hook-state-")
    env["CLEANCODING_STATE_DIR"] = state_dir
    command = build_claude_command(executable, mode=mode, plugin_root=ROOT)
    try:
        completed = subprocess.run(command, cwd=cwd, env=env, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        shutil.rmtree(state_dir, ignore_errors=True)
        return "", False, "timeout", {}
    finally:
        shutil.rmtree(state_dir, ignore_errors=True)
    if keep_dir is not None:
        (keep_dir / f"{cwd.name}.{mode}.stream.jsonl").write_text(completed.stdout, encoding="utf-8")
    parsed = parse_claude_stream(completed.stdout)
    message = parsed["message"]
    denials = parsed["denials"]
    telemetry = parsed["telemetry"]
    if completed.returncode != 0:
        return message, False, f"claude_exit_{completed.returncode}: {completed.stderr[-500:]}", telemetry
    blocked = [d.get("tool_name") for d in denials if d.get("tool_name") not in {"PowerShell"}]
    if blocked:
        return message, False, f"permission_denied: {sorted(set(blocked))}", telemetry
    return message, True, None, telemetry


def run_codex(executable: str, prompt: str, cwd: Path, timeout: int, *, mode: str = "skill") -> tuple[str, bool, str | None, dict[str, Any]]:
    output = cwd / ".eval-output"
    output.mkdir(exist_ok=True)
    last_message = output / "last-message.txt"
    if mode == "plugin":
        codex_hooks = cwd / ".codex"
        codex_hooks.mkdir(exist_ok=True)
        hooks_text = (ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8").replace("${CLAUDE_PLUGIN_ROOT}", ROOT.as_posix())
        (codex_hooks / "hooks.json").write_text(hooks_text, encoding="utf-8")
    command = [executable, "exec", "--skip-git-repo-check", "--sandbox", "workspace-write", "--color", "never", "-C", str(cwd), "--output-last-message", str(last_message), "-"]
    try:
        completed = subprocess.run(command, cwd=cwd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        shutil.rmtree(cwd / ".codex", ignore_errors=True)
        return "", False, "timeout", {}
    message = last_message.read_text(encoding="utf-8") if last_message.is_file() else completed.stdout
    shutil.rmtree(output, ignore_errors=True)
    shutil.rmtree(cwd / ".codex", ignore_errors=True)
    return message, completed.returncode == 0, None if completed.returncode == 0 else f"codex_exit_{completed.returncode}: {completed.stderr[-500:]}", {}


def evaluate(
    scenario: dict[str, Any],
    runner: str,
    executable: str,
    work_root: Path,
    timeout: int,
    *,
    mode: str = "skill",
    keep: bool = False,
) -> dict[str, Any]:
    fixture = EVALS / scenario["fixture"]
    work = work_root / f"{scenario['id']}-{mode}"
    shutil.copytree(fixture, work)
    prompt = build_prompt(SKILL_ROOT, (fixture / "TASK.md").read_text(encoding="utf-8"), mode=mode)
    started = time.monotonic()
    print(f"[start] {scenario['id']} mode={mode}", flush=True)
    if runner == "claude":
        message, ok, error, telemetry = run_claude(executable, prompt, work, timeout, mode=mode, keep_dir=work_root if keep else None)
    else:
        message, ok, error, telemetry = run_codex(executable, prompt, work, timeout, mode=mode)
    duration = round(time.monotonic() - started, 1)
    checks = grade(scenario, fixture, work, message)
    if keep:
        (work_root / f"{scenario['id']}.{mode}.final-message.txt").write_text(message, encoding="utf-8")
        if error:
            (work_root / f"{scenario['id']}.{mode}.error.txt").write_text(error, encoding="utf-8")
    passed = ok and all(checks.values())
    print(f"[finish] {scenario['id']} mode={mode} passed={passed} duration={duration}s checks={checks}", flush=True)
    return {
        "id": scenario["id"],
        "mode": mode,
        "task_type": scenario["task_type"],
        "run_ok": ok,
        "error": error,
        "duration_seconds": duration,
        "telemetry": telemetry,
        "checks": checks,
        "passed": passed,
        "final_message_sha256": hashlib.sha256(message.encode("utf-8")).hexdigest(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runner", choices=("claude", "codex"), default="claude")
    parser.add_argument("--mode", choices=("skill", "baseline", "plugin"), default="skill")
    parser.add_argument("--baseline", action="store_true", help="run the no-skill baseline arm")
    parser.add_argument("--with-plugin", action="store_true", help="run with the full plugin directory and active lifecycle hooks")
    parser.add_argument("--compare-arms", action="store_true", help="run baseline and plugin arms back to back and compute lift")
    parser.add_argument("--executable", help="override the runner executable name or path")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--scenario", action="append", default=[])
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--keep", action="store_true", help="keep the working copies for inspection")
    parser.add_argument("--grade-only", type=Path, help="grade an existing working directory instead of running an agent")
    parser.add_argument("--message-file", type=Path, help="final agent message to grade with --grade-only")
    args = parser.parse_args(argv)

    mode = args.mode
    if args.baseline and args.with_plugin:
        parser.error("choose either --baseline or --with-plugin, or use --compare-arms")
    if args.baseline:
        mode = "baseline"
    elif args.with_plugin:
        mode = "plugin"

    scenarios = load_json(EVALS / "scenarios.json")
    selected = set(args.scenario)
    if selected:
        scenarios = [scenario for scenario in scenarios if scenario["id"] in selected]
        missing = selected - {scenario["id"] for scenario in scenarios}
        if missing:
            parser.error(f"unknown scenarios: {sorted(missing)}")

    if args.grade_only:
        if len(scenarios) != 1:
            parser.error("--grade-only needs exactly one --scenario")
        message = args.message_file.read_text(encoding="utf-8") if args.message_file else ""
        checks = grade(scenarios[0], EVALS / scenarios[0]["fixture"], args.grade_only, message)
        print(json.dumps(checks, indent=2))
        return 0 if all(checks.values()) else 1

    executable = shutil.which(args.executable or args.runner)
    if not executable:
        parser.error(f"runner executable not found: {args.executable or args.runner}")
    if not args.output:
        parser.error("--output is required when running agents")
    version = subprocess.run([executable, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False).stdout.strip()
    skill_text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    skill_digest = "sha256:" + hashlib.sha256(skill_text.encode("utf-8")).hexdigest()

    work_root = Path(tempfile.mkdtemp(prefix="cleancoding-evals-"))
    try:
        if args.compare_arms:
            base_results = [evaluate(s, args.runner, executable, work_root, args.timeout, mode="baseline", keep=args.keep) for s in scenarios]
            plug_results = [evaluate(s, args.runner, executable, work_root, args.timeout, mode="plugin", keep=args.keep) for s in scenarios]
            comparison = compute_lift(base_results, plug_results)
            record = {
                "schema_version": "1.1",
                "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "runner": f"{args.runner} {version}".strip(),
                "skill_digest": skill_digest,
                "mode": "compare-arms",
                "baseline_results": base_results,
                "results": plug_results,
                "comparison": comparison,
                "summary": {"passed": sum(item["passed"] for item in plug_results), "failed": sum(not item["passed"] for item in plug_results), "total": len(plug_results)},
            }
        else:
            results = [evaluate(s, args.runner, executable, work_root, args.timeout, mode=mode, keep=args.keep) for s in scenarios]
            record = {
                "schema_version": "1.1",
                "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "runner": f"{args.runner} {version}".strip(),
                "skill_digest": skill_digest,
                "mode": mode,
                "method": "Fresh non-interactive agent session per scenario in a disposable fixture copy; deterministic file, test, and message grading; transcripts discarded.",
                "results": results,
                "summary": {"passed": sum(item["passed"] for item in results), "failed": sum(not item["passed"] for item in results), "total": len(results)},
            }
    finally:
        if args.keep:
            print(f"working copies kept at {work_root}")
        else:
            shutil.rmtree(work_root, ignore_errors=True)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record["summary"]))
    return 0 if record["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
