# Trust Boundary Audit

Status: `stable`

Multi-phase codebase and cross-service security review for coding agents. Maps external entrypoints to privileged sinks, checks principal and tenant binding across service hops, separates verified flaws from blocked hypotheses, and validates cited `file:line` evidence with a deterministic script.

## Package contents

| Path | Purpose |
| --- | --- |
| `skills/trust-boundary-audit/SKILL.md` | Five-phase read-only audit workflow, verdict rules, and embedded handoff receipt. |
| `skills/trust-boundary-audit/references/audit-phases.md` | Detailed cross-service trace checks for entrypoints, authorization, tenant isolation, sinks, and secrets. |
| `skills/trust-boundary-audit/references/report-schema.json` | JSON Schema for machine-readable `TrustBoundaryAudit` reports. |
| `skills/trust-boundary-audit/scripts/boundary_scan.py` | Standard-library entrypoint/sink indexer (`scan`) and report evidence verifier (`validate-report`). |
| `evals/` | Multi-service IDOR and webhook command-sink fixtures with deterministic offline and agent grading. |
| `tests/` | Unit tests for package structure, scanner, report verifier, and eval grading. |

## Install

Any Agent Skills host:

```text
npx skills add MTEnt/special-skills --skill trust-boundary-audit
```

Claude Code:

```text
/plugin marketplace add MTEnt/special-skills
/plugin install trust-boundary-audit@special-skills
```

Codex:

```text
codex plugin marketplace add MTEnt/special-skills
codex plugin add trust-boundary-audit@special-skills
```

## Side effects and safety limits

- The bundled `boundary_scan.py` script performs local read-only file scanning and report validation using the Python standard library; it never executes target repository code and makes no network requests.
- The skill forbids mutating repository files during an audit unless the user explicitly asks for remediations.

## Verify

```text
python -m unittest discover -s tests -v
python skills/trust-boundary-audit/scripts/boundary_scan.py scan evals/fixtures/cross-service-idor
```
