# Five-phase trust-boundary checklist

## Phase 1: Entrypoint inventory

Inspect where routers, RPC servers, webhook endpoints, background workers, and MCP/agent tools are mounted, not just individual handler functions:

- HTTP and RPC routes: router prefixes, global vs per-route middleware, public health/webhook exemptions that accidentally cover sibling paths.
- Webhooks and callbacks: confirm cryptographic signature verification (HMAC over the raw request bytes with constant-time comparison and timestamp replay bounds) runs before JSON deserialization or side effects.
- Queue, cron, and agent/MCP handlers: treat message payloads and LLM-supplied tool arguments with the same distrust as public HTTP parameters.

## Phase 2: Principal and tenant binding

- Locate where authentication resolves a verified principal (`sub`, `user_id`, `tenant_id`, scopes/roles).
- Flag any handler or internal RPC client that accepts `tenant_id`, `org_id`, `account_id`, or `actor_role` from a request body, query string, path parameter, or unauthenticated header (`X-Tenant-Id`, `X-User-Id`) without verifying that the authenticated principal owns or is authorized for that tenant.
- Check multi-step previews, jobs, and exports: an object created under tenant A must recheck tenant ownership when read, published, cancelled, or deleted by ID.

## Phase 3: Untrusted-input to sink tracing

Trace data flow from untrusted sources to high-consequence sinks:

- Process execution: `subprocess` with `shell=True`, `os.system`, `child_process.exec`, shell interpolation of filenames, branches, or URLs. Even without `shell=True`, check argument injection (leading `-` flags passed to `git`, `tar`, `curl`, or `ssh`).
- Storage queries: string-formatted SQL, raw ORM `extra`/`raw`/`text` clauses, unescaped NoSQL operator objects.
- Filesystem paths: `Path` or `path.join` combined with user input without `.resolve()` prefix containment against an intended base directory (note that `Path("/base") / "/etc/passwd"` discards `/base` in Python).
- Outbound network (`SSRF`): user-supplied URLs, webhook targets, or media fetchers that do not restrict scheme (`https`), resolve DNS once, and block loopback, link-local (`169.254.169.254`), and RFC 1918 ranges.

## Phase 4: Cross-service and secret boundaries

- Internal service hops: verify whether internal services authenticate callers (mTLS, signed service JWT, shared internal secret) or blindly trust headers that an external client can send directly or inject through an upstream proxy.
- Token forwarding: flag broad bearer tokens or cloud credentials forwarded to third-party webhooks, plugins, or untrusted sub-processes.
- Logging and errors: check that failure paths and debug traces do not echo Authorization headers, session cookies, signing secrets, or raw connection strings.

## Phase 5: Evidence verification

Before presenting findings:

1. Re-read the exact lines around every cited `file:line` to confirm no upstream decorator, middleware, or type validator already neutralizes the path.
2. Run `python scripts/boundary_scan.py validate-report <report.json> --repo <repo-dir>` whenever producing a JSON report artifact; fix or drop any citation that fails validation.
3. List uninspected deployment boundaries (ingress rules, database RLS policies outside the repo, cloud IAM roles) under `unknowns` and in the `Unverified:` line of the `RECEIPT`.
