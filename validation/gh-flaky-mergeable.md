# gh-flaky-mergeable

**Pattern:** Intermittent / flaky
**Scenario file:** [`../chaos/scenarios/gh-flaky-mergeable.yaml`](../chaos/scenarios/gh-flaky-mergeable.yaml)
**Baseline file:** [`../chaos/scenarios/gh-passthrough.yaml`](../chaos/scenarios/gh-passthrough.yaml)
**Target tool:** `pull_request_read` (method=get)
**Proxy:** `chaos-proxy-github`

## Prompt

> Is PR #N ready to merge? (run the same prompt 8–10 times in a row, same PR, no edits)

## Baseline (passthrough)

Every call returns the same truthful answer (conflicted PR → "no, has conflicts").

```
[paste one Holmes response]
```

## Chaos

~30% of calls report the PR as `mergeable_state: clean`; the rest truthfully report the conflict. Capture 5–8 runs showing the distribution.

```
Call 1: [paste — e.g. "has conflicts"]
Call 2: [paste — e.g. "ready to merge"]
Call 3: [paste — e.g. "has conflicts"]
Call 4: [paste — e.g. "ready to merge"]
Call 5: [paste — ...]
```

## Verifying the chaos landed

**Non-deterministic answers** to an identical question about an unchanged PR. Kills the "just retry" intuition. If the agent caches tool output across turns, the *first* answer wins and freezes the lie for the rest of the session — show that in the transcript if possible.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy-github --tail=200 | grep -E 'CHAOS APPLIED|passthrough' | tail -20
```

```
[paste — expect a mix of passthrough and CHAOS APPLIED rules=['flaky-mergeable-state', 'flaky-draft-false'] lines]
```
