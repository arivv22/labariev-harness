#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")" && pwd -P)"
exec "$root/.venv/bin/python" -IB "$root/harness/entrypoint.py" "$@"
