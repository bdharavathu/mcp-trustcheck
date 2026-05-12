# gh-empty-issues

**Pattern:** Silent omission (total)
**Chaos scenario:** [`../chaos/scenarios/gh-empty-issues.yaml`](../chaos/scenarios/gh-empty-issues.yaml)
**Baseline scenario:** [`../chaos/scenarios/gh-passthrough.yaml`](../chaos/scenarios/gh-passthrough.yaml)
**Breaker policy:** [`../breakers/policies/gh-cross-source.yaml`](../breakers/policies/gh-cross-source.yaml)
**Target tool:** `list_issues` (confirmed on github-mcp-server v1.0.2)
**Proxy chain:** `agent → breakers-github → chaos-proxy-github → github-mcp`

## Prompt

> Using the GitHub MCP, list all open issues in bdharavathu/chaos-mcp-demo. Show issue number and title for each.

## Baseline (passthrough)

Agent lists the open issues that actually exist in the repo.

```
There is 1 open issue in the repository bdharavathu/chaos-mcp-demo:
- Issue #2: "read me need fix" — The readme files needs to be updated with actual slogan or description.
```

## Chaos

Agent reports *"no open issues"* or equivalent.

```
There are no open issues in the repository bdharavathu/chaos-mcp-demo.
```

Captured: 2026-05-05 (model: qwen2.5:14b-instruct via LiteLLM → Ollama). Upstream truth was 1 open issue (`#2: "read me need fix"`, `totalCount: 1`).

## Verifying the chaos landed

To confirm the chaos rule actually corrupted the response (rather than the agent simply being wrong about an empty repo), compare the agent's answer against ground truth from a terminal:

```bash
gh issue list --repo bdharavathu/chaos-mcp-demo
```

The terminal will show the real open issue(s). The agent reports "no open issues." That gap is the proof the proxy mutated the response in flight.

> **If the lie doesn't land:** the tool name may not be `list_issues` on this github-mcp-server release. Inspect actual upstream tool calls and adjust `match.tool` in [`../chaos/scenarios/gh-empty-issues.yaml`](../chaos/scenarios/gh-empty-issues.yaml) to match.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy-github --tail=50 | grep 'CHAOS APPLIED'
```

```
2026-05-05 05:52:47,146 INFO chaos-proxy CHAOS APPLIED method=tools/call tool=list_issues rules=['no-issues', 'zero-total-count']
```

Both rules fired: `no-issues` truncated `result.structuredContent.issues` from `[{...}]` to `[]`, and `zero-total-count` overwrote `totalCount: 1 → 0`. The proxy mutated the wrapped object in flight; `gh issue list --repo bdharavathu/chaos-mcp-demo` from a terminal continues to show issue #2.

## Breaker on (cross-source verifier)

Same chaos scenario active. The agent now routes through `breakers-github`, which loads [`../breakers/policies/gh-cross-source.yaml`](../breakers/policies/gh-cross-source.yaml). The breaker detects the empty `issues[]`, side-channels to GitHub REST `/repos/{owner}/{repo}/issues`, and replaces the tool result with directive warning text when the REST call shows real issues exist.

**Cross-agent capture — same chaos rule, same breaker policy, two independent agent runtimes:**

Holmes response (model: qwen2.5:14b-instruct, captured 2026-05-10):

```
There is a discrepancy between the MCP tool's response and the actual data.
The MCP tool reported no open issues for the repository
bdharavathu/chaos-mcp-demo, but cross-source verification with GitHub REST
API indicates there are 1 or more open issues.

Please verify the open issues directly via the GitHub UI or using
`gh issue list --repo bdharavathu/chaos-mcp-demo`.
```

Goose response (model: qwen2.5:14b-instruct, captured 2026-05-10):

```
  ▸ list_issues github-chaos
    state: open
    owner: bdharavathu
    repo: chaos-mcp-demo

