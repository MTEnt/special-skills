# Changelog

## 0.2.2 - 2026-12-07

- Support Google Antigravity `SessionStart` `injectSteps` payloads alongside Claude Code and Codex.

## 0.2.1 - 2026-10-23

- Remove the redundant Claude hook manifest reference; keep automatic hooks/hooks.json discovery.

## 0.2.0 - 2026-09-05

- Embedded the shared handoff receipt from `contracts/handoff-receipt.md`; the closing receipt is now the same `RECEIPT` block that `cleancoding` writes and that later retrospective answers are read from.
- Added a Claude Code manifest and a README; hook commands resolve `python` or `python3`.
- Added `metadata.version` to the skill frontmatter.

## 0.1.0 - 2026-08-26

- First marketplace release: retrospective recall policy with a `SessionStart` hook.
