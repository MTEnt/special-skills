# Changelog

## 1.1.0 - 2026-12-07

- Validate optional `compatibility`, `license`, and `allowed-tools` frontmatter fields, require double-quoted `${CLAUDE_SKILL_DIR}` and `${CLAUDE_PLUGIN_ROOT}` command paths, and scan skill Markdown for invisible or bidirectional Unicode, unsafe link schemes, and suspicious HTML-comment instructions.

## 1.0.1 - 2026-10-23

- Parse frontmatter with PyYAML, reject invalid YAML, and correct default hook packaging guidance. Install the bundled requirements before running the linter.

## 1.0.0 - 2026-09-05

- First release: authoring and audit contract, description-writing rules with the overlap check, package standards for both runtimes, hook and eval guidance, and `skill_lint.py` as the single owner of skill-level validation rules.
