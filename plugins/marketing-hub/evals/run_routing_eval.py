#!/usr/bin/env python3
"""Routing evaluation harness for marketing-hub's 44 specialist skills.

Supports three execution modes:
  - --grade-predictions FILE: deterministically grade a saved list of predicted skill names
  - --offline-lexical: run an IDF-weighted positive-vocabulary scorer over the 44 descriptions
  - --runner {claude,codex} --output FILE: evaluate live single-choice routing per scenario
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / "skills"
SCENARIOS_PATH = ROOT / "evals" / "routing-scenarios.json"
BOUNDARY_CLAUSE_PATTERN = re.compile(
    r"(?:;\s*|\.\s+)(?:do not use\b|not for\b|for\s+[^.;]+?\s+use\s+[a-z0-9-]+\b|use\s+[a-z0-9-]+\s+(?:for|when)\b).*",
    re.IGNORECASE | re.DOTALL,
)
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "for", "from", "how", "if", "in",
    "into", "is", "it", "its", "my", "not", "of", "on", "or", "our", "out", "should", "so",
    "that", "the", "their", "them", "this", "to", "up", "use", "we", "what", "when", "where",
    "which", "who", "why", "with",
}


def load_catalog(skills_dir: Path = SKILLS_DIR) -> dict[str, str]:
    catalog: dict[str, str] = {}
    for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
        text = skill_md.read_text(encoding="utf-8").replace("\r\n", "\n")
        end = text.find("\n---\n", 4)
        if not text.startswith("---\n") or end == -1:
            continue
        meta = yaml.safe_load(text[4:end])
        if isinstance(meta, dict) and meta.get("name") and meta.get("description"):
            catalog[str(meta["name"])] = str(meta["description"])
    return catalog


def positive_description(description: str) -> str:
    return BOUNDARY_CLAUSE_PATTERN.sub("", description).strip()


def _stem(token: str) -> str:
    for suffix in ("ing", "tion", "ions", "ments", "ment", "ers", "ies", "es", "ed", "s"):
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def _features(text: str) -> set[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS and len(w) > 1]
    stems = [_stem(w) for w in words]
    bigrams = [f"{stems[i]}_{stems[i + 1]}" for i in range(len(stems) - 1)]
    return set(words) | set(stems) | set(bigrams)


def build_lexical_index(catalog: dict[str, str]) -> tuple[dict[str, set[str]], dict[str, float]]:
    docs: dict[str, set[str]] = {}
    df: dict[str, int] = {}
    for name, desc in catalog.items():
        pos = positive_description(desc) + " " + name.replace("-", " ")
        feats = _features(pos)
        docs[name] = feats
        for feat in feats:
            df[feat] = df.get(feat, 0) + 1
    total = max(1, len(catalog))
    idf = {feat: math.log((1 + total) / (1 + count)) + 1.0 for feat, count in df.items()}
    return docs, idf


def lexical_route(prompt: str, catalog: dict[str, str], index: tuple[dict[str, set[str]], dict[str, float]] | None = None) -> str:
    docs, idf = index if index is not None else build_lexical_index(catalog)
    query = _features(prompt)
    best_name = ""
    best_score = -1.0
    for name in sorted(catalog):
        overlap = query & docs[name]
        score = sum(idf.get(feat, 1.0) * (1.4 if "_" in feat else 1.0) for feat in overlap)
        if score > best_score:
            best_score = score
            best_name = name
    return best_name


def grade_predictions(
    scenarios: list[dict[str, str]],
    predictions: list[str],
    valid_skills: set[str],
) -> dict[str, Any]:
    if len(predictions) != len(scenarios):
        raise ValueError(f"expected {len(scenarios)} predictions, got {len(predictions)}")
    correct = 0
    unknown: list[dict[str, Any]] = []
    confusions: list[dict[str, Any]] = []
    for idx, (scenario, raw_pred) in enumerate(zip(scenarios, predictions)):
        predicted = raw_pred.strip().lower()
        expected = scenario["expected"]
        if predicted not in valid_skills:
            unknown.append({"index": idx, "prompt": scenario["prompt"], "expected": expected, "predicted": raw_pred})
            confusions.append({"prompt": scenario["prompt"], "expected": expected, "predicted": raw_pred})
        elif predicted == expected:
            correct += 1
        else:
            confusions.append({"prompt": scenario["prompt"], "expected": expected, "predicted": predicted})
    total = len(scenarios)
    return {
        "total": total,
        "correct": correct,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "unknown_predictions": unknown,
        "confusions": confusions,
    }


def extract_skill_choice(raw: str, valid_skills: set[str]) -> str:
    cleaned = raw.strip().strip("`'\".").lower()
    if cleaned in valid_skills:
        return cleaned
    for token in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", raw.lower()):
        if token in valid_skills:
            return token
    return cleaned.splitlines()[0] if cleaned else ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenarios", type=Path, default=SCENARIOS_PATH)
    parser.add_argument("--offline-lexical", action="store_true", help="evaluate static lexical separability across all scenarios")
    parser.add_argument("--grade-predictions", type=Path, help="grade a JSON list of predicted skill names or {predicted: ...} objects")
    parser.add_argument("--runner", choices=("claude", "codex"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args(argv)

    catalog = load_catalog(SKILLS_DIR)
    valid_skills = set(catalog)
    scenarios = json.loads(args.scenarios.read_text(encoding="utf-8"))

    if args.grade_predictions:
        raw_preds = json.loads(args.grade_predictions.read_text(encoding="utf-8"))
        preds = [item["predicted"] if isinstance(item, dict) else str(item) for item in raw_preds]
        summary = grade_predictions(scenarios, preds, valid_skills)
        print(json.dumps(summary, indent=2))
        return 0 if summary["correct"] == summary["total"] else 1

    if args.offline_lexical:
        idx = build_lexical_index(catalog)
        preds = [lexical_route(s["prompt"], catalog, idx) for s in scenarios]
        summary = grade_predictions(scenarios, preds, valid_skills)
        if args.output:
            args.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: summary[k] for k in ("total", "correct", "accuracy")}, indent=2))
        return 0

    if not args.runner or not args.output:
        parser.error("choose --offline-lexical, --grade-predictions FILE, or --runner with --output")

    executable = shutil.which(args.runner)
    if not executable:
        parser.error(f"runner not found: {args.runner}")

    catalog_lines = "\n".join(f"- {name}: {desc}" for name, desc in sorted(catalog.items()))
    predictions: list[str] = []
    for scenario in scenarios:
        prompt = (
            "Select the single best matching skill name from the catalog below for the user request. "
            "Reply with ONLY the exact skill name and nothing else.\n\n"
            f"Catalog:\n{catalog_lines}\n\nRequest: {scenario['prompt']}\n"
        )
        if args.runner == "claude":
            env = {k: v for k, v in os.environ.items() if k not in {"CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"}}
            proc = subprocess.run([executable, "-p", "--output-format", "text"], env=env, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=args.timeout, check=False)
            raw = proc.stdout
        else:
            proc = subprocess.run([executable, "exec", "--skip-git-repo-check", "-"], input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=args.timeout, check=False)
            raw = proc.stdout
        predictions.append(extract_skill_choice(raw, valid_skills))

    summary = grade_predictions(scenarios, predictions, valid_skills)
    record = {
        "schema_version": "1.0",
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runner": args.runner,
        **summary,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"total": summary["total"], "correct": summary["correct"], "accuracy": summary["accuracy"]}))
    return 0 if summary["correct"] == summary["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
