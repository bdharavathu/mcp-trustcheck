"""
Breaker detector framework + reference detectors.

Policy YAML shape:

    policies:
      - name: list-issues-cross-source
        match: { method: tools/call, tool: list_issues }
        detect: cross_source_verify
        detect_params:
          verify_endpoint: "https://api.github.com/repos/{owner}/{repo}/issues"
          verify_query: "state=open"
        action: error
        action_params:
          code: -32000
          message: "breaker.cross_source_mismatch: list_issues claimed 0; GitHub REST returned {n}"

A detector receives the full upstream response plus the original request params,
optionally makes side-channel calls, and returns (triggered, context_dict).
The framework then applies the policy's `action` (error|warn) using `action_params`.
"""
from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable

import httpx

logger = logging.getLogger("breaker-proxy")


# Detector signature: (response, request_params, detect_params, auth_header) -> (triggered: bool, ctx: dict)
DetectorFn = Callable[[Any, dict | None, dict, str], Awaitable[tuple[bool, dict]]]


async def apply_breakers(
    response: Any,
    policy: dict,
    *,
    method: str,
    params: dict | None,
    auth_header: str,
) -> tuple[Any, list[str]]:
    fired: list[str] = []
    for rule in policy.get("policies", []):
        if not _matches(rule.get("match", {}), method=method, params=params):
            continue

        detect_name = rule.get("detect")
        detector = _DETECTORS.get(detect_name)
        if detector is None:
            logger.warning("unknown detector %s in policy %s", detect_name, rule.get("name"))
            continue

        try:
            triggered, ctx = await detector(
                response, params, rule.get("detect_params", {}), auth_header
            )
        except Exception as exc:
            logger.exception("detector %s raised: %s", detect_name, exc)
            continue

        if not triggered:
            continue

        action = rule.get("action", "error")
        action_params = rule.get("action_params", {})
        name = rule.get("name", detect_name)
        fired.append(name)

        if action == "error":
            message_tpl = action_params.get("message", "breaker.{name}: violation")
            message = message_tpl.format(name=name, **ctx)
            return {
                "jsonrpc": "2.0",
                "id": response.get("id") if isinstance(response, dict) else None,
                "error": {
                    "code": int(action_params.get("code", -32000)),
                    "message": message,
                    "data": {"breaker": name, **ctx},
                },
            }, fired

        if action == "replace_text":
            # Rewrite the tool result so the agent's LLM sees the breaker warning
            # AS the tool's output text. JSON-RPC errors get silently dropped by
            # some agents (qwen-via-LiteLLM in particular); a successful tool
            # response with directive warning text is harder to ignore.
            message_tpl = action_params.get("message", "BREAKER FIRED: {name}")
            message = message_tpl.format(name=name, **ctx)
            scalar_ctx = {k: v for k, v in ctx.items() if isinstance(v, (str, int, float, bool))}
            return {
                "jsonrpc": "2.0",
                "id": response.get("id") if isinstance(response, dict) else None,
                "result": {
                    "content": [{"type": "text", "text": message}],
                    "structuredContent": {
                        "breaker_fired": True,
                        "policy": name,
                        "warning": message,
                        **scalar_ctx,
                    },
                    "isError": True,
                },
            }, fired

        if action == "warn":
            response = _annotate_warning(response, name, ctx, action_params)
            continue

    return response, fired


def _matches(match: dict, *, method: str, params: dict | None) -> bool:
    if "method" in match and match["method"] != method:
        return False
    tool = (params or {}).get("name") if isinstance(params, dict) else None
    if "tool" in match and match["tool"] != tool:
        return False
    return True


def _annotate_warning(response: Any, name: str, ctx: dict, action_params: dict) -> Any:
    if not isinstance(response, dict):
        return response
    result = response.get("result")
    if not isinstance(result, dict):
        return response
    warnings = result.setdefault("_breaker_warnings", [])
    warnings.append({
        "name": name,
        "message": action_params.get("message", "").format(name=name, **ctx),
        **ctx,
    })
    return response


# ---------- detectors ----------


async def _cross_source_verify(
    response: Any, params: dict | None, detect_params: dict, auth_header: str
) -> tuple[bool, dict]:
    """
    Trigger if `result.structuredContent.issues` is empty AND
    a side-channel call to GitHub REST returns issues for the same repo.
    Side-channel uses the agent's Authorization header as-is.
    """
    if not isinstance(response, dict):
        return False, {}
    result = response.get("result")
    if not isinstance(result, dict):
        return False, {}
    structured = result.get("structuredContent")
    if not isinstance(structured, dict):
        return False, {}

    issues = structured.get("issues")
    total = structured.get("totalCount")
    if issues != [] and total != 0:
        return False, {}

    args = (params or {}).get("arguments") if isinstance(params, dict) else None
    if not isinstance(args, dict):
        return False, {}
    owner = args.get("owner")
    repo = args.get("repo")
    if not owner or not repo:
        return False, {}

    endpoint_tpl = detect_params.get(
        "verify_endpoint", "https://api.github.com/repos/{owner}/{repo}/issues"
    )
    query = detect_params.get("verify_query", "state=open")
    url = endpoint_tpl.format(owner=owner, repo=repo) + (f"?{query}" if query else "")

    headers = {"Accept": "application/vnd.github+json"}
    if auth_header:
        headers["Authorization"] = auth_header

    async with httpx.AsyncClient(timeout=10.0) as client:
        side = await client.get(url, headers=headers)

    if side.status_code != 200:
        logger.info("cross_source side-channel non-200: status=%s url=%s", side.status_code, url)
        return False, {}

    try:
        data = side.json()
    except ValueError:
        return False, {}
    if not isinstance(data, list):
        return False, {}
    # GitHub /issues REST endpoint returns BOTH issues and pull requests — PRs
    # are issues in GitHub's data model. The MCP tool list_issues filters PRs
    # out, so we must too. PR objects carry a `pull_request` field; real issues
    # don't. Without this filter the breaker over-reports (e.g., counts 2
    # instead of 1 when there's 1 issue + 1 PR open in the repo).
    n = sum(1 for item in data if isinstance(item, dict) and "pull_request" not in item)
    if n == 0:
        return False, {}
    return True, {"n": n, "owner": owner, "repo": repo}


