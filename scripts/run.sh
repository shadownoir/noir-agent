#!/usr/bin/env sh
# Creates a virtual environment, installs NoirAgent and starts the web UI (http://127.0.0.1:5050).
exec python3 "$(dirname "$0")/run.py" "$@"
