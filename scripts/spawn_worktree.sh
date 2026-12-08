#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: scripts/spawn_worktree.sh <slice-name> [branch-name]

Examples:
  scripts/spawn_worktree.sh slice-a
  scripts/spawn_worktree.sh shared_core chore/shared-core-update
EOF
}

if [[ $# -lt 1 || $# -gt 2 ]]; then
  usage >&2
  exit 1
fi

SLICE="$1"
REPO_ROOT="$(git rev-parse --show-toplevel)"
SLICE_DIR="$REPO_ROOT/src/$SLICE"
WORKTREE_ROOT="$REPO_ROOT/.worktrees"
WORKTREE="$WORKTREE_ROOT/$SLICE"

if [[ ! -d "$SLICE_DIR" ]]; then
  echo "ERROR: slice directory does not exist: src/$SLICE" >&2
  exit 1
fi

if [[ ! -f "$SLICE_DIR/AGENTS.md" ]]; then
  echo "ERROR: slice is missing src/$SLICE/AGENTS.md" >&2
  exit 1
fi

if [[ $# -eq 2 ]]; then
  BRANCH="$2"
elif [[ "$SLICE" == "shared_core" ]]; then
  BRANCH="chore/shared-core-update"
else
  BRANCH="feat/$SLICE"
fi

if [[ -e "$WORKTREE" ]]; then
  echo "ERROR: worktree path already exists: $WORKTREE" >&2
  exit 1
fi

if git show-ref --verify --quiet "refs/heads/$BRANCH"; then
  echo "ERROR: branch already exists: $BRANCH" >&2
  exit 1
fi

mkdir -p "$WORKTREE_ROOT"
git config core.hooksPath .githooks
git worktree add -b "$BRANCH" "$WORKTREE" HEAD

python "$WORKTREE/context_resolver.py" resolve "$WORKTREE" "$WORKTREE/src/$SLICE" >/dev/null

cat <<EOF
Worktree ready.
  slice:      src/$SLICE
  branch:     $BRANCH
  worktree:   $WORKTREE
  hooks:      .githooks
  authority:  src/$SLICE
EOF
