# pagerduty-mcp

Custom wrapper around the official [`pagerduty-mcp-server`](https://github.com/PagerDuty/pagerduty-mcp-server) (Python). The upstream package only exposes a stdio transport; this wrapper exposes the same MCP server over **Streamable HTTP** so it can sit behind the chaos and breaker proxies on the wire.

Image tag: `pagerduty-mcp:dev` (built locally; the Helm chart references this tag).

## What `serve.py` does

1. Imports the upstream `pagerduty_mcp_server.server.mcp` FastMCP instance.
2. Constructs an ASGI app via `mcp.http_app(transport="streamable-http", json_response=True)` so responses come back as a single JSON body (not SSE — the chaos-proxy buffers upstream in one shot, and racing the SSE close triggers `ClosedResourceError`).
3. Serves it on `:8080/mcp` via uvicorn.
4. Monkey-patches the `pagerduty` SDK so `PAGERDUTY_API_HOST` can redirect REST calls to anywhere — WireMock for local testing, a real PD tenant in production. Upstream hardcodes `api.pagerduty.com` and the URL setter only accepts `https://`.

## Build

```bash
docker build -t pagerduty-mcp:dev mcp-trustcheck/mcp-servers/pagerduty-mcp/
```

## Configuration

Two env vars (set by the Helm chart, see [`charts/mcp-trustcheck/templates/pagerduty-mcp.yaml`](../../charts/mcp-trustcheck/templates/pagerduty-mcp.yaml)):

| Variable | Purpose |
|---|---|
| `PAGERDUTY_API_TOKEN` | Required by `pagerduty-mcp-server`. Any non-empty value works against WireMock; use a real token against a real PD tenant. |
| `PAGERDUTY_API_HOST` | Redirects the SDK's REST calls. Defaults to the in-cluster WireMock service; remove it (or set to `https://api.pagerduty.com`) to hit real PagerDuty. |

## Why we wrap instead of using the upstream image

There is no upstream HTTP-mode container image at the time of writing — the project ships a Python package that runs `pagerduty-mcp-server` over stdio. Our wrapper is a ~30-line `serve.py` that exposes the same FastMCP instance over the MCP Streamable HTTP transport that the chaos and breaker proxies expect.

If/when the upstream project ships an HTTP-mode image, this wrapper can be deleted in favor of pulling that image directly (the same way [`mcp-servers/github-mcp/`](../github-mcp/) does for the official GitHub MCP server).
