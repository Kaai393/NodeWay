#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo 'First install: run python3 install.py in this folder. See README.md.' >&2
  exit 1
fi
exec .venv/bin/python nw.py "$@"
