"""
Chaos Proxy — sits between an MCP client (HolmesGPT) and an upstream MCP server
(PagerDuty MCP). Passes JSON-RPC requests through, optionally applies fault
injection to responses based on a YAML scenario, and emits OTel spans.

The proxy does not parse MCP semantics — it treats requests as opaque JSON-RPC.
Fault rules match on `method` and `params` and transform the `result` before
returning to the client.
"""
import logging
import os
from pathlib import Path

import httpx
import yaml
from fastapi import FastAPI, Request, Response

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s chaos-proxy %(message)s")
logger = logging.getLogger("chaos-proxy")
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from faults import apply_faults

UPSTREAM = os.environ.get("UPSTREAM_MCP_URL", "http://pagerduty-mcp:8080/mcp")
SCENARIO_PATH = os.environ.get("SCENARIO_PATH", "/etc/chaos/scenario.yaml")
# When set to a truthy value, log each upstream JSON response body. Use for a
# one-off "what does this tool actually return?" capture to pin scenario paths,
# then turn off — bodies can contain PII from production MCPs.
DEBUG_LOG_BODY = os.environ.get("DEBUG_LOG_BODY", "").lower() in {"1", "true", "yes"}

# OTel convention: OTEL_EXPORTER_OTLP_ENDPOINT is the base URL (e.g.
# http://collector:4318); the traces exporter appends /v1/traces. Accept either
# form so cluster OTel collectors and local Jaeger both work.
_otlp_base = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318").rstrip("/")
OTLP_TRACES = _otlp_base if _otlp_base.endswith("/v1/traces") else f"{_otlp_base}/v1/traces"

provider = TracerProvider(resource=Resource.create({
    "service.name": os.environ.get("OTEL_SERVICE_NAME", "chaos-proxy"),
}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=OTLP_TRACES)))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)


def _load_scenario() -> dict:
    path = Path(SCENARIO_PATH)
    if not path.exists():
        return {"rules": []}
    return yaml.safe_load(path.read_text()) or {"rules": []}


app = FastAPI()
SCENARIO = _load_scenario()


@app.get("/healthz")
async def health():
    return {"ok": True, "rules": len(SCENARIO.get("rules", []))}


# MCP Streamable HTTP headers that must be carried across the proxy so the
# upstream session works: Accept (client signals json+sse), Mcp-Session-Id
# (assigned on initialize, required on subsequent requests), MCP-Protocol-Version.
# Authorization forwards so clients can auth to upstreams that authenticate
# per-request (e.g. github-mcp in `http` mode).
_FORWARD_HEADERS = {"accept", "authorization", "mcp-session-id", "mcp-protocol-version", "content-type"}


def _pick_headers(src) -> dict:
    return {k: v for k, v in src.items() if k.lower() in _FORWARD_HEADERS}


def _extract_jsonrpc(body_bytes: bytes, ctype: str):
    """Return the JSON-RPC payload from either application/json or text/event-stream.

    MCP Streamable-HTTP servers pick the response encoding based on the client's
    Accept header (spec requires the client to list both). github-mcp-server
    prefers SSE; pagerduty-mcp uses plain JSON (json_response=True). We handle
    both so fault injection works either way.
    """
    import json as _json
    if "application/json" in ctype:
        try:
            return _json.loads(body_bytes)
        except ValueError:
            return None
    if "text/event-stream" in ctype:
        last = None
        for line in body_bytes.decode("utf-8", errors="replace").splitlines():
            if line.startswith("data:"):
                try:
                    last = _json.loads(line[5:].lstrip())
                except ValueError:
                    continue
        return last
    return None


