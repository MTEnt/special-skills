# Security policy

## Scope and threat model

Special Skills ships Agent Skills (`SKILL.md` directories), deterministic standard-library scripts, and opt-in lifecycle hooks for Claude Code and Codex. Each package states its runtime surface in its own `README.md` and in the root `README.md` table:

- Prose-only packages (`untrusted-content`, `ai-native-sdlc`) install instructions and references with no executable hooks.
- Tooling packages (`graph-engineering`, `skill-authoring`, `marketing-hub`, `video-to-particle-field`) include local Python or React helpers that run only when invoked and perform no implicit network requests.
- Hook-enforced packages (`cleancoding`, `anti-loop`, `anti-amnesia`, `temporal-tasks`) execute Python lifecycle scripts on host events (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop`, `SessionEnd`).

## Lifecycle hook guarantees

Every lifecycle hook in this repository is bound by four rules, tested in CI on Linux and Windows:

1. Standard library only, with explicit timeouts of 3 to 10 seconds and zero network calls.
2. Fail-open execution: malformed JSON, missing event fields, or filesystem errors exit `0` with no output so a hook defect never blocks user work.
3. Privacy-preserving state: temporary state lives under `$TMPDIR/special-*` and stores only SHA-256 digests, integer counters, and numeric timestamps. Prompts, shell commands, tool outputs, and file contents are never written to disk.
4. Bounded retention: session records are deleted on `SessionEnd` and expired automatically after 24 hours.

Review any hook script before enabling it in an environment that handles credentials, regulated data, or production systems.

## Supply-chain and prompt-injection checks

Repository CI runs `python scripts/validate_repo.py --strict-overlap` and `skill_lint.py` on every pull request and push to `main`:

- `SKILL.md` frontmatter is parsed strictly with `yaml.safe_load`, blocking arbitrary YAML tags and malformed mappings.
- Markdown files across skills, references, contracts, and package docs are scanned for bidirectional and zero-width Unicode characters, unsafe link schemes (`javascript:`, `data:`, `file:`, `vbscript:`), and suspicious instructions hidden in HTML comments.
- Hook commands and `allowed-tools` entries must double-quote `${CLAUDE_PLUGIN_ROOT}` and `${CLAUDE_SKILL_DIR}` expansions to prevent whitespace splitting and argument injection.
- Shared contracts in `contracts/` are verified byte for byte against every package that embeds or vendors them.
- Tagged releases publish SHA-256 digests and GitHub build provenance attestations via `.github/workflows/release-attestation.yml`.

## Reporting a vulnerability

Do not open a public issue for a suspected prompt-injection bypass, hook command-injection bug, path traversal, or state leak. Report vulnerabilities privately through [GitHub Security Advisories](https://github.com/MTEnt/special-skills/security/advisories/new) with the affected package name, version, reproduction payload, and observed behavior.
