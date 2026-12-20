#!/usr/bin/env bash
# ./run_agent.sh --version final | baseline | <folder in versions/>   [--port 8765]
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
exec .venv/bin/python -m agent.server "$@"
