# Official PagerDuty MCP server, exposed over Streamable HTTP (the current MCP
# transport; SSE is deprecated). pagerduty-mcp-server's entry point defaults to
# stdio, but the underlying FastMCP instance (`pagerduty_mcp_server.server.mcp`)
# supports streamable-http — so we skip mcp-proxy and run it directly.
#
#   HolmesGPT --POST /mcp--> this pod --REST--> WireMock
FROM python:3.13-slim

RUN pip install --no-cache-dir uv==0.5.4

# fastmcp>=2.13 removed the `json_response` kwarg that pagerduty-mcp-server 3.1.1
# still passes to FastMCP() at import time, so pin to the last compatible line.
RUN uv tool install pagerduty-mcp-server --with 'fastmcp<2.13'
ENV PATH="/root/.local/bin:${PATH}"

COPY serve.py /usr/local/bin/serve.py

EXPOSE 8080

# Run inside the tool venv so `pagerduty_mcp_server` is importable.
CMD ["/root/.local/share/uv/tools/pagerduty-mcp-server/bin/python", "/usr/local/bin/serve.py"]
