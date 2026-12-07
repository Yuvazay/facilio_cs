#!/usr/bin/env sh
# One-time setup on macOS/Linux: ./setup.sh
# Creates .venv, installs dependencies, creates .env, runs the tests.
set -e
cd "$(dirname "$0")"

PY=""
for cand in python3.12 python3.13 python3.11 python3 python; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    PY="$cand"; break
  fi
done
[ -n "$PY" ] || { echo "Python 3.11+ not found."; exit 1; }

[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements-dev.txt
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env. Add your GEMINI_API_KEY to it (or set MODEL_PROVIDER=ollama)."
fi
mkdir -p briefs output
.venv/bin/python -m pytest -q
echo
echo "Ready. Dashboard:  .venv/bin/streamlit run app.py"
echo "CLI:        .venv/bin/python -m src.cli --brief briefs/customer.docx --customer \"Name\""