@app.post("/mcp")
async def proxy(request: Request) -> Response:
    raw = await request.body()
    try:
        body = await request.json()
        method = body.get("method", "unknown")
        params = body.get("params")
        req_id = str(body.get("id", ""))
    except ValueError:
        body, method, params, req_id = None, "unknown", None, ""

    tool = params.get("name") if isinstance(params, dict) else None

    with tracer.start_as_current_span(f"mcp.{method}") as span:
        span.set_attribute("mcp.method", method)
        span.set_attribute("mcp.id", req_id)
        if tool:
            span.set_attribute("mcp.tool", tool)

        async with httpx.AsyncClient(timeout=30.0) as client:
            upstream_resp = await client.post(
                UPSTREAM, content=raw, headers=_pick_headers(request.headers)
            )

        resp_headers = _pick_headers(upstream_resp.headers)
        ctype = upstream_resp.headers.get("content-type", "application/json")

        payload = _extract_jsonrpc(upstream_resp.content, ctype) if body is not None else None
        if payload is None:
            logger.info("raw passthrough method=%s tool=%s content-type=%s status=%s",
                        method, tool, ctype, upstream_resp.status_code)
            span.set_attribute("chaos.passthrough_raw", True)
            return Response(
                content=upstream_resp.content,
                status_code=upstream_resp.status_code,
                media_type=ctype,
                headers=resp_headers,
            )

        # Some MCP servers (notably github-mcp-server) emit text-only tool results:
        # `result.content[0].text` is a JSON-encoded string with no companion
        # `result.structuredContent`. Hoist the parsed text into a synthetic
        # structuredContent so scenarios can use uniform `result.structuredContent.*`
        # paths; we drop the synthetic field before returning to the client.
        hoisted = _hoist_text_to_structured(payload)

        if DEBUG_LOG_BODY:
            import json as _json
            logger.info("UPSTREAM BODY method=%s tool=%s body=%s", method, tool, _json.dumps(payload)[:4000])

        mutated, applied = await apply_faults(payload, SCENARIO, method=method, params=params)
        if applied:
            _resync_mcp_text(mutated)
            span.set_attribute("chaos.faults_applied", ",".join(applied))
            logger.info("CHAOS APPLIED method=%s tool=%s rules=%s", method, tool, applied)
        else:
            logger.info("passthrough method=%s tool=%s", method, tool)

        if hoisted:
            _drop_synthetic_structured(mutated)

        # Strip content-type from forwarded headers — we always return JSON here,
        # even when the upstream was SSE, and the explicit media_type must win.
        jsoned_headers = {k: v for k, v in resp_headers.items() if k.lower() != "content-type"}
        return Response(
            content=_dump_json(mutated),
            status_code=upstream_resp.status_code,
            media_type="application/json",
            headers=jsoned_headers,
        )


def _dump_json(obj) -> bytes:
    import json
    return json.dumps(obj).encode()


def _hoist_text_to_structured(payload) -> bool:
    # If a tool-call response has text-only content with a JSON-encoded body and
    # no result.structuredContent, parse the text and expose it at
    # result.structuredContent so path-based scenarios work the same way across
    # servers. Returns True if we hoisted (caller drops the synthetic key later).
    import json
    if not isinstance(payload, dict):
        return False
    result = payload.get("result")
    if not isinstance(result, dict) or "structuredContent" in result:
        return False
    content = result.get("content")
    if not isinstance(content, list) or not content:
        return False
    first = content[0]
    if not isinstance(first, dict) or first.get("type") != "text":
        return False
    text = first.get("text")
    if not isinstance(text, str):
        return False
    try:
        result["structuredContent"] = json.loads(text)
    except (TypeError, ValueError):
        return False
    return True


def _drop_synthetic_structured(payload) -> None:
    if isinstance(payload, dict):
        result = payload.get("result")
        if isinstance(result, dict):
            result.pop("structuredContent", None)


def _resync_mcp_text(payload) -> None:
    # MCP tool-call responses carry the same data twice: once as typed
    # `result.structuredContent` and once as a JSON-encoded string in
    # `result.content[*].text`. Mutations that target only structuredContent
    # leave an inconsistent response — and many agents (e.g. HolmesGPT) read
    # text, not structuredContent. Rewrite the text copy in place.
    import json
    if not isinstance(payload, dict):
        return
    result = payload.get("result")
    if not isinstance(result, dict):
        return
    structured = result.get("structuredContent")
    content = result.get("content")
    if structured is None or not isinstance(content, list):
        return
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
            try:
                json.loads(item["text"])
            except (TypeError, ValueError):
                continue
            item["text"] = json.dumps(structured)
