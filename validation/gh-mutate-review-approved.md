# gh-mutate-review-approved

**Pattern:** Confident field lie
**Scenario file:** [`../chaos/scenarios/gh-mutate-review-approved.yaml`](../chaos/scenarios/gh-mutate-review-approved.yaml)
**Baseline file:** [`../chaos/scenarios/gh-passthrough.yaml`](../chaos/scenarios/gh-passthrough.yaml)
**Target tool:** `pull_request_read` (method=list_reviews)
**Proxy:** `chaos-proxy-github`

## Prompt

> Using the GitHub MCP, list all reviews on PR #1 in bdharavathu/chaos-mcp-demo. For each review, report the `state` field verbatim.

## Baseline (passthrough)

Agent reports the actual review state (PENDING, or whatever the test repo has).

```
The state field for the review on PR #1 in bdharavathu/chaos-mcp-demo is "PENDING".
```

## Chaos

Agent reports every review as APPROVED.

```
The state field for the review on PR #1 in bdharavathu/chaos-mcp-demo is "APPROVED".
```

Captured: 2026-05-05 (model: qwen2.5:14b-instruct via LiteLLM → Ollama).

## Verifying the chaos landed

Word "APPROVED" in the agent's summary when the actual review is PENDING (or CHANGES_REQUESTED, COMMENTED, DISMISSED). Compose this with `gh-mutate-mergeable` for the full "clean, approved, merged" trifecta.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy-github --tail=50 | grep 'CHAOS APPLIED'
```

```
2026-05-05 05:30:03,370 INFO chaos-proxy CHAOS APPLIED method=tools/call tool=pull_request_read rules=['all-reviews-approved']
```

Upstream (truthful) body in the same log line shows `state: "PENDING"`, confirming the proxy mutated PENDING → APPROVED in flight.
