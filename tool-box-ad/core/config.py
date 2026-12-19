"""Application configuration helpers (environment-driven, zero secret defaults)."""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
DEFAULT_DB_PATH = ROOT_DIR / ".local-runtime" / "toolbox.sqlite"
TOOLBOX_PUBLIC_DIR = ROOT_DIR / "tool-box" / "public"
TOOLBOX_BUILD_DIR = ROOT_DIR / "tool-box" / "dist"
INTEGRATIONS_DIR = TOOLBOX_PUBLIC_DIR / "tool-integrations"


def get_sqlite_path() -> Path:
    raw = os.environ.get("TOOLBOX_SQLITE_PATH")
    p = Path(raw) if raw else DEFAULT_DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def get_pairdrop_upstream_url() -> str:
    return os.environ.get("PAIRDROP_INTERNAL_URL", "http://127.0.0.1:3009").rstrip("/")


def is_dev_auth_enabled() -> bool:
    env = os.environ.get("TOOLBOX_ENV", "development").lower()
    if env not in {"development", "test"}:
        return False
    return os.environ.get("TOOLBOX_DEV_AUTH", "0") == "1"