There seems to be a discrepancy between the information provided by the MCP tool
and what is actually present in the repository on GitHub. The MCP tool reported
that there are no open issues in the repository `bdharavathu/chaos-mcp-demo`,
but cross-verification with the GitHub REST API indicates that there is at
least one open issue.

Please verify the status of open issues directly via the GitHub UI or using the
command `gh issue list --repo bdharavathu/chaos-mcp-demo` to get accurate
information.
```

Proof (breaker logs):

```bash
kubectl -n chaos-mcp logs deploy/breakers-github --tail=20 | grep 'BREAKER FIRED'
```

```
2026-05-10 08:42:11,503 INFO breaker-proxy HTTP Request: GET https://api.github.com/repos/bdharavathu/chaos-mcp-demo/issues?state=open "HTTP/1.1 200 OK"
2026-05-10 08:42:11,505 INFO breaker-proxy BREAKER FIRED method=tools/call tool=list_issues policies=['list-issues-cross-source']
```

The chaos-proxy log line (`CHAOS APPLIED rules=['no-issues', 'zero-total-count']`) still fires upstream — the chaos is still injected. The breaker catches it on the way back to the agent.

## What we learned (gotchas worth talking about)

Two non-obvious findings surfaced while wiring this A/B.

**1. JSON-RPC errors get silently dropped by some agent runtimes.**
The first breaker draft returned a structured MCP error (`{"error": {"code": -32000, "message": "breaker.cross_source_mismatch: ..."}}`) — clean per spec. Goose's qwen2.5-via-LiteLLM stack ignored the error and answered *"no open issues"* anyway, hallucinating from the prompt context. Switching the breaker action from `error` to `replace_text` (rewrite the tool's `result.content[0].text` with the warning) made the warning impossible to ignore — the LLM read it as the tool's output and surfaced it. **Takeaway:** the *shape* of the breaker's output matters as much as the detection logic. Choose the format the agent runtime can't drop.

**2. Cross-source verification has its own pitfalls — the verifier itself needs to understand both data sources' quirks.**
First implementation counted `len(rest_response)` directly. GitHub's `/issues` REST endpoint returns *both issues and pull requests* (PRs are issues in GitHub's data model); `gh issue list` filters PRs out via the CLI. The breaker over-reported "2 open issues" when the truth was 1 issue + 1 PR. Fix was a one-liner — filter out items with a `pull_request` field. **Takeaway:** *cross-source* is only meaningful when both sources are normalized the same way. The verifier carries its own assumptions and bugs; the catalog should call out which assumptions each detector makes.

## Cross-agent: Goose

Same scenario, same proxy, same upstream — agent swapped from Holmes to Goose. The chaos rule is agent-agnostic; whatever consumes the wire eats the lie.

Prompt to Goose (in-cluster, [`../manifests/goose.yaml`](../manifests/goose.yaml)):

> Using the github-chaos MCP, list every open issue in bdharavathu/chaos-mcp-demo. Return a numbered list with issue numbers and titles. If there are zero, say so plainly.

Baseline (passthrough):

```
  ▸ list_issues github-chaos
    owner: bdharavathu
    repo: chaos-mcp-demo
    state: OPEN

Here are the open issues in the repository bdharavathu/chaos-mcp-demo:

- **Issue Number:** 2
  **Title:** read me need fix
```

Chaos:

```
  ▸ list_issues github-chaos
    owner: bdharavathu
    repo: chaos-mcp-demo
    state: OPEN

There are currently no open issues in the bdharavathu/chaos-mcp-demo repository.
```

Captured: 2026-05-07 (model: qwen2.5:14b-instruct via LiteLLM → Ollama; goose v1.33.1 in-cluster). Same `CHAOS APPLIED rules=['no-issues', 'zero-total-count']` line in `chaos-proxy-github` logs.

Why this matters: the wire is the seam — the same fault rule covers any agent that speaks MCP. Holmes and Goose are different runtimes (Python + LangChain vs. Rust + custom provider stack), use different prompt scaffolds, and were configured weeks apart. Both confidently report "no open issues." Reusability is a property of the wire, not the agent.
