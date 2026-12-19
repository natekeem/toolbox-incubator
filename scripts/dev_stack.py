"""Unified Launcher for Tool Box Backend Gateway (`tool-box-ad`) + Standalone PairDrop (`services/pairdrop`).

Starts:
- PairDrop Node service on `127.0.0.1:3009` (`WS_FALLBACK=false`, `DISABLE_IP_ROOM=true`)
- FastAPI SSO/Static/WS Gateway (`tool-box-ad/app.py`) serving the built React SPA + `/api/*` +
  protected `/tool-integrations/*` + protected `/pairdrop/*` on `http://0.0.0.0:8000` (or `127.0.0.1:8000`).
"""
from __future__ import annotations

import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    host = os.environ.get("TOOLBOX_HOST", "127.0.0.1")
    port = os.environ.get("TOOLBOX_PORT", "8000")
    pd_port = os.environ.get("PAIRDROP_PORT", "3009")

    env = os.environ.copy()
    if host in {"127.0.0.1", "::1", "localhost"} and env.get("TOOLBOX_ENV", "development") == "development":
        env.setdefault("TOOLBOX_DEV_AUTH", "1")
    elif env.get("TOOLBOX_DEV_AUTH") == "1":
        raise SystemExit("Development login requires the loopback development stack")
    env.setdefault("PORT", pd_port)
    env.setdefault("WS_FALLBACK", "false")
    env.setdefault("DISABLE_IP_ROOM", "true")
    env.setdefault("PAIRDROP_INTERNAL_URL", f"http://127.0.0.1:{pd_port}")
    # Ephemeral per-run secrets for local dev harness only (never hardcoded)
    if not env.get("TOOLBOX_AUTH_SECRET"):
        env["TOOLBOX_AUTH_SECRET"] = secrets.token_hex(32)
    if not env.get("PAIRDROP_ASSERTION_SECRET"):
        env["PAIRDROP_ASSERTION_SECRET"] = secrets.token_hex(32)

    pairdrop_env = env.copy()
    for key in ("TOOLBOX_AUTH_SECRET", "MASKING_BUNDLE_SIGNING_KEY", "MASKING_FEEDBACK_KEY",
                "MASKING_REVIEW_SECRET", "MASKING_HMAC_SECRET", "MASKING_LLM_KEY", "LITEIDP_MASKING_API_KEY"):
        pairdrop_env.pop(key, None)
    pairdrop_proc = subprocess.Popen(
        ["node", "server/index.js", "--localhost-only"],
        cwd=str(ROOT / "services" / "pairdrop"),
        env=pairdrop_env,
    )
    time.sleep(0.8)

    api_env = env.copy()
    api_env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ROOT / "tool-box-ad"), env.get("PYTHONPATH"))))
    fastapi_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app:app",
            "--host",
            host,
            "--port",
            port,
        ],
        cwd=str(ROOT / "tool-box-ad"),
        env=api_env,
    )

    def shutdown(*_args):
        for p in (fastapi_proc, pairdrop_proc):
            if p.poll() is None:
                p.terminate()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print(f"\n[dev_stack] Tool Box Portal ready at http://{host}:{port}")
    try:
        return fastapi_proc.wait()
    finally:
        shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
