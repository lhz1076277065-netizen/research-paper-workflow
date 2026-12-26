#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
for p in pdfinfo pdffonts pdftotext; do
  command -v "$p" >/dev/null || { echo "Missing $p. Install Poppler."; exit 1; }
done
envdir="$HOME/.cache/research-workflow/native45"
if [ ! -e "$envdir" ]; then
  if command -v python3.12 >/dev/null; then
    python3.12 -m venv "$envdir"
  elif command -v uv >/dev/null; then
    uv venv --seed --python 3.12 "$envdir"
  else
    echo 'Install Python 3.12 with venv, or uv.' >&2
    exit 1
  fi
fi
py="$envdir/bin/python"
"$py" -c 'import sys; assert sys.version_info[:2]==(3,12), "Use a Python 3.12 virtual environment"'
if "$py" -m pip --version >/dev/null 2>&1; then
  "$py" -m pip install -r installation/requirements.txt
else
  uv pip install --python "$py" -r installation/requirements.txt
fi
"$py" -B installation/sources.py
"$py" -B "$HOME/.agents/skills/research-paper-workflow/scripts/workflow.py" native-prepare
