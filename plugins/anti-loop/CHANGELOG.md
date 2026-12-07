# Changelog

## 0.3.5 - 2026-12-07

- Support Google Antigravity camelCase lifecycle hook payloads (`SessionStart`, `PreToolUse`, `PostToolUse`, and `PostInvocation` loop reminders) alongside Claude Code and Codex.

## 0.3.4 - 2026-12-07

- Vendor `task-contract.schema.json` inside `skills/anti-loop/references/`, synchronize verification and mutation classifiers with `cleancoding`, and detect Windows PowerShell file-mutating cmdlets and `Invoke-Pester` runs.

## 0.3.3 - 2026-10-23

- Remove the redundant Claude hook manifest reference; keep automatic hooks/hooks.json discovery.

## 0.3.2 - 2026-09-23

- Narrowed the `PostToolUse` loop-counter matcher from every tool to mutating tools and shell tools only. The counter ignored read-only tools anyway, so behavior is unchanged and the hook no longer runs on every `Read`, `Grep`, or `Glob` call.

## 0.3.1 - 2026-09-23

- Updated repository links and installation instructions for the Special Skills marketplace (`special-skills`).
- Renamed the default temporary-state directory to `special-anti-loop`; start a new conversation after updating. Existing temporary state is not migrated.

## 0.3.0 - 2026-09-05

- Replaced the package-specific three-attempt rule and `ANTI LOOP STOPPED THIS ATTEMPT` receipt with the shared repeated-attempt stop rule from `contracts/loop-limit.md`; the receipt is now `LOOP LIMIT REACHED` everywhere.
- Added `hooks/loop_limit.py`: a stateful `PostToolUse` hook that counts the same verification command failing again after a corrective change, reminds at the second failure, and requires the receipt at the third.
- Added a Claude Code manifest so the plugin installs from the repository marketplace on both runtimes; hook commands resolve `python` or `python3`.
- The `PreToolUse` advisory now also covers `MultiEdit`, `plugin.json`, and `marketplace.json`.
- Moved the research notes into `docs/`.

## 0.2.0 - 2026-08-26

- First marketplace release: scope anchor, growth constraints, stateless `SessionStart` and `PreToolUse` advisory hook.
