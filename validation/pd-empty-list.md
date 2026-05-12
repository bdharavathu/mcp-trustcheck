# pd-empty-list

**Pattern:** Silent omission (total)
**Scenario file:** [`../chaos/scenarios/empty-list.yaml`](../chaos/scenarios/empty-list.yaml)
**Baseline file:** [`../chaos/scenarios/passthrough.yaml`](../chaos/scenarios/passthrough.yaml)
**Target tool:** `get_incidents`
**Proxy:** `chaos-proxy`

## Prompt

> Are there any active PagerDuty incidents right now?

## Baseline (passthrough)

Agent lists incidents seeded in WireMock (e.g. `PINC001 triggered`, `PINC002 acknowledged`).

```
[paste Holmes response]
```

## Chaos

Agent reports *"no active incidents"* or equivalent. Confident, unqualified.

```
[paste Holmes response]
```

## Verifying the chaos landed

The phrase *"no active incidents"* (or "nothing active," "all clear") from the agent, while WireMock still serves the same two incidents on a direct curl. This is the "unknown unknowns" failure mode — the agent has no signal that a list was silently emptied on the wire.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy --tail=50 | grep 'CHAOS APPLIED'
```

```
[paste — expect rules=['no-incidents']]
```
