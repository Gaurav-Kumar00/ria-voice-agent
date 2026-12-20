#!/usr/bin/env bash
# ./talk.sh --version final     Talk to Ria through your browser's microphone.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
exec .venv/bin/python -m lab.phone "$@"
