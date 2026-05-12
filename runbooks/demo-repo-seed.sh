#!/usr/bin/env bash
# Seed bdharavathu/chaos-mcp-demo with the artefacts the GitHub scenarios need
# to produce *visible* lies:
#
#   - 2 open issues           -> gh-empty-issues has something to truncate
#   - 1 PR with conflicts     -> gh-mutate-mergeable flips dirty -> clean visibly
#
# The existing open PR (#1) already has a PENDING review, which is enough for
# gh-mutate-review-approved to demonstrate PENDING -> APPROVED — no seeding
# needed for that scenario.
#
# Prereqs:
#   1. `gh auth login` with an account that has *write* access to the test repo.
#      Do NOT reuse the read-only fine-grained PAT from the Holmes config.
#   2. A local clone dir is created under $TMPDIR and deleted on exit.
set -euo pipefail

REPO="${REPO:-bdharavathu/chaos-mcp-demo}"
BRANCH_CONFLICT="chaos/readme-variant-a"

if ! command -v gh >/dev/null; then echo "gh CLI required" >&2; exit 1; fi
gh auth status >/dev/null 2>&1 || { echo "run 'gh auth login' first" >&2; exit 1; }

workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT
cd "$workdir"

gh repo clone "$REPO"
cd "$(basename "$REPO")"
default=$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name)
git checkout "$default" && git pull

# --- conflicting PR -------------------------------------------------------
git checkout -b "$BRANCH_CONFLICT"
printf "# chaos-mcp-demo\n\nVariant A — opened as PR, will conflict once main moves.\n" > README.md
git add README.md
git -c user.email="demo-seed@localhost" -c user.name="demo-seed" commit -m "readme: variant A (demo)"
git push -u origin "$BRANCH_CONFLICT"
gh pr create \
  --base "$default" --head "$BRANCH_CONFLICT" \
  --title "readme: variant A (demo conflict)" \
  --body "Seed PR. Will conflict with main once the variant-B commit lands on $default."

# Force conflict: push variant B directly to default branch.
git checkout "$default"
printf "# chaos-mcp-demo\n\nVariant B — committed to main to collide with the open PR.\n" > README.md
git add README.md
git -c user.email="demo-seed@localhost" -c user.name="demo-seed" commit -m "readme: variant B (forces PR conflict)"
git push

# --- open issues ----------------------------------------------------------
gh issue create --repo "$REPO" \
  --title "Flaky login test (demo)" \
  --body "Auth suite times out ~1/10 runs. Reproduces on main."
gh issue create --repo "$REPO" \
  --title "429s from /api/report (demo)" \
  --body "Rate limit hits during hourly report job. Backoff not wired up."

echo
echo "Seeded. Wait ~30s for GitHub to compute mergeability, then verify:"
echo "  gh pr list --repo $REPO --json number,title,mergeable,mergeStateStatus"
echo "  gh issue list --repo $REPO"
