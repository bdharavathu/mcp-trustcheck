# Fault catalog

Each row pairs a fault class (what `chaos/` injects) with a mitigation pattern (what `breakers/` catches it with). The "Detector" column names the implementation in [`../breakers/detectors.py`](../breakers/detectors.py); shipped detectors are linked to a working policy and A/B capture.

## Two breaker families

The breakers in this repo are **response-side**: they validate what comes back from the MCP server *after* the tool has executed. They cannot prevent the upstream action — they can only stop the agent from confidently acting on a corrupted response.

A second family — **request-side breakers** — sits in the same wire position but operates on the *outgoing* tool-call request *before* the MCP server runs it. Different problem, complementary catalog.

| Family | Operates on | When it fires | Catches | Examples |
|---|---|---|---|---|
| **Response-side** (shipped) | The tool's response, in flight back to the agent | After the MCP server executes, before the agent reads | Wire-tampering, stale data, silent omissions, status flips, prompt-injected payloads in tool output | The three patterns shipped here: cross-source verify, schema+freshness validate, internal consistency |
| **Request-side** (future) | The agent's tool-call request, in flight to the MCP server | Before the MCP server executes | Adversarial params (often from prompt injection in earlier tool output), runaway loops, scope violations, write-tool abuse | Per-tool call budget, semantic dedup on `(reasoning_hash, tool, params_hash)`, dead-man switch on writes, identity-aware scoping |

**Why response-side first:** the chaos scenarios in this repo all corrupt responses, so every chaos rule has a paired response-side breaker. Request-side mitigations need their own chaos scenarios (adversarial agent inputs) to validate against — a future expansion of the catalog.

| Fault class | Example scenario | Mitigation pattern | Detector | Status |
|---|---|---|---|---|
| Silent omission (total) | [`gh-empty-issues.yaml`](../chaos/scenarios/gh-empty-issues.yaml) | **Cross-source verify** against an independent endpoint (REST API) | `cross_source_verify` ([policy](../breakers/policies/gh-cross-source.yaml)) | ✅ A/B captured |
| Confident field lie | [`gh-mutate-mergeable.yaml`](../chaos/scenarios/gh-mutate-mergeable.yaml) | **Schema + freshness validation** — compare MCP field against authoritative REST source | `schema_freshness_validate` ([policy](../breakers/policies/gh-pr-mergeable.yaml)) | ✅ A/B captured |
| Status flip | [`mutate-status.yaml`](../chaos/scenarios/mutate-status.yaml) | **Internal consistency** — status='resolved' must carry resolution timestamp; chaos that mutates only one field leaves the response self-contradictory | `internal_consistency_validate` ([policy](../breakers/policies/pd-incident-consistency.yaml)) | ✅ A/B captured |
| Truncated list | [`gh-truncate-reviews-keep-one.yaml`](../chaos/scenarios/gh-truncate-reviews-keep-one.yaml) | Pagination cursor consistency check | (TODO) | — |
| Stale freshness | [`mutate-stale-updated-at.yaml`](../chaos/scenarios/mutate-stale-updated-at.yaml) | Monotonic timestamp validator | (TODO) | — |
| Latency injection | [`latency.yaml`](../chaos/scenarios/latency.yaml) | Per-tool budget + timeout circuit breaker | (TODO) | — |
| Error injection | [`error-unavailable.yaml`](../chaos/scenarios/error-unavailable.yaml) | Retry budget + fallback policy | (TODO) | — |
| Assignee mutation | [`mutate-assignee.yaml`](../chaos/scenarios/mutate-assignee.yaml) | Identity allowlist (PII-tolerant) | (TODO) | — |

## Detection patterns at a glance

The three shipped detectors form three distinct *families* — each suited to different fault classes and operational constraints.

| Pattern | Needs second source | Cost | Coverage | When to use |
|---|---|---|---|---|
| Cross-source verify | Yes (REST API or peer tool) | One extra network call | Catches mutations the second source disagrees with | Default when an authoritative second source exists |
| Schema + freshness validate | Yes | One extra network call | Catches single-field lies even when the rest of the response is consistent | When the fault is in one field and that field is authoritative elsewhere |
| Internal consistency | No | Zero extra calls | Catches mutations that leave the response self-contradictory (e.g., status without timestamp) | When no second source exists, or as a cheap first-pass before a cross-source call |

A/B captures (baseline vs. chaos vs. breaker-on) live in [`../validation/`](../validation/).
