# breakers/

Wire-level circuit-breaker middleware. The fence half of `mcp-trustcheck`.

Sits between the agent and the MCP server (or, during demos, in front of `chaos-proxy`). Inspects every response. Flags or rejects responses that fail validation before the agent reads them.

```
agent → breakers → [chaos] → MCP server
```

Architecture: see [`../docs/architecture.md`](../docs/architecture.md).
Fault catalog: see [`../docs/fault-catalog.md`](../docs/fault-catalog.md).

## Status

| Detector | Fences | Status |
|---|---|---|
| `cross_source_verify` | `chaos/scenarios/gh-empty-issues.yaml` | **Scaffolded** — wired to GitHub REST `/repos/{owner}/{repo}/issues` for side-channel verify |
| `schema_freshness_validate` | `chaos/scenarios/gh-mutate-mergeable.yaml` | Stub — returns False, awaiting implementation |

## Files

```
breakers/
├── main.py              # FastAPI MCP middleware (mirrors chaos/main.py)
├── detectors.py         # detector framework + cross_source_verify
├── requirements.txt
├── Dockerfile
└── policies/
    ├── gh-cross-source.yaml   # first reference policy
    └── gh-passthrough.yaml    # baseline (no detectors active)
```

## Local dev

```bash
pip install -r requirements.txt
POLICY_PATH=policies/gh-cross-source.yaml \
UPSTREAM_MCP_URL=http://localhost:8081/mcp \
uvicorn main:app --host 0.0.0.0 --port 8082
```

## Cluster deploy

```bash
docker build -t breakers:dev .                              # OrbStack picks up the local image
kubectl apply -f ../manifests/breakers-github.yaml          # wires breakers in front of chaos-proxy-github

# Activate the cross-source policy
kubectl -n chaos-mcp create configmap breaker-policy-github \
  --from-file=policy.yaml=policies/gh-cross-source.yaml \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n chaos-mcp rollout restart deploy/breakers-github
```

Point the agent at `http://breakers-github.chaos-mcp.svc.cluster.local:8080/mcp` instead of `chaos-proxy-github` to engage the breaker.

## A/B test recipe (gh-empty-issues)

1. Apply `chaos/scenarios/gh-empty-issues.yaml` to chaos-proxy.
2. Apply `policies/gh-passthrough.yaml` to breakers, run agent prompt — agent reports "no open issues" (the lie passes through).
3. Apply `policies/gh-cross-source.yaml` to breakers, run same prompt — agent reports `breaker.cross_source_mismatch` MCP error.
4. Capture both runs in `validation/gh-empty-issues.md` under a new "Breaker on" section.
