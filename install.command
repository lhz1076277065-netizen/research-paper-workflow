#!/bin/sh
set -eu
cd "$(dirname "$0")"
for py in python3.12 python3.13 python3.14 python3.11 python3; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys;sys.exit(sys.version_info<(3,11))'; then
    exec "$py" -B install.py "$@"
  fi
done
echo "Install Python 3.12 first." >&2
exit 1
