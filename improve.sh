#!/usr/bin/env bash
# ./improve.sh --from starter --rounds 3      (all options: ./improve.sh --help)
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
exec .venv/bin/python -u -m lab.improve "$@"
