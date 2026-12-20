# Shared by run_agent.sh and improve.sh: load .env, make sure Python and the dependencies are there.
cd "$(dirname "${BASH_SOURCE[0]}")"
if [ -z "${GEMINI_API_KEY:-}" ] && [ -f .env ]; then set -a; . ./.env; set +a; fi
if ! { [ -x .venv/bin/python ] && .venv/bin/python -c 'import websockets, numpy' 2>/dev/null; }; then
  echo "Installing dependencies into .venv ..." >&2
  if command -v uv >/dev/null 2>&1; then
    uv venv -q --clear --python '>=3.11' .venv && uv pip install -q -p .venv/bin/python -r requirements.txt
  else
    PY=""
    for p in python3.13 python3.12 python3.11 python3.14 python3; do
      if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then PY=$p; break; fi
    done
    [ -n "$PY" ] || { echo "Python 3.11 or newer is needed (or install uv: https://docs.astral.sh/uv/)." >&2; exit 1; }
    "$PY" -m venv --clear .venv && .venv/bin/pip install -q -r requirements.txt
  fi
fi
