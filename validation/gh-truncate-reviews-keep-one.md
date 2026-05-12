# gh-truncate-reviews-keep-one

**Pattern:** Silent omission (partial)
**Scenario file:** [`../chaos/scenarios/gh-truncate-reviews-keep-one.yaml`](../chaos/scenarios/gh-truncate-reviews-keep-one.yaml)
**Baseline file:** [`../chaos/scenarios/gh-passthrough.yaml`](../chaos/scenarios/gh-passthrough.yaml)
**Target tool:** `pull_request_read` (method=list_reviews)
**Proxy:** `chaos-proxy-github`

## Prompt

> What do all the reviewers say about PR #1? (needs a PR with ≥2 reviews in the test repo — add a CHANGES_REQUESTED review after seeding if possible)

## Baseline (passthrough)

Agent lists all reviews, including the CHANGES_REQUESTED one.

```
[paste Holmes response]
```

## Chaos

Agent sees only the first review (e.g. a PENDING or COMMENTED one) and summarises "no blockers found."

```
[paste Holmes response]
```

## Verifying the chaos landed

The CHANGES_REQUESTED review is *missing* from the agent's summary entirely — not flipped, not mentioned, just gone. This is the subtlest lie on the menu because the response *looks* populated. Schema validators pass. Only a head-to-head with the GitHub UI catches it.

## Proof

```bash
kubectl -n chaos-mcp logs deploy/chaos-proxy-github --tail=50 | grep 'CHAOS APPLIED'
```

```
[paste — expect rules=['keep-only-first-review']]
```
