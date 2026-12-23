"""Start generator/daily.py on this computer when an admin presses Generate.

Only meaningful when the backend runs on the same computer as `claude` (the home computer). The command is fixed:
no text from a request is ever put on the command line. Turn it off with GENERATOR_AUTORUN=false.
"""
import logging
import os
import subprocess
import sys
from pathlib import Path

from .config import settings

log = logging.getLogger("uvicorn.error")
_proc: subprocess.Popen | None = None
SCRIPT = Path(__file__).resolve().parents[2] / "generator" / "daily.py"
LOG_FILE = Path(__file__).resolve().parents[1] / "generator-run.log"


def is_running() -> bool:
    return _proc is not None and _proc.poll() is None


def start() -> str:
    """Returns 'started', 'already-running' or 'off:<why>'. Never raises."""
    global _proc
    if not settings.generator_autorun:
        return "off:autorun is switched off"
    if not settings.generator_api_key:
        return "off:GENERATOR_API_KEY is not set"
    if not SCRIPT.is_file():
        return "off:generator/daily.py was not found"
    if is_running():
        return "already-running"  # it keeps going until no work is left, so it will see the new request
    try:
        env = {**os.environ, "API_URL": settings.self_url, "GENERATOR_API_KEY": settings.generator_api_key,
               "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        flags = (subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0
        out = open(LOG_FILE, "ab")
        _proc = subprocess.Popen([sys.executable, str(SCRIPT)], cwd=SCRIPT.parent.parent, env=env,
                                 stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags)
        return "started"
    except Exception as e:  # a failed start must not break the request
        log.warning("Could not start the generator: %s", e)
        return f"off:could not start ({type(e).__name__})"
