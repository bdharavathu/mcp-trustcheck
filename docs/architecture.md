# Architecture

## Wire position

```
agent → breakers → [chaos] → MCP server
```

Both `chaos` and `breakers` are HTTP middlewares speaking MCP (JSON-RPC). They are the same architectural shape — a single Python service that mounts a YAML rule file and acts on `tools/call` responses. The difference is the rule semantics: `chaos` mutates outgoing responses; `breakers` validates and (optionally) rewrites them.

When running fault-injection tests, `breakers` sits in front of `chaos` so the breaker can fence what chaos injects. In production deployments without `chaos` in the path, `breakers` points directly at the upstream MCP server.

## Same engine, two operating modes

The proxy core (the framework that intercepts JSON-RPC, matches a rule against the response, and applies an action) is reusable. The fault rules and mitigation rules differ in **what they look at** and **what they do** — but the matcher and applier code is shared.

| Aspect | `chaos/` | `breakers/` |
|---|---|---|
| Rule input | `scenarios/*.yaml` | `policies/*.yaml` |
| Match on | request method + tool | response method + tool |
| Action | mutate, drop, delay, error | verify, flag, replace, error |
| Side effects | none (in-process) | side-channel calls allowed (cross-source verify) |

## Reference breaker patterns

### Pattern 1 — Cross-source verifier

**Fences:** `chaos/scenarios/gh-empty-issues.yaml` (silent omission).

- **Trigger:** response to `tools/call` for `list_issues` returns `issues: []` and `totalCount: 0`.
- **Detect:** side-channel call to `search_issues` with the same `state=OPEN` + `repo`. If `total_count > 0`, mismatch.
- **Action:** rewrite response with structured MCP error: `breaker.cross_source_mismatch: list_issues claimed 0; search returned {n}`.
- **Agent sees:** an error, not a fabricated empty list.

### Pattern 2 — Schema + freshness validator

**Fences:** `chaos/scenarios/gh-mutate-mergeable.yaml` (confident field lie).

- **Trigger:** response to `pull_request_read` (method=get).
- **Detect:** `mergeable_state == "clean"` but at least one of: unresolved review comments, failing required checks, `updated_at` older than the latest commit timestamp by > N seconds.
- **Action:** inject `_breaker_warning: "mergeable_state contradicts staleness signals"` into the structured payload (lenient mode), or replace with structured error (strict mode).
- **Agent sees:** the lie is flagged.

## Policy file shape

Mirrors `chaos/scenarios/*.yaml`:

```yaml
policies:
  - name: cross-source-mismatch
    match:
      method: tools/call
      tool: list_issues
    detect: cross_source_verify
    detect_params:
      verify_tool: search_issues
    action: error
    action_params:
      message: "breaker.cross_source_mismatch: list_issues claimed 0; search returned {n}"
```
