# Changelog

## 0.2.3 - 2026-12-07

- Support Google Antigravity `PreInvocation`, `PreToolUse`, and `PostToolUse` camelCase hook payloads alongside Claude Code and Codex.

## 0.2.2 - 2026-12-07

- Vendor `task-contract.schema.json` inside `skills/task-clock/references/` and clarify standalone `npx skills add` behavior when plugin hooks are absent.

## 0.2.1 - 2026-10-23

- Remove the redundant Claude hook manifest reference; keep automatic hooks/hooks.json discovery.

## 0.2.0 - 2026-09-05

- Runs on Claude Code as well as Codex: `prompt_id` is accepted as the turn identifier, a session without one is tracked as a single turn, and hook commands resolve `python` or `python3` through `${CLAUDE_PLUGIN_ROOT}`.
- Reassessment text now refers to the shared `LOOP LIMIT REACHED` stop rule instead of the retired Anti Loop receipt.
- The budget line is documented as the `budget` object of the shared task contract.
- Added a Claude Code manifest, `metadata.version`, and this changelog.

## 0.1.0 - 2026-08-26

- First marketplace release: five-factor difficulty score, budget line, SQLite-backed elapsed-time and repeated-call signals.
