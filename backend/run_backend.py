"""Frozen-app entry point used by the Windows PyInstaller build.

Keep mutable data outside Program Files: Windows protects the installation
directory, while LOCALAPPDATA remains writable for the signed-in user.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def configure_runtime_paths() -> None:
    app_data = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "BoardgameCafe"
    app_data.mkdir(parents=True, exist_ok=True)
    database = (app_data / "boardgame_cafe.db").resolve().as_posix()
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{database}")
    os.environ.setdefault("LICENSE_CLOCK_STATE_PATH", str(app_data / "license_clock_state.json"))

    # Prefer an explicit environment setting, then find the public verification
    # key installed beside backend.exe. The local-data fallback makes a manual
    # key copy possible without editing files under Program Files.
    if not os.getenv("LICENSE_PUBLIC_KEY") and not os.getenv("LICENSE_PUBLIC_KEY_PATH"):
        install_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
        for key_path in (install_dir / "assets" / "license_public.pem", app_data / "license_public.pem"):
            if key_path.is_file():
                os.environ["LICENSE_PUBLIC_KEY_PATH"] = str(key_path)
                break


configure_runtime_paths()


def configure_log_encoding() -> None:
    """Keep Persian/emoji startup messages from crashing on legacy Windows code pages."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, OSError):
            # Some hosts expose a non-reconfigurable stream; logging must never
            # prevent the local server from starting.
            pass


configure_log_encoding()

import uvicorn  # noqa: E402  (environment must be set before importing app)
from init_db import init_db  # noqa: E402

if __name__ == "__main__":
    # Idempotent: creates baseline data only for a new local database and
    # preserves every record on later starts.
    init_db()

from app.main import app  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
