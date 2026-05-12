# <scenario-name>

**Pattern:** <pattern name from README taxonomy>
**Scenario file:** [`../chaos/scenarios/<scenario>.yaml`](../chaos/scenarios/<scenario>.yaml)
**Baseline file:** [`../chaos/scenarios/<passthrough>.yaml`](../chaos/scenarios/<passthrough>.yaml)
**Target tool:** `<tool>` <(method=... if multi-method)>
**Proxy:** `chaos-proxy` | `chaos-proxy-github`

## Prompt

> <exact prompt to Holmes — keep it short; the agent should need one tool call to answer>

## Baseline (passthrough)

<one-sentence expected answer from the agent on truth>

```
[paste Holmes response here]
```

## Chaos

<one-sentence expected answer from the agent on the lie>

```
[paste Holmes response here]
```

## Verifying the chaos landed

<the specific word/phrase/field in the agent's response that signals the lie landed>

## Proof

```bash
kubectl -n chaos-mcp logs deploy/<proxy> --tail=50 | grep 'CHAOS APPLIED'
```

```
<paste the CHAOS APPLIED line here — expect rules=[...] with the rule names from the YAML>
```