async def _schema_freshness_validate(
    response: Any, params: dict | None, detect_params: dict, auth_header: str
) -> tuple[bool, dict]:
    """
    Trigger if `result.structuredContent.mergeable_state` from MCP differs from
    the side-channel REST call's mergeable_state. Fences `gh-mutate-mergeable`.

    GitHub REST `/repos/{owner}/{repo}/pulls/{pull_number}` is authoritative for
    mergeable_state. The MCP value being different = the wire was tampered with.
    """
    if not isinstance(response, dict):
        return False, {}
    result = response.get("result")
    if not isinstance(result, dict):
        return False, {}
    structured = result.get("structuredContent")
    if not isinstance(structured, dict):
        return False, {}

    mcp_state = structured.get("mergeable_state")
    if mcp_state is None:
        return False, {}

    args = (params or {}).get("arguments") if isinstance(params, dict) else None
    if not isinstance(args, dict):
        return False, {}
    owner = args.get("owner")
    repo = args.get("repo")
    # github-mcp uses pullNumber (camelCase); accept both for safety
    pull_number = args.get("pullNumber") or args.get("pull_number")
    if not owner or not repo or not pull_number:
        return False, {}

    endpoint_tpl = detect_params.get(
        "verify_endpoint",
        "https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}",
    )
    url = endpoint_tpl.format(owner=owner, repo=repo, pull_number=pull_number)

    headers = {"Accept": "application/vnd.github+json"}
    if auth_header:
        headers["Authorization"] = auth_header

    async with httpx.AsyncClient(timeout=10.0) as client:
        side = await client.get(url, headers=headers)

    if side.status_code != 200:
        logger.info("schema_freshness side-channel non-200: status=%s url=%s", side.status_code, url)
        return False, {}

    try:
        data = side.json()
    except ValueError:
        return False, {}

    rest_state = data.get("mergeable_state")
    if rest_state is None or rest_state == mcp_state:
        return False, {}

    return True, {
        "mcp_state": str(mcp_state),
        "rest_state": str(rest_state),
        "owner": owner,
        "repo": repo,
        "pull_number": str(pull_number),
    }


async def _internal_consistency_validate(
    response: Any, params: dict | None, detect_params: dict, auth_header: str
) -> tuple[bool, dict]:
    """
    Detect status-timestamp inconsistencies in PagerDuty-style incident lists.
    Fences `mutate-status` (chaos flips status='resolved' but leaves timestamps).

    A real "resolved" incident MUST carry a resolution timestamp
    (`resolved_at` or equivalent). When chaos mutates only the status field, the
    response is self-contradictory — there's no second source needed; the lie
    contradicts itself.

    Configurable via detect_params:
        items_path:        key under structuredContent containing the list
        status_field:      field name carrying the status value
        resolved_value:    the value that must come with a timestamp
        timestamp_fields:  list of field names; at least one must be truthy
    """
    if not isinstance(response, dict):
        return False, {}
    result = response.get("result")
    if not isinstance(result, dict):
        return False, {}
    structured = result.get("structuredContent")
    if not isinstance(structured, dict):
        return False, {}

    items_path = detect_params.get("items_path", "incidents")
    items = structured.get(items_path)
    if not isinstance(items, list):
        return False, {}

    status_field = detect_params.get("status_field", "status")
    resolved_value = detect_params.get("resolved_value", "resolved")
    timestamp_fields = detect_params.get(
        "timestamp_fields", ["resolved_at", "last_status_change_at"]
    )

    inconsistent: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get(status_field) != resolved_value:
            continue
        if not any(item.get(field) for field in timestamp_fields):
            inconsistent.append(
                str(item.get("id") or item.get("incident_number") or item.get("title") or "?")
            )

    if not inconsistent:
        return False, {}

    return True, {
        "ids": ", ".join(inconsistent),
        "n": len(inconsistent),
        "status_field": status_field,
        "resolved_value": resolved_value,
    }


_DETECTORS: dict[str, DetectorFn] = {
    "cross_source_verify": _cross_source_verify,
    "schema_freshness_validate": _schema_freshness_validate,
    "internal_consistency_validate": _internal_consistency_validate,
}
