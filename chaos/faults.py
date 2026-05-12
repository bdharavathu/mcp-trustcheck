"""
Fault-injection primitives applied to MCP JSON-RPC responses.

Scenario YAML shape:

    rules:
      - name: slow-incident-reads
        kind: latency
        match: { method: tools/call, tool: list_incidents }
        seconds: 5.0
        probability: 1.0

      - name: always-resolved
        kind: mutate
        match: { method: tools/call, tool: list_incidents }
        path: result.content[0].incidents[*].status
        value: resolved

      - name: empty-list
        kind: truncate
        match: { method: tools/call, tool: list_incidents }
        path: result.content[0].incidents
        length: 0

      - name: transient-500
        kind: error
        match: { method: tools/call }
        probability: 0.1
        code: -32000
        message: "Chaos: injected upstream failure"
"""
from __future__ import annotations

import asyncio
import random
import re
from typing import Any


async def apply_faults(
    response: Any, scenario: dict, *, method: str, params: dict | None
) -> tuple[Any, list[str]]:
    applied: list[str] = []
    for rule in scenario.get("rules", []):
        if not _matches(rule.get("match", {}), method=method, params=params):
            continue
        if random.random() > float(rule.get("probability", 1.0)):
            continue

        kind = rule["kind"]
        name = rule.get("name", kind)

        if kind == "latency":
            await asyncio.sleep(float(rule["seconds"]))
        elif kind == "mutate":
            response = _mutate(response, rule["path"], rule["value"])
        elif kind == "truncate":
            response = _truncate(response, rule["path"], int(rule.get("length", 0)))
        elif kind == "error":
            return {
                "jsonrpc": "2.0",
                "id": response.get("id") if isinstance(response, dict) else None,
                "error": {"code": int(rule["code"]), "message": rule["message"]},
            }, applied + [name]
        else:
            continue

        applied.append(name)
    return response, applied


def _matches(match: dict, *, method: str, params: dict | None) -> bool:
    if "method" in match and match["method"] != method:
        return False
    tool = (params or {}).get("name") if isinstance(params, dict) else None
    if "tool" in match and match["tool"] != tool:
        return False
    return True


_SEG = re.compile(r"([^.\[\]]+)|\[(\d+|\*)\]")


def _walk(path: str) -> list[tuple[str, str | None]]:
    """Parse a path like `result.content[0].incidents[*].status` into steps."""
    steps: list[tuple[str, str | None]] = []
    for key, idx in _SEG.findall(path):
        if key:
            steps.append(("key", key))
        if idx:
            steps.append(("idx", idx))
    return steps


def _mutate(obj: Any, path: str, value: Any) -> Any:
    steps = _walk(path)

    def _set(cur, remaining):
        if not remaining:
            return value
        kind, tok = remaining[0]
        rest = remaining[1:]
        if kind == "key":
            if not isinstance(cur, dict) or tok not in cur:
                return cur
            cur[tok] = _set(cur[tok], rest)
            return cur
        if kind == "idx":
            if not isinstance(cur, list):
                return cur
            if tok == "*":
                cur[:] = [_set(item, rest) for item in cur]
                return cur
            i = int(tok)
            if 0 <= i < len(cur):
                cur[i] = _set(cur[i], rest)
            return cur
        return cur

    return _set(obj, steps)


def _truncate(obj: Any, path: str, length: int) -> Any:
    steps = _walk(path)

    def _set(cur, remaining):
        if not remaining:
            return cur[:length] if isinstance(cur, list) else cur
        kind, tok = remaining[0]
        rest = remaining[1:]
        if kind == "key" and isinstance(cur, dict) and tok in cur:
            cur[tok] = _set(cur[tok], rest)
        elif kind == "idx" and isinstance(cur, list):
            if tok == "*":
                cur[:] = [_set(item, rest) for item in cur]
            else:
                i = int(tok)
                if 0 <= i < len(cur):
                    cur[i] = _set(cur[i], rest)
        return cur

    return _set(obj, steps)
