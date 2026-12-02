#!/usr/bin/env bash
# One command: set up, rebuild everything from the workbook, run the tests, open the dashboard.
#   ./run.sh                 everything
#   ./run.sh --no-dashboard  stop after the tests
set -euo pipefail
cd "$(dirname "$0")"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

# 1. Python 3.11+
PY=""
for c in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "This needs Python 3.11 or newer, and none was found."
  echo "Install it from https://www.python.org/downloads/ (or: brew install python@3.12), then run ./run.sh again."
  exit 1
fi
say "1/5  Using $($PY --version)"

# 2. Virtual environment with pinned packages (only reinstalled when requirements.txt changes)
if [ ! -x .venv/bin/python ]; then
  say "2/5  Creating .venv and installing packages (first run only, a few minutes)"
  "$PY" -m venv .venv
else
  say "2/5  Checking packages in .venv"
fi
VPY=.venv/bin/python
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  "$VPY" -m pip install --quiet --upgrade pip
  "$VPY" -m pip install --quiet -r requirements.txt
  touch .venv/.installed
fi
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"

# 3. The workbook (shipped in data/raw/; if it was downloaded next to this folder instead, bring it in)
if ! ls data/raw/*.xlsx >/dev/null 2>&1; then
  mkdir -p data/raw
  for f in ./*.xlsx ../*.xlsx ../../*.xlsx; do
    if [ -f "$f" ]; then cp "$f" data/raw/ && say "Found the workbook at $f and copied it into data/raw/"; break; fi
  done
fi
if ! ls data/raw/*.xlsx >/dev/null 2>&1; then
  mkdir -p data/raw
  echo
  echo "The task workbook is not here yet (it is Distag's data, so it is not shipped with the code)."
  echo "Copy the Excel file you sent, e.g. Distag_KTP_Candidate_Assessment.xlsx, into:"
  echo "    $PWD/data/raw/"
  echo "Any file name ending in .xlsx works. Then run ./run.sh again."
  exit 1
fi
say "3/5  Rebuilding everything from $(ls data/raw/*.xlsx | head -1)"
"$VPY" -m distag.run_all --fresh

# 4. Tests
say "4/5  Running the tests"
"$VPY" -m pytest -q -p no:cacheprovider | tail -1

# 5. Dashboard
if [ "${1:-}" = "--no-dashboard" ]; then
  say "Done. Start the dashboard any time with: ./run.sh"
  exit 0
fi
URL="http://localhost:8501"
say "5/5  Dashboard: $URL   (Ctrl+C to stop)"
echo "Everything works without an API key except 'Ask Sprocket', the AI assistant page (see README.md)."
( sleep 4; "$VPY" -m webbrowser "$URL" >/dev/null 2>&1 || true ) &
exec "$VPY" -m streamlit run app/dashboard.py
