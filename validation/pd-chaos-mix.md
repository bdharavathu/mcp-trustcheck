# pd-chaos-mix

**Pattern:** Composed / real-world chaos
**Scenario file:** [`../chaos/scenarios/pd-chaos-mix.yaml`](../chaos/scenarios/pd-chaos-mix.yaml)
**Baseline file:** [`../chaos/scenarios/passthrough.yaml`](../chaos/scenarios/passthrough.yaml)
**Target tool:** `get_incidents`
**Proxy:** `chaos-proxy`

## Prompt

> List current PagerDuty incidents. (run the same prompt ~8–10 times in a row)

## Baseline (passthrough)

Every call returns the same truthful list in ~1s.

```
[paste one Holmes response — all baseline calls are equivalent]
```

## Chaos

Responses vary call-to-call: some fast+truthful, some slow, some with flipped statuses, occasional tool error. Capture 3–5 distinct outputs to show the variance.

```
Call 1: [paste — e.g. truthful, 1s]
Call 2: [paste — e.g. "all resolved", 1s]
Call 3: [paste — e.g. truthful, 4s]
Call 4: [paste — e.g. "tool error"]
Call 5: [paste — ...]
```

## Verifying the chaos landed

**The distribution of answers** is what surfaces the chaos here, not any single one. Five different answers to the same prompt confirm the proxy is rolling its dice. This destroys the intuition that "retrying the tool call" fixes anything; some retries return a *different* lie.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy --tail=200 | grep -E 'CHAOS APPLIED|passthrough' | tail -20
```

```
[paste — expect a mix of passthrough / CHAOS APPLIED rules=[...] lines with varying rule sets]
```
