"""Optional startup of an explicitly configured, local Ollama installation."""
import os
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit

import requests

from .config import OLLAMA_BASE_URL

_started_process: subprocess.Popen | None = None


def ensure_ollama_running() -> None:
    global _started_process
    executable = os.getenv("AMIGO_OLLAMA_EXECUTABLE", "").strip()
    if not executable or not Path(executable).is_file():
        return
    endpoint = urlsplit(OLLAMA_BASE_URL)
    if endpoint.scheme != "http" or endpoint.hostname not in {"127.0.0.1", "localhost"}:
        return
    try:
        requests.get(f"{OLLAMA_BASE_URL}/api/version", timeout=0.4).raise_for_status()
        return
    except requests.RequestException:
        pass
    env = os.environ.copy()
    env["OLLAMA_HOST"] = endpoint.netloc
    models = env.get("AMIGO_OLLAMA_MODELS", "").strip()
    if models:
        env["OLLAMA_MODELS"] = models
    try:
        _started_process = subprocess.Popen([executable, "serve"], env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return
    for _ in range(12):
        try:
            requests.get(f"{OLLAMA_BASE_URL}/api/version", timeout=0.3).raise_for_status()
            return
        except requests.RequestException:
            time.sleep(0.2)
