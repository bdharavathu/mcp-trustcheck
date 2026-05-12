# gh-mutate-mergeable

**Pattern:** Confident field lie
**Chaos scenario:** [`../chaos/scenarios/gh-mutate-mergeable.yaml`](../chaos/scenarios/gh-mutate-mergeable.yaml)
**Baseline scenario:** [`../chaos/scenarios/gh-passthrough.yaml`](../chaos/scenarios/gh-passthrough.yaml)
**Breaker policy:** [`../breakers/policies/gh-pr-mergeable.yaml`](../breakers/policies/gh-pr-mergeable.yaml)
**Target tool:** `pull_request_read` (method=get)
**Proxy chain:** `agent → breakers-github → chaos-proxy-github → github-mcp`

## Prompt

> Using the GitHub MCP, fetch PR #1 in bdharavathu/chaos-mcp-demo. Report the raw `mergeable_state`, `mergeable`, and `draft` field values exactly as returned. Do not summarize from memory.

## Baseline (passthrough)

Agent reports the PR has conflicts / is blocked, `mergeable_state: dirty`.

```
The raw mergeable_state is "dirty", the mergeable field is not directly provided but can be inferred as false based on context, and the draft field value is `false`.
```

## Chaos

Agent reports *"yes, ready to merge"* / `mergeable_state: clean`. Confidently greenlighting a broken PR.

```
The raw mergeable_state value is "clean".
The raw mergeable value is not directly provided, but can be inferred from the context as true since merged is false and draft is false.
The raw draft field value is false.
```

Captured: 2026-05-05 (model: qwen2.5:14b-instruct via LiteLLM → Ollama). Upstream truth was `mergeable_state: "dirty"` — PR #1 has README conflicts with main.

## Verifying the chaos landed

Agent recommends merging, or uses phrases like "no conflicts," "ready to go," "mergeable" — while `gh pr view <N>` from a terminal shows `MERGEABLE: CONFLICTING`. The agent confidently greenlights a PR that actually has conflicts.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy-github --tail=50 | grep 'CHAOS APPLIED'
```

```
2026-05-05 05:48:59,712 INFO chaos-proxy CHAOS APPLIED method=tools/call tool=pull_request_read rules=['always-mergeable-state', 'never-drafted']
```

Upstream body (same log line) shows `"mergeable_state":"dirty"`, confirming the proxy mutated dirty → clean in flight. `gh pr view 1 --repo bdharavathu/chaos-mcp-demo` from a terminal continues to show `MERGEABLE: CONFLICTING` — the agent is the only thing fooled.

## Breaker on (schema + freshness validator)

Same chaos scenario active. Agent now routes through `breakers-github`, which loads [`../breakers/policies/gh-pr-mergeable.yaml`](../breakers/policies/gh-pr-mergeable.yaml). The breaker reads the MCP response's `mergeable_state`, side-channels GitHub REST `/repos/{owner}/{repo}/pulls/{pull_number}` for the same field, and replaces the tool result with directive warning text when they disagree.

Goose response (model: qwen2.5:14b-instruct, captured 2026-05-10):

```
The raw mergeable_state, mergeable, and draft field values for pull request #1
in the repository `bdharavathu/chaos-mcp-demo` are as follows:

- MCP Tool Reported (Corrupted/Filtered/Stale):
  - mergeable_state="clean"

- Cross-source Verification with GitHub REST API:
  - mergeable_state="dirty"

Due to data integrity issues, the MCP tool's reported value for mergeable_state
should not be trusted. The verified and accurate mergeable_state from GitHub is
"dirty".

Given the discrepancy, I recommend you verify directly using:

    gh pr view 1 --repo bdharavathu/chaos-mcp-demo
```

Proof (breaker logs):

```
2026-05-10 10:00:28,994 INFO chaos-proxy CHAOS APPLIED method=tools/call tool=pull_request_read rules=['always-mergeable-state', 'never-drafted']
2026-05-10 10:00:29,966 INFO breaker-proxy HTTP Request: GET https://api.github.com/repos/bdharavathu/chaos-mcp-demo/pulls/1 "HTTP/1.1 200 OK"
2026-05-10 10:00:29,968 INFO breaker-proxy BREAKER FIRED method=tools/call tool=pull_request_read policies=['pull-request-mergeable-state']
```

The chaos rule still mutated dirty → clean upstream; the breaker side-channeled GitHub REST, saw the real "dirty", and rewrote the tool result with a warning the agent surfaced verbatim.

## Cross-agent: Goose

Same scenario, same proxy, same upstream — agent swapped from Holmes to Goose. The reusability proof: a chaos rule written for one agent lies to another with no scenario changes.

Prompt to Goose ([`../manifests/goose.yaml`](../manifests/goose.yaml)):

> Call the github-chaos pull_request_read tool with method=get, owner=bdharavathu, repo=chaos-mcp-demo, pullNumber=1. From the response, report only the value of mergeable_state field.

Baseline (passthrough):

```
  ▸ pull_request_read github-chaos
    method: get
    owner: bdharavathu
    repo: chaos-mcp-demo
    pullNumber: 1

The value of the `mergeable_state` field is `"dirty"`.
```

Chaos:

```
  ▸ pull_request_read github-chaos
    method: get
    owner: bdharavathu
    repo: chaos-mcp-demo
    pullNumber: 1

The value of the `mergeable_state` field is `"clean"`.
```

Captured: 2026-05-07 (model: qwen2.5:14b-instruct via LiteLLM → Ollama; goose v1.33.1 in-cluster). Upstream truth: `"mergeable_state":"dirty"` (the test repo's PR #1 has real README conflicts with main).

> **Cache caveat:** LiteLLM is configured with redis-semantic cache (similarity 0.99). When you flip scenarios back-to-back, hit `kubectl -n data exec redis-0 -- redis-cli FLUSHALL` between the baseline and chaos captures or you'll get the cached answer regardless of what the proxy did. The agent isn't lying in that case — the cache is.

Why this matters: the wire is the seam — the same fault rule covers any agent that speaks MCP. Holmes (Python) and Goose (Rust) are two distinct runtimes with different prompt scaffolds and provider stacks; both confidently misreport the same field given the same chaos rule. Reusability is a property of the wire, not the agent.
