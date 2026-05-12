# Contributing

`mcp-trustcheck` is early. The two highest-value contributions:

1. **A new scenario.** Pick an MCP server you use, identify a way its responses can be wrong (corrupted, stale, truncated, omitted), encode it as a YAML scenario in `chaos/scenarios/`, and add an A/B capture to `validation/`.
2. **A paired breaker.** For an existing scenario, write a detector + policy in `breakers/` that catches the lie. Capture before/after.

## Local dev

```bash
cd chaos && pip install -r requirements.txt
SCENARIO_PATH=scenarios/gh-passthrough.yaml UPSTREAM_MCP_URL=... python main.py
```

## Code of Conduct

This project follows the [Contributor Covenant](https://www.contributor-covenant.org/version/2/1/code_of_conduct/).
