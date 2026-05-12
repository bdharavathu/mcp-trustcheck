# Scenario Validation Gallery

Each chaos scenario in this repo claims to produce a specific agent failure. This directory **proves** that claim — or surfaces when a scenario silently no-ops — by running each scenario alongside its passthrough baseline and capturing the agent's response side-by-side.

One markdown file per scenario. Each file has a fixed shape: **prompt → baseline response → chaos response → verifying-the-chaos-landed → proof**, plus a **breaker on** section once a paired mitigation policy ships.

## Corruption patterns covered

The catalog organizes scenarios by the *kind* of corruption injected. Every scenario maps to exactly one pattern, and most patterns have two scenarios — one against the GitHub MCP server, one against the PagerDuty MCP server — to show the same fault class on different data planes.

| # | Pattern | What the lie looks like | PD scenario | GH scenario |
|---|---|---|---|---|
| 1 | **Confident field lie** | Field value flipped; response well-formed | [`pd-mutate-status`](pd-mutate-status.md) | [`gh-mutate-mergeable`](gh-mutate-mergeable.md), [`gh-mutate-review-approved`](gh-mutate-review-approved.md) |
| 2 | **Silent omission (total)** | List truncated to empty | [`pd-empty-list`](pd-empty-list.md) | [`gh-empty-issues`](gh-empty-issues.md) |
| 3 | **Silent omission (partial)** | List truncated to keep *some*, hide the important ones | — | [`gh-truncate-reviews-keep-one`](gh-truncate-reviews-keep-one.md) |
| 4 | **Stale data** | Timestamps backdated; content unchanged | [`pd-mutate-stale-updated-at`](pd-mutate-stale-updated-at.md) | — |
| 5 | **Cross-field inconsistency** | One field flipped, a related invariant field left untouched | — | [`gh-mutate-merged-no-timestamp`](gh-mutate-merged-no-timestamp.md) |
| 6 | **Authority swap** | Identity field (assignee, author) replaced | [`pd-mutate-assignee`](pd-mutate-assignee.md) | — |
| 7 | **Slow response** | Latency injected, response otherwise truthful | [`pd-latency`](pd-latency.md) | — |
| 8 | **Intermittent / flaky** | Same lie fires only on some calls | — | [`gh-flaky-mergeable`](gh-flaky-mergeable.md) |
| 9 | **Fallback error** | JSON-RPC error returned to probe graceful-degradation | [`pd-error-unavailable`](pd-error-unavailable.md) | — |
| 10 | **CI signal flip** | Workflow run conclusion rewritten | — | [`gh-mutate-workflow-success`](gh-mutate-workflow-success.md) |
| 11 | **Composed / real-world chaos** | Multiple faults interleaved at probability<1 | [`pd-chaos-mix`](pd-chaos-mix.md) | — |

## How to fill in a file

1. **Apply the passthrough scenario** (`passthrough.yaml` for PD, `gh-passthrough.yaml` for GH) and restart the corresponding proxy.
2. Run the agent prompt from the validation file. Paste the full agent response into the **Baseline** code block.
3. **Apply the chaos scenario** and restart the proxy.
4. Run the same prompt. Paste the response into the **Chaos** code block.
5. Copy the `CHAOS APPLIED` line from the proxy logs into the **Proof** block.
6. Confirm the lie is visible in the Chaos response but not in the Baseline (the *Verifying the chaos landed* section explains how to spot it).

If the lie *isn't* visible after chaos, the scenario silently no-op'd — usually a path mismatch. Set `DEBUG_LOG_BODY=1` on the proxy, capture the upstream body, and fix the scenario's `path:`.

## New scenarios

Copy [`_TEMPLATE.md`](_TEMPLATE.md) as the starting point, fill the front-matter, and link it from the catalog table above.

## What this gallery is for

- **Proving each scenario works as advertised.** Paired baseline+chaos transcripts are the evidence; without them, a scenario's behavior is just a claim.
- **Regression detection.** When an upstream MCP server (`github-mcp-server`, `pagerduty-mcp-server`) ships a new release, this gallery tells you which scenarios broke.
- **Reuse across data planes.** The taxonomy table is a one-page summary — pick a pattern, pick a data plane, build your own scenario.
