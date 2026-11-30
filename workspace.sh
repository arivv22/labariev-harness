#!/usr/bin/env bash
set -euo pipefail
codex_dir="${CODEX_HOME:-$HOME/.codex}"
codex_dir="$(realpath -- "$codex_dir")"
managed="$codex_dir/labariev-engineering-install"
action="${1:?Usage: workspace.sh trust|revoke|approve|unapprove [WORKSPACE] [DIGEST]}"
shift
workspace="${1:-$(pwd -P)}"
if (( $# > 0 )); then shift; fi
options=()
if (( $# > 0 )); then options+=(--digest "$1"); shift; fi
if (( $# > 0 )); then exit 2; fi
exec "$managed/.venv/bin/python" -IB "$managed/plugins/labariev-engineering/harness/entrypoint.py" \
    --trust-dir "$codex_dir/labariev-workspaces" --workspace-admin "$action" \
    --workspace "$workspace" "${options[@]}"
