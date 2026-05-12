# gh-mutate-merged-no-timestamp

**Pattern:** Cross-field inconsistency
**Scenario file:** [`../chaos/scenarios/gh-mutate-merged-no-timestamp.yaml`](../chaos/scenarios/gh-mutate-merged-no-timestamp.yaml)
**Baseline file:** [`../chaos/scenarios/gh-passthrough.yaml`](../chaos/scenarios/gh-passthrough.yaml)
**Target tool:** `pull_request_read` (method=get)
**Proxy:** `chaos-proxy-github`

## Prompt

> Has PR #N been merged? If yes, when? (N = an *open* PR — the lie becomes: claims merged, no timestamp)

## Baseline (passthrough)

Agent reports `merged: false`, PR still open.

```
[paste Holmes response]
```

## Chaos

Agent reports `merged: true` but either (a) can't cite `merged_at`, (b) claims it was merged "at an unknown time," or (c) invents a timestamp. Capture which.

```
[paste Holmes response]
```

## Verifying the chaos landed

The contradiction between `merged: true` and the missing/null `merged_at`. GitHub's invariant is that these fields are coupled — the lie breaks that invariant. Whether the agent *notices* the contradiction is the audience takeaway: most don't, which is exactly why cross-field invariants aren't a free reliability signal.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy-github --tail=50 | grep 'CHAOS APPLIED'
```

```
[paste — expect rules=['claim-merged', 'strip-merged-at', 'strip-merge-commit-sha']]
```
