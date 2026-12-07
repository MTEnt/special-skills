---
name: trust-boundary-audit
description: "Audit source repositories and multi-service codebases for broken authorization, tenant-isolation bypasses, untrusted-input to dangerous-sink paths, SSRF, and credential leaks. Use when reviewing application or API security, mapping HTTP, webhook, queue, or MCP entrypoints to privileged sinks, or verifying cross-service trust boundaries before release. For live prompt-injection handling while reading external text use untrusted-content; for executable workflow GraphSpec validation use graph-engineering."
license: MIT
metadata:
  version: "1.0.0"
  author: MTEnt
---

# Trust Boundary Audit

Trace how untrusted input and caller identity cross trust boundaries in code. Report only what the inspected source and configuration actually support, and do not modify repository files unless the user explicitly requests fixes.

## Operating contract

1. **Stay read-only during an audit.** Never edit source files, install dependencies, call live external endpoints, or exploit running services to prove a finding.
2. **Ground every claim in exact locations.** Cite `path/to/file.ext:line` for the entrypoint, any authorization or validation guard on the path, and the privileged sink. Never invent line numbers or assume middleware exists without reading where routes are mounted.
3. **Trace across service hops.** A check at an edge gateway does not protect an internal service if the internal handler trusts caller-supplied `tenant_id`, `org_id`, `user_id`, or role headers that an unauthenticated or peer caller can forge.
4. **Separate verified flaws from hypotheses.** Label a finding `verified` only when the full entrypoint-to-sink path and missing control are visible in the repository. When runtime infrastructure (API gateway config, IAM policy, reverse proxy) sits outside the repo and could enforce the control, label the item `blocked_hypothesis` and name the missing artifact.
5. **Respect defended paths.** Parameterized queries, verified principal-bound tenant lookups, constant-time webhook HMAC checks before parsing, and strict allowlists are `defended`; do not pad a report by flagging safe code as vulnerable.

## Five-phase audit workflow

Read [audit-phases.md](references/audit-phases.md) for the per-phase checklist and [report-schema.json](references/report-schema.json) when emitting JSON output.

1. **Index candidate surfaces.** Run `python scripts/boundary_scan.py scan <target-dir>` to collect deterministic `file:line` candidates for HTTP/RPC/webhook/MCP entrypoints, shell/SQL/path/HTTP sinks, and raw tenant identifiers. Treat scanner output as a map of starting points, never as a finished vulnerability list.
2. **Map entrypoints and principal binding.** For each exposed route, webhook, queue consumer, or tool handler, record how caller identity is authenticated and where that principal is attached to request context.
3. **Verify authorization and tenant isolation.** Confirm every state-changing or sensitive-read operation checks object ownership and scopes queries by the authenticated principal rather than request body, query, or path parameters (`IDOR` / `BOLA`). Check internal service-to-service calls for forwarded-header spoofing.
4. **Trace untrusted data to sinks.** Follow untrusted fields from entrypoints (including webhook payloads, uploaded metadata, database records written by external users, and model/tool outputs) into command execution, SQL or template interpolation, filesystem paths, outbound URLs (`SSRF`), and deserialization.
5. **Check secret boundaries and validate citations.** Inspect secret loading, cross-service token forwarding, and error/log redaction. When returning or saving a structured JSON report, run `python scripts/boundary_scan.py validate-report <report.json> --repo <target-dir>` so schema compliance and every `file:line` citation are verified before reporting.

## Verdict discipline

| Verdict | When to use | Required evidence |
| --- | --- | --- |
| `verified` | Full path from reachable entrypoint to sink or unauthorized state access is present in code with no effective guard. | Entrypoint `file:line`, sink `file:line`, inspected route/middleware mount, and concrete trigger precondition. |
| `blocked_hypothesis` | Code path lacks an in-repo guard, but an external gateway, schema proxy, or deployment policy not in the repo may block it. | Observed code path `file:line` plus the exact missing config or infrastructure record needed to confirm. |
| `defended` | Candidate sink or sensitive route enforces parameterization, principal-bound authorization, signature verification, or strict allowlisting. | Guard `file:line` showing why the candidate is safe (include only when summarizing audited high-risk surfaces). |

<!-- contract:handoff-receipt:start -->
## Close with a receipt

After tool-using or mutating work, end the response with a compact factual receipt. Omit it when no work was performed. Every line comes from the recorded actions of this session, not from memory of what was intended.

```text
RECEIPT
Outcome: <what was delivered or decided>
Changed: <files, systems, or state touched; "none" when read-only>
Verified: <checks run and their observed results>
Unverified: <claims, risks, or checks that were skipped, with the reason>
Open: <blocked or deferred items and who decides>
```
<!-- contract:handoff-receipt:end -->
