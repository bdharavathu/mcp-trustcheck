# mcp-trustcheck

> Trust-check the MCP wire. Inject what your agent will believe; circuit-break the lies.

`mcp-trustcheck` is a wire-level reliability stack for MCP-driven agents. It ships two halves of the same idea:

- **`chaos/`** — a proxy that injects semantic faults at the MCP wire (silent omission, confident field lies, freshness drift, truncated lists, prompt-injected payloads). Tampers with the *response* between the MCP server and the agent.
- **`breakers/`** — a paired middleware that detects those same fault classes and rewrites the tool result with a directive warning, so the agent's next reasoning step surfaces the discrepancy to the user instead of silently believing the lie. Operates on the response after the MCP server has executed; does not prevent the upstream tool from running.

The premise: agents don't validate the wire. A "merge is clean" response or an empty issue list looks reasonable to the agent regardless of whether it's true. `mcp-trustcheck` lets you stress-test what your agent will believe, then ship the breakers that catch the lies.

## What this is for

- Pre-production reliability testing for agents that call MCP servers
- A paired catalog of fault classes and the mitigation patterns that catch each
- Reference implementations of both halves, deployable as Kubernetes infrastructure via Helm

## Repo layout

```
mcp-trustcheck/
├── chaos/                       # break mode — fault injection proxy
│   ├── main.py / faults.py      # FastAPI MCP middleware
│   └── scenarios/               # declarative YAML fault rules
├── breakers/                    # fence mode — circuit-breaker middleware
│   ├── main.py / detectors.py   # FastAPI MCP middleware
│   └── policies/                # declarative YAML mitigation rules
├── mcp-servers/
│   └── pagerduty-mcp/           # custom PD MCP server (FastMCP over Streamable HTTP)
├── agents/
│   ├── goose/Dockerfile         # Goose container build context
│   └── holmes/                  # HolmesGPT helm-values + MCP config
├── charts/mcp-trustcheck/       # umbrella Helm chart — deploys everything
├── validation/                  # A/B captures: baseline / chaos / breaker-on
├── runbooks/                    # operational scripts (kind-config, scenario flips, prompts)
└── docs/                        # architecture, fault catalog, contributing
```

## 5-minute reproduce

Prereqs:
- Kubernetes cluster (OrbStack / kind / minikube), `kubectl`, `helm`, `docker`
- A fine-grained GitHub PAT with read-only access to a test repo
- A LiteLLM proxy reachable from the cluster (the agents call it for inference) with at least one model registered as `ai-primary` — point it at Ollama on the host, OpenAI, Anthropic, or any backend you have

Optional:
- OpenTelemetry collector + Tempo + Grafana — chaos and breaker proxies emit OTel spans; without an endpoint they log warnings but functionality is unaffected
- Phoenix — LLM-call tracing for agent reasoning
- Redis + Postgres — LiteLLM cache and state persistence

The trustcheck stack and the agents are deployed separately by design — agents are interchangeable consumers of the wire, not part of the stack.

```bash
# 1. Build the locally-developed images
docker build -t chaos-proxy:dev mcp-trustcheck/chaos/
docker build -t breakers:dev mcp-trustcheck/breakers/
docker build -t pagerduty-mcp:dev mcp-trustcheck/mcp-servers/pagerduty-mcp/

# 2. Install the trustcheck stack (chaos + breakers + MCP servers + wiremock)
export GITHUB_PAT=github_pat_xxx
kubectl create ns chaos-mcp
helm install mcp-trustcheck mcp-trustcheck/charts/mcp-trustcheck/ \
  --namespace chaos-mcp \
  --set githubPat=$GITHUB_PAT

# 3. Install at least one agent (pick one or both)

# Goose
docker build -t goose:local mcp-trustcheck/agents/goose/
envsubst < mcp-trustcheck/agents/goose/manifest.yaml | kubectl -n chaos-mcp apply -f -

# Holmes (uses upstream robusta/holmes chart)
helm repo add robusta https://robusta-charts.storage.googleapis.com && helm repo update
helm install holmes robusta/holmes \
  --namespace chaos-mcp \
  -f mcp-trustcheck/agents/holmes/holmes-values.yaml

# 4. Activate a chaos scenario and a paired breaker policy
kubectl -n chaos-mcp create configmap chaos-scenario-github \
  --from-file=scenario.yaml=mcp-trustcheck/chaos/scenarios/gh-empty-issues.yaml \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n chaos-mcp create configmap breaker-policy-github \
  --from-file=policy.yaml=mcp-trustcheck/breakers/policies/gh-cross-source.yaml \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n chaos-mcp rollout restart deploy/chaos-proxy-github deploy/breakers-github

# 5. Run a prompt and watch the breaker catch the lie
bash mcp-trustcheck/runbooks/run-goose-prompt.sh \
  "List every open issue in <owner>/<repo>. Show issue number and title for each."

kubectl -n chaos-mcp logs deploy/chaos-proxy-github | grep 'CHAOS APPLIED'
kubectl -n chaos-mcp logs deploy/breakers-github   | grep 'BREAKER FIRED'
```

The agent will surface a discrepancy warning instead of silently believing the empty list. Without the breaker (skip step 4's policy line), the agent would confidently report "no open issues."

## Status

| Component | State |
|---|---|
| `chaos/` proxy | Stable — 16 fault scenarios shipped |
| `breakers/` proxy | Stable — three detector patterns shipped (`cross_source_verify`, `schema_freshness_validate`, `internal_consistency_validate`) |
| Helm chart | Stable — 7 deployments + supporting ConfigMaps/Secrets |
| Request-side breaker family | Not yet implemented (see [docs/fault-catalog.md](docs/fault-catalog.md)) |

## License

Apache 2.0 — see [LICENSE](LICENSE).
