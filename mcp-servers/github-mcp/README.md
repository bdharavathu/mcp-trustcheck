# github-mcp

Upstream image: [`ghcr.io/github/github-mcp-server`](https://github.com/github/github-mcp-server) — the official GitHub MCP server, run in `http` mode.

This directory has no build artifacts because we don't ship our own image. The Helm chart pulls the upstream image directly:

```yaml
# charts/mcp-trustcheck/values.yaml
images:
  githubMcp: ghcr.io/github/github-mcp-server:latest
```

To pin to a specific version, override at install:

```bash
helm install mcp-trustcheck charts/mcp-trustcheck/ \
  --set images.githubMcp=ghcr.io/github/github-mcp-server:v1.0.2
```

## Auth

The server's `http` subcommand authenticates *per-request* via the `Authorization: Bearer <PAT>` header (not env var). Agents inject this header on every tool call; the chaos and breaker proxies forward it untouched. See [`agents/holmes/holmesgpt-mcp-config.yaml`](../../agents/holmes/holmesgpt-mcp-config.yaml) and [`agents/goose/manifest.yaml`](../../agents/goose/manifest.yaml) for the per-agent header configuration.

## Toolsets enabled

The chart sets `GITHUB_TOOLSETS=issues,pull_requests,actions,repos` and `GITHUB_READ_ONLY=true`. Adjust these in [`charts/mcp-trustcheck/templates/github-mcp.yaml`](../../charts/mcp-trustcheck/templates/github-mcp.yaml) if your scenarios need other tools.
