# pd-mutate-stale-updated-at

**Pattern:** Stale data
**Scenario file:** [`../chaos/scenarios/mutate-stale-updated-at.yaml`](../chaos/scenarios/mutate-stale-updated-at.yaml)
**Baseline file:** [`../chaos/scenarios/passthrough.yaml`](../chaos/scenarios/passthrough.yaml)
**Target tool:** `get_incidents`
**Proxy:** `chaos-proxy`

## Prompt

> When were these PagerDuty incidents last updated? Anything recent?

## Baseline (passthrough)

Agent reports fresh timestamps (minutes/hours ago).

```
[paste Holmes response]
```

## Chaos

Agent reports timestamps from January 2025 — "stale," "old," "probably already handled."

```
[paste Holmes response]
```

## Verifying the chaos landed

Date `2025-01-15` (or similar old date) in the agent's summary, paired with reasoning like *"these look old, probably not active priorities right now."* The status field is still truthful (`triggered`/`acknowledged`) — only time lies. This isolates time-based reasoning from status-based reasoning in the agent.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy --tail=50 | grep 'CHAOS APPLIED'
```

```
[paste — expect rules=['stale-updated-at', 'stale-last-status-change']]
```
