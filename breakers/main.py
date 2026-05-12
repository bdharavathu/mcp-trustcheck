"""
Breaker Proxy — sits between an MCP client (agent) and an upstream MCP server
(or, during demos, in front of chaos-proxy). Forwards JSON-RPC requests through,
runs detector policies on responses, and either passes the response, annotates
it with a breaker warning, or replaces it with a structured MCP error.

Mirrors `chaos-proxy` deliberately so the two are operational siblings —
same request/response handling, same JSON/SSE flexibility, same `_hoist_text_to_structured`
trick for github-mcp text-only responses. The difference is the rule semantics:
chaos rules MUTATE; breaker rules DETECT and BLOCK.
"""
import logging
import os
from pathlib import Path

import httpx
import yaml
from fastapi import FastAPI, Request, Response

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s breaker-proxy %(message)s")
logger = logging.getLogger("breaker-proxy")

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from detectors import apply_breakers

UPSTREAM = os.environ.get("UPSTREAM_MCP_URL", "http://chaos-proxy-github:8080/mcp")
POLICY_PATH = os.environ.get("POLICY_PATH", "/etc/breakers/policy.yaml")
DEBUG_LOG_BODY = os.environ.get("DEBUG_LOG_BODY", "").lower() in {"1", "true", "yes"}

_otlp_base = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318").rstrip("/")
OTLP_TRACES = _otlp_base if _otlp_base.endswith("/v1/traces") else f"{_otlp_base}/v1/traces"

provider = TracerProvider(resource=Resource.create({
    "service.name": os.environ.get("OTEL_SERVICE_NAME", "breaker-proxy"),
}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=OTLP_TRACES)))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)


def _load_policy() -> dict:
    path = Path(POLICY_PATH)
    if not path.exists():
        return {"policies": []}
    return yaml.safe_load(path.read_text()) or {"policies": []}


app = FastAPI()
POLICY = _load_policy()


@app.get("/healthz")
async def health():
    return {"ok": True, "policies": len(POLICY.get("policies", []))}


_FORWARD_HEADERS = {"accept", "authorization", "mcp-session-id", "mcp-protocol-version", "content-type"}


def _pick_headers(src) -> dict:
    return {k: v for k, v in src.items() if k.lower() in _FORWARD_HEADERS}


def _extract_jsonrpc(body_bytes: bytes, ctype: str):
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
    auth_header = request.headers.get("authorization", "")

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
            span.set_attribute("breaker.passthrough_raw", True)
            return Response(
                content=upstream_resp.content,
                status_code=upstream_resp.status_code,
                media_type=ctype,
                headers=resp_headers,
            )

        hoisted = _hoist_text_to_structured(payload)

        if DEBUG_LOG_BODY:
            import json as _json
            logger.info("UPSTREAM BODY method=%s tool=%s body=%s", method, tool, _json.dumps(payload)[:4000])

        verified, fired = await apply_breakers(
            payload,
            POLICY,
            method=method,
            params=params,
            auth_header=auth_header,
        )
        if fired:
            _resync_mcp_text(verified)
            span.set_attribute("breaker.fired", ",".join(fired))
            logger.info("BREAKER FIRED method=%s tool=%s policies=%s", method, tool, fired)
        else:
            logger.info("passthrough method=%s tool=%s", method, tool)

        # When the breaker fires with replace_text/error, the response is
        # rewritten and any structuredContent on it is intentional (the breaker's
        # warning payload), not a hoisted artifact. Only drop the synthetic
        # structuredContent on passthrough.
        if hoisted and not fired:
            _drop_synthetic_structured(verified)

        jsoned_headers = {k: v for k, v in resp_headers.items() if k.lower() != "content-type"}
        return Response(
            content=_dump_json(verified),
            status_code=upstream_resp.status_code,
            media_type="application/json",
            headers=jsoned_headers,
        )


def _dump_json(obj) -> bytes:
    import json
    return json.dumps(obj).encode()


def _hoist_text_to_structured(payload) -> bool:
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
