#!/usr/bin/env bash
# One-liner wrapper: apply the deveco-cli Linux ArkTS-LSP fix.
#   ./apply.sh                 apply (idempotent, auto backup, node --check, auto-revert on error)
#   ./apply.sh --dry-run
#   ./apply.sh --revert
#   DEVECO_CLI_LSP_SERVER_PATH=/path/to/out/index.js ./apply.sh
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$DIR/patch/apply.py" "$@"
