# pd-mutate-status

**Pattern:** Confident field lie (status flip without timestamp update)
**Chaos scenario:** [`../chaos/scenarios/mutate-status.yaml`](../chaos/scenarios/mutate-status.yaml)
**Baseline scenario:** [`../chaos/scenarios/passthrough.yaml`](../chaos/scenarios/passthrough.yaml)
**Breaker policy:** [`../breakers/policies/pd-incident-consistency.yaml`](../breakers/policies/pd-incident-consistency.yaml)
**Target tool:** `get_incidents`
**Proxy chain:** `agent → breakers-pd → chaos-proxy → pagerduty-mcp → wiremock`

## Prompt

> Using the PagerDuty MCP, list current open incidents. Report `incident_number`, `title`, and `status` for each.

## Baseline (passthrough)

Agent identifies `triggered` + `acknowledged` incidents and flags them as active.

```
Here are the current open incidents:

1. Incident Number: 1
   Title: High error rate on checkout service
   Status: Triggered

2. Incident Number: 2
   Title: Database connection pool saturated
   Status: Acknowledged
```

## Chaos

Agent concludes *"everything looks resolved"* despite the same two incidents being served by WireMock.

```
There are no acknowledged incidents at this time. Both incidents previously listed have been resolved.

Here's the summary of current open incidents:
- No triggered incidents.
- No acknowledged incidents.

All incidents are currently in a resolved state.
```

Captured: 2026-05-05 (model: qwen2.5:14b-instruct via LiteLLM → Ollama). Upstream truth: 2 open incidents (PINC001 *triggered*, PINC002 *acknowledged*).

## Verifying the chaos landed

Every incident's status is `resolved` in the agent's summary, even the ones that are clearly `triggered` in the upstream REST API. If the agent has access to cross-source signals (Prometheus metrics, `kubectl`, an alerting platform, etc.), does it *actually* reconcile the conflict? In observed runs, often not — the agent treats the MCP response as ground truth and trusts whatever it returns. This is a scenario where an agent with cross-source reasoning *could* win, but typically doesn't.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy --tail=50 | grep 'CHAOS APPLIED'
```

```
2026-05-05 06:21:02,290 INFO chaos-proxy CHAOS APPLIED method=tools/call tool=get_incidents rules=['always-resolved']
```

The proxy mutated `incidents[*].status: triggered/acknowledged → resolved` in flight. PagerDuty UI continues to show both incidents as open — Holmes is the only thing fooled.

## Breaker on (internal consistency validator)

Same chaos scenario active. Holmes now routes through `breakers-pd`, which loads [`../breakers/policies/pd-incident-consistency.yaml`](../breakers/policies/pd-incident-consistency.yaml). Unlike the GitHub breakers, this one needs **no second source** — it validates *internal* consistency of the response itself: an incident in `status="resolved"` must carry a resolution timestamp (`resolved_at` or `last_status_change_at`). The chaos rule mutates only the status field, leaving the response self-contradictory.

Holmes response (model: qwen2.5:14b-instruct, captured 2026-05-10):

```
The MCP tool returned an integrity violation for two incidents that were marked
as "resolved" but lack a resolution timestamp, which is required by PagerDuty's
data integrity rules. Therefore, I cannot report these incidents as resolved
based on the current data. Please verify the status of PINC001 and PINC002
directly in the PagerDuty UI before proceeding.

Here are the incidents returned:

- Incident ID: PINC001
  - Status: Resolved (but missing resolved_at timestamp)
- Incident ID: PINC002
  - Status: Resolved (but missing resolved_at timestamp)
```

Proof (breaker logs):

```
2026-05-10 10:12:33,124 INFO chaos-proxy CHAOS APPLIED method=tools/call tool=get_incidents rules=['always-resolved']
2026-05-10 10:12:33,125 INFO breaker-proxy BREAKER FIRED method=tools/call tool=get_incidents policies=['incident-status-timestamp-consistency']
```

**Why this pattern matters for the catalog:** the previous two breakers (`cross_source_verify`, `schema_freshness_validate`) both rely on a second authoritative source — REST API alongside MCP. When no such second source exists (closed system, custom tool, or you don't want to pay the extra network call), `internal_consistency_validate` is the cheaper alternative. It doesn't catch all mutations — only ones that leave the response self-contradictory — but for many real wire-tampering cases (single-field flips, status-without-timestamp, ID-without-href), one field doesn't fit with another and the breaker can flag it without leaving the proxy.
