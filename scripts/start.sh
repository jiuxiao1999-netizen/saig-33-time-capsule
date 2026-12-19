#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
if [ -x .venv/bin/python ]; then
    py=.venv/bin/python
elif [ -x backend/.venv/bin/python ]; then
    py=backend/.venv/bin/python
else
    py=python3
fi
# Parse dotenv values as data, without executing shell commands.
exec "$py" -B -m backend.main
