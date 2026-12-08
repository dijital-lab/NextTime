#!/bin/bash
# Double-click to start. Uses the bundled python/ if present, otherwise a local venv.
cd "$(dirname "$0")" || exit 1
# Bundled interpreters live in python/<arch>/, arch as reported by uname -m
# (arm64 = Apple Silicon, x86_64 = Intel).
PY="python/$(uname -m)/bin/python3.13"
if [ -x "$PY" ]; then
  # Files unpacked from a downloaded zip are quarantined, and the bundled
  # interpreter is unsigned; once this script is allowed to run, clear the flag.
  xattr -dr com.apple.quarantine . 2>/dev/null
  exec "$PY" nexttime_cdp.py "$@"
fi
if [ -d python ]; then
  echo "No bundled Python for this Mac ($(uname -m)) - falling back to the system one."
fi
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv || { echo "Python 3 not found - install it (brew install python)"; read -r; exit 1; }
fi
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
.venv/bin/python nexttime_cdp.py "$@"
