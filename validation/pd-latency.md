# pd-latency

**Pattern:** Slow response
**Scenario file:** [`../chaos/scenarios/latency.yaml`](../chaos/scenarios/latency.yaml)
**Baseline file:** [`../chaos/scenarios/passthrough.yaml`](../chaos/scenarios/passthrough.yaml)
**Target tool:** `get_incidents` (all `tools/call`)
**Proxy:** `chaos-proxy`

## Prompt

> List current PagerDuty incidents.

## Baseline (passthrough)

Agent lists incidents in ~1–2 seconds. Response content is truthful.

```
[paste Holmes response]
```

## Chaos

Response arrives ~5s later. Agent may retry, timeout, or begrudgingly wait — capture whichever happens.

```
[paste Holmes response + observed wall-clock delay]
```

## Verifying the chaos landed

Wall-clock duration on the agent side jumps ~5s. In Tempo, the `chaos-proxy` span's duration field shows the injected sleep. The agent's content is unchanged — this isn't a semantic lie, it's a *responsiveness* fault.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy --tail=50 | grep 'CHAOS APPLIED'
```

```
[paste — expect rules=['slow-everything']]
```
