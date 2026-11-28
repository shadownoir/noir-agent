#!/usr/bin/env python3
"""Create a virtual environment, install NoirAgent into it and start the web UI.

Usage:  python scripts/run.py [--port 5050] [--provider mock]
Extra arguments are passed to ``noir-agent serve``. Works on Windows, macOS and Linux and never uses a shell.
"""

from __future__ import annotations

import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / ".venv"


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)


def main(argv: list[str]) -> int:
    if sys.version_info < (3, 10):
        print("Python 3.10 or newer is required.", file=sys.stderr)
        return 1
    if not venv_python().exists():
        print(f"Creating virtual environment in {VENV}")
        venv.EnvBuilder(with_pip=True).create(VENV)
    py = str(venv_python())
    run([py, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-e", "."])
    try:
        run([py, "-m", "noir_agent", "serve", *argv])
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as exc:
        return exc.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
