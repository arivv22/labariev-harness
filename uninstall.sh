#!/usr/bin/env bash
set -euo pipefail
exec python3 -I "$(dirname -- "${BASH_SOURCE[0]}")/scripts/setup.py" uninstall "$@"
