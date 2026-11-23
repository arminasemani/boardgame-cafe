"""Frozen-app entry point used by the Windows PyInstaller build.

Keep mutable data outside Program Files: Windows protects the installation
directory, while LOCALAPPDATA remains writable for the signed-in user.
"""
from __future__ import annotations

import os
from pathlib import Path


def configure_runtime_paths() -> None:
    app_data = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "BoardgameCafe"
    app_data.mkdir(parents=True, exist_ok=True)
    database = (app_data / "boardgame_cafe.db").resolve().as_posix()
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{database}")
    os.environ.setdefault("LICENSE_CLOCK_STATE_PATH", str(app_data / "license_clock_state.json"))


configure_runtime_paths()

import uvicorn  # noqa: E402  (environment must be set before importing app)
from init_db import init_db  # noqa: E402

if __name__ == "__main__":
    # Idempotent: creates baseline data only for a new local database and
    # preserves every record on later starts.
    init_db()

from app.main import app  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
