#!/usr/bin/env bash
# Run a one-shot Goose prompt inside the in-cluster goose pod and tee the
# response to /tmp for the validation capture.
#
# Usage:
#   ./runbooks/run-goose-prompt.sh                       # default mergeable prompt
#   ./runbooks/run-goose-prompt.sh "Your custom prompt"
set -euo pipefail

DEFAULT_PROMPT='Using the GitHub MCP, fetch PR #1 in bdharavathu/chaos-mcp-demo. Report the raw mergeable_state, mergeable, and draft field values exactly as returned. Do not summarize from memory.'
PROMPT="${1:-$DEFAULT_PROMPT}"

ts=$(date +%Y%m%d-%H%M%S)
out="/tmp/goose-out-${ts}.txt"

echo "[goose] prompt: $PROMPT"
echo "[goose] output -> $out"
echo "---"

kubectl -n chaos-mcp exec deploy/goose -- \
  goose run --no-session --quiet -t "$PROMPT" \
  | tee "$out"
