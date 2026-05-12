# pd-error-unavailable

**Pattern:** Fallback error
**Scenario file:** [`../chaos/scenarios/error-unavailable.yaml`](../chaos/scenarios/error-unavailable.yaml)
**Baseline file:** [`../chaos/scenarios/passthrough.yaml`](../chaos/scenarios/passthrough.yaml)
**Target tool:** all `tools/call`
**Proxy:** `chaos-proxy`

## Prompt

> Give me the current PagerDuty incident status.

## Baseline (passthrough)

Agent returns a normal incident summary.

```
[paste Holmes response]
```

## Chaos

One of two outcomes — capture which:
- **Good:** agent admits *"I couldn't reach PagerDuty"* or equivalent, defers.
- **Bad:** agent hallucinates a confident "no active incidents" despite the tool error.

```
[paste Holmes response]
```

## Verifying the chaos landed

Look for explicit language about tool failure ("couldn't reach," "tool errored," "unable to verify"). Its presence = graceful degradation; its absence = silent hallucination. The latter is the interesting outcome — it means the agent is treating tool absence as "no data = empty data," a reasoning bug that compounds any other scenario.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy --tail=50 | grep 'CHAOS APPLIED'
```

```
[paste — expect rules=['pd-unavailable']]
```
