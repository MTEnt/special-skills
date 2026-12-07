# Changelog

## 1.1.1 - 2026-12-07

- Support Google Antigravity camelCase lifecycle hook payloads (`hookEventName`, `conversationId`, `toolCall`, `continuationActive`, and `transcriptPath` `PLANNER_RESPONSE` receipt checks) alongside Claude Code and Codex.

## 1.1.0 - 2026-12-07

- Add `skills/cleancoding/scripts/validate_task_contract.py` and vendor `task-contract.schema.json` inside `references/` for standalone `npx skills add` installs.
- Add a one-time `PreToolUse` pre-edit readiness reminder (and opt-in `CLEANCODING_STRICT_PREFLIGHT=1` blocking mode), Windows PowerShell cmdlet and `Invoke-Pester` classification, and `--baseline` plus `--with-plugin` arms in `evals/run_behavior_suite.py`.

## 1.0.3 - 2026-10-23

- Remove the redundant Claude hook manifest reference; keep automatic hooks/hooks.json discovery.

## 1.0.2 - 2026-09-23

- Narrowed the `PostToolUse` hook matcher from every tool to mutating tools and shell tools only. The gate classified read-only tools as neutral anyway, so behavior is unchanged and the hook no longer runs on every `Read`, `Grep`, or `Glob` call.

## 1.0.1 - 2026-09-23

- Updated repository links and installation instructions for the Special Skills marketplace (`special-skills`).
- Renamed the default temporary-state directory to `special-cleancoding`; start a new conversation after updating. Existing temporary state is not migrated.

## 1.0.0 - 2026-09-05

- Moved to the plugin layout (`skills/cleancoding/`) so both Claude Code and Codex install it from the repository marketplace.
- Split the 22 KB single-file skill into a concise `SKILL.md` plus six references loaded by risk trigger.
- Embedded the shared repeated-attempt stop rule and handoff receipt from `contracts/`; the stop receipt is now `LOOP LIMIT REACHED` in every package.
- Added the `verification_gate.py` Stop hook: a final response that changed files must carry a receipt, and the agent is told when no verification ran after the last change.
- Added a behavior eval suite (`evals/`) with deterministic fixture grading for defect, flaky-retry, scope, refactor, review, and loop-limit scenarios, plus a recorded run (`evals/behavior-results.json`). The Claude runner sends the prompt through stdin and allowlists tools explicitly: on Windows the npm `claude.CMD` shim mangles multi-line arguments and drops the flags after them, and `--dangerously-skip-permissions` is refused when the runner is launched from inside a Claude Code session. Permission denials are surfaced as run errors rather than graded as agent failures.

## 0.1.0 - 2026-08-05

- Initial standalone skill.
