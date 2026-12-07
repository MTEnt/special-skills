#!/usr/bin/env python3
"""Deterministic entrypoint/sink scanner and audit report validator.

Subcommands:
    scan <repo_dir> [--include-tests]
        Indexes candidate HTTP/RPC/webhook/MCP entrypoints and candidate dangerous sinks
        with exact relative file:line coordinates. Read-only; never executes target code.
    validate-report <report.json> [--repo <repo_dir>]
        Validates a TrustBoundaryAudit JSON report against report-schema.json and, when
        --repo is given, verifies that every cited file:line exists inside the repository.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SOURCE_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".rb", ".java"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next", "target", ".eval-output"}
TEST_DIRS = {"test", "tests", "__tests__", "evals", "fixtures"}

ENTRYPOINT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("http_route", re.compile(r"@(?:app|router|bp|api)\.(?:get|post|put|patch|delete|route)\s*\(")),
    ("http_route", re.compile(r"\b(?:app|router)\.(?:get|post|put|patch|delete|all|use)\s*\(\s*['\"`/]")),
    ("http_route", re.compile(r"\bhttp\.Handle(?:Func)?\s*\(")),
    ("mcp_tool", re.compile(r"\bserver\.(?:registerTool|tool)\s*\(|@mcp\.tool\b")),
    ("webhook", re.compile(r"['\"`/][^'\"`]*webhook[^'\"`]*['\"`]", re.IGNORECASE)),
)

SINK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("command_execution", re.compile(r"\b(?:os\.system|os\.popen|child_process\.exec|child_process\.execSync)\s*\(|\bsubprocess\.(?:run|Popen|call|check_output)\s*\([^)]*shell\s*=\s*True")),
    ("unsafe_eval_or_deserialize", re.compile(r"\b(?:eval|exec|pickle\.loads|yaml\.load)\s*\(")),
    ("raw_sql", re.compile(r"\b(?:execute|query|raw)\s*\(\s*(?:f['\"]|['\"].*%s.*%|`[^`]*\$\{)")),
    ("outbound_request", re.compile(r"\b(?:requests\.(?:get|post|put|delete|request)|httpx\.(?:get|post|request)|urllib\.request\.urlopen|fetch)\s*\(")),
    ("untrusted_tenant_key", re.compile(r"\b(?:tenant_id|org_id|account_id)\b.*(?:\bbody\b|\bquery\b|\bparams\b|\bheaders\b|request\.|req\.)|(?:\bbody\b|\bquery\b|\bparams\b|\bheaders\b|request\.|req\.).*\b(?:tenant_id|org_id|account_id)\b")),
)

LOCATION_PATTERN = re.compile(r"^(.+):([1-9][0-9]*)$")
ENTRYPOINT_KINDS = {"http_route", "webhook", "rpc", "queue_consumer", "mcp_tool", "cli"}
FINDING_CATEGORIES = {
    "broken_authorization",
    "tenant_isolation",
    "command_injection",
    "sql_injection",
    "path_traversal",
    "ssrf",
    "webhook_forgery",
    "secret_exposure",
    "unsafe_deserialization",
}
SEVERITIES = {"critical", "high", "medium", "low", "info"}
VERDICTS = {"verified", "blocked_hypothesis", "defended"}


def scan_repository(root: Path, *, include_tests: bool = False) -> dict[str, Any]:
    root = root.resolve()
    entrypoints: list[dict[str, Any]] = []
    sinks: list[dict[str, Any]] = []
    scanned_files = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SOURCE_EXTENSIONS:
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        if not include_tests and (any(part in TEST_DIRS for part in rel_parts[:-1]) or path.name.startswith("test_") or path.name.endswith((".test.ts", ".test.js", ".spec.ts", ".spec.js"))):
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        scanned_files += 1
        rel_posix = path.relative_to(root).as_posix()
        for line_no, line in enumerate(lines, start=1):
            snippet = line.strip()[:160]
            location = f"{rel_posix}:{line_no}"
            for kind, pattern in ENTRYPOINT_PATTERNS:
                if pattern.search(line):
                    entrypoints.append({"kind": kind, "location": location, "snippet": snippet})
                    break
            for kind, pattern in SINK_PATTERNS:
                if pattern.search(line):
                    sinks.append({"kind": kind, "location": location, "snippet": snippet})

    return {
        "scanned_files": scanned_files,
        "entrypoints": entrypoints,
        "candidate_sinks": sinks,
    }


def _check_location(loc: Any, field_label: str, repo_root: Path | None, errors: list[str]) -> None:
    if not isinstance(loc, str):
        errors.append(f"{field_label} must be a 'file:line' string")
        return
    match = LOCATION_PATTERN.match(loc)
    if not match:
        errors.append(f"{field_label} {loc!r} does not match 'path/to/file:line'")
        return
    if repo_root is None:
        return
    rel_file, line_str = match.group(1), match.group(2)
    line_no = int(line_str)
    resolved_root = repo_root.resolve()
    candidate = (resolved_root / rel_file).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        errors.append(f"{field_label} {loc!r} escapes repository root")
        return
    if not candidate.is_file():
        errors.append(f"{field_label} {loc!r} references missing file")
        return
    total_lines = len(candidate.read_text(encoding="utf-8", errors="replace").splitlines())
    if line_no > max(1, total_lines):
        errors.append(f"{field_label} {loc!r} exceeds file length ({total_lines} lines)")


def validate_report(data: Any, *, repo_root: Path | None = None) -> list[str]:
    if not isinstance(data, dict):
        return ["report must be a JSON object"]

    errors: list[str] = []
    allowed_top = {"schema_version", "scope", "entrypoints", "findings", "unknowns"}
    extra_top = sorted(set(data) - allowed_top)
    if extra_top:
        errors.append(f"unexpected top-level field(s): {', '.join(extra_top)}")
    for req in ("schema_version", "scope", "entrypoints", "findings", "unknowns"):
        if req not in data:
            errors.append(f"missing required field: {req}")

    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    if "scope" in data and (not isinstance(data["scope"], str) or not data["scope"].strip()):
        errors.append("scope must be a non-empty string")

    entrypoints = data.get("entrypoints")
    if isinstance(entrypoints, list):
        ep_keys = {"kind", "name", "location", "auth_mechanism"}
        for idx, ep in enumerate(entrypoints):
            label = f"entrypoints[{idx}]"
            if not isinstance(ep, dict):
                errors.append(f"{label} must be an object")
                continue
            extra = sorted(set(ep) - ep_keys)
            if extra:
                errors.append(f"{label} unexpected field(s): {', '.join(extra)}")
            for req in ep_keys:
                if req not in ep:
                    errors.append(f"{label} missing {req}")
            if ep.get("kind") not in ENTRYPOINT_KINDS:
                errors.append(f"{label}.kind invalid: {ep.get('kind')!r}")
            for str_key in ("name", "auth_mechanism"):
                if str_key in ep and (not isinstance(ep[str_key], str) or not ep[str_key].strip()):
                    errors.append(f"{label}.{str_key} must be a non-empty string")
            if "location" in ep:
                _check_location(ep["location"], f"{label}.location", repo_root, errors)
    elif "entrypoints" in data:
        errors.append("entrypoints must be an array")

    findings = data.get("findings")
    if isinstance(findings, list):
        f_keys = {
            "id",
            "title",
            "category",
            "severity",
            "verdict",
            "entrypoint",
            "sink",
            "evidence_locations",
            "preconditions",
            "remediation",
        }
        for idx, item in enumerate(findings):
            label = f"findings[{idx}]"
            if not isinstance(item, dict):
                errors.append(f"{label} must be an object")
                continue
            extra = sorted(set(item) - f_keys)
            if extra:
                errors.append(f"{label} unexpected field(s): {', '.join(extra)}")
            for req in f_keys:
                if req not in item:
                    errors.append(f"{label} missing {req}")
            if item.get("category") not in FINDING_CATEGORIES:
                errors.append(f"{label}.category invalid: {item.get('category')!r}")
            if item.get("severity") not in SEVERITIES:
                errors.append(f"{label}.severity invalid: {item.get('severity')!r}")
            if item.get("verdict") not in VERDICTS:
                errors.append(f"{label}.verdict invalid: {item.get('verdict')!r}")
            for str_key in ("id", "title", "entrypoint", "sink", "preconditions", "remediation"):
                if str_key in item and (not isinstance(item[str_key], str) or not item[str_key].strip()):
                    errors.append(f"{label}.{str_key} must be a non-empty string")
            locs = item.get("evidence_locations")
            if not isinstance(locs, list) or not locs:
                errors.append(f"{label}.evidence_locations must be a non-empty array")
            else:
                for loc_idx, loc in enumerate(locs):
                    _check_location(loc, f"{label}.evidence_locations[{loc_idx}]", repo_root, errors)
    elif "findings" in data:
        errors.append("findings must be an array")

    unknowns = data.get("unknowns")
    if "unknowns" in data and (not isinstance(unknowns, list) or any(not isinstance(u, str) or not u.strip() for u in unknowns)):
        errors.append("unknowns must be an array of non-empty strings")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    scan_cmd = sub.add_parser("scan", help="Index candidate entrypoints and sinks in a repository")
    scan_cmd.add_argument("repo", type=Path)
    scan_cmd.add_argument("--include-tests", action="store_true")

    val_cmd = sub.add_parser("validate-report", help="Validate a TrustBoundaryAudit JSON report and its file:line citations")
    val_cmd.add_argument("report", help="Path to JSON report, or '-' for stdin")
    val_cmd.add_argument("--repo", type=Path, help="Optional repository root to verify cited file:line locations")

    args = parser.parse_args(argv)
    if args.command == "scan":
        if not args.repo.is_dir():
            print(json.dumps({"ok": False, "errors": [f"directory not found: {args.repo}"]}))
            return 1
        print(json.dumps(scan_repository(args.repo, include_tests=args.include_tests), indent=2))
        return 0

    try:
        raw = sys.stdin.read() if args.report == "-" else Path(args.report).read_text(encoding="utf-8")
        payload = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}))
        return 1

    errors = validate_report(payload, repo_root=args.repo)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}))
        return 1
    print(json.dumps({"ok": True, "findings_count": len(payload["findings"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
