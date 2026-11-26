"""Shared test environment: a throwaway SQLite database and artifact directory."""

import os
import tempfile
from pathlib import Path

WORKDIR = Path(tempfile.mkdtemp(prefix="tea-window-tests-"))
os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{WORKDIR / 'workbench.db'}"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["JWT_SECRET"] = "test-secret-of-at-least-32-characters-long"
os.environ["ARTIFACTS_DIR"] = str(WORKDIR / "artifacts")
os.environ["SEED_DEMO"] = "false"
Path(os.environ["ARTIFACTS_DIR"]).mkdir(parents=True, exist_ok=True)
