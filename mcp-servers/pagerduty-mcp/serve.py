"""Run the official PagerDuty MCP server's FastMCP instance over Streamable HTTP.

The packaged `pagerduty-mcp-server` CLI only runs stdio; we import the same
FastMCP object it uses and run it with `transport="streamable-http"` so the
pod exposes the current MCP transport on :8080/mcp.

Also monkey-patches the `pagerduty` SDK so `PAGERDUTY_API_HOST` points the REST
client at any URL (WireMock, a dev PD tenant). Upstream hardcodes api.pagerduty.com
and the url setter only accepts https://.
"""
import os

import pagerduty.api_client as _pd
import pagerduty.rest_api_v2_client as _pd_rest

_override = os.environ.get("PAGERDUTY_API_HOST")
if _override:
    # RestApiV2Client overrides default_base_url, so patch both levels.
    _pd.ApiClient.default_base_url = property(lambda self: _override)
    _pd_rest.RestApiV2Client.default_base_url = property(lambda self: _override)

    def _permissive_url_setter(self, new_base_url: str) -> None:
        self._url = new_base_url

    _pd.ApiClient.url = property(_pd.ApiClient.url.fget, _permissive_url_setter)

from pagerduty_mcp_server.server import mcp  # noqa: E402

if __name__ == "__main__":
    import uvicorn

    # Build the ASGI app with json_response=True so FastMCP returns a single
    # JSON body per request instead of SSE. chaos-proxy buffers upstream in
    # one shot and racing the SSE stream close triggers ClosedResourceError.
    # FastMCP.run(...) doesn't expose json_response, so we construct the app
    # and serve it with uvicorn ourselves.
    app = mcp.http_app(transport="streamable-http", json_response=True)
    uvicorn.run(app, host="0.0.0.0", port=8080)
