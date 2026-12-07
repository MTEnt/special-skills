# Agent guidelines for Special Skills

## Architecture

- Each directory under `plugins/<name>/` is a dual-runtime package for Claude Code (`.claude-plugin/plugin.json`) and Codex (`.codex-plugin/plugin.json`).
- Each skill inside `plugins/<name>/skills/<skill-name>/` is also a standalone [Agent Skills](https://agentskills.io) package installable via `npx skills add MTEnt/special-skills --skill <skill-name>`. Never reference files outside `skills/<skill-name>/` from `SKILL.md` or `references/`.
- Shared rules and schemas live once under `contracts/`. Markdown rules embed verbatim between `<!-- contract:<name>:start -->` and `<!-- contract:<name>:end -->` markers; JSON Schemas (`*.schema.json`) are copied verbatim into each consuming skill's `references/` folder.
- Skill-level rules live once in `plugins/skill-authoring/skills/skill-authoring/scripts/skill_lint.py` and are imported by `scripts/validate_repo.py`.

## Required checks before finishing

Run the validator and affected test suites after every edit:

```bash
python -m pip install -r plugins/skill-authoring/skills/skill-authoring/requirements.txt
python scripts/validate_repo.py --strict-overlap
python -m unittest discover -s scripts/tests -v
python -m unittest discover -s plugins/skill-authoring/skills/skill-authoring/tests -v
```

For any modified plugin that ships `tests/`, also run `python -m unittest discover -s tests -v` from that plugin's root (and from `skills/<skill>/` when a skill carries its own `tests/` directory, such as `graph-engineering`).

## Invariants

- Keep `SKILL.md` under 10 KB (hard cap 16 KB and 500 lines), move reference tables and examples into `references/`, and include `agents/openai.yaml` in every skill directory.
- Keep `metadata.version` in `SKILL.md`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, and `.claude-plugin/marketplace.json` synchronized whenever a single-skill plugin changes, and record user-visible changes with a dated entry in `CHANGELOG.md`.
- List every plugin directory in both `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json`.
- Do not add `"hooks": "./hooks/hooks.json"` to `.claude-plugin/plugin.json`; both runtimes discover `hooks/hooks.json` automatically.
- Write lifecycle hooks with the Python standard library only, double-quote all `${CLAUDE_PLUGIN_ROOT}` and `${CLAUDE_SKILL_DIR}` paths, fail open (`exit 0` with no output on internal errors), and store only digests, counters, and numeric timestamps under `$TMPDIR/special-*`.
- Never commit `__pycache__`, `node_modules`, `.eval-output`, `.env`, credentials, or raw session transcripts.
