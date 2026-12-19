"""Local live stack launcher for ToolBox Portal + AI Text Masking + Shared Security Policy.

Starts:
1. Local loopback OpenAI-compatible Semantic Classifier (`127.0.0.1:<llm_port>/v1/chat/completions`)
2. FastAPI ToolBox Backend Gateway (`127.0.0.1:<port>`) serving `/api/*` and built React SPA (`tool-box/dist`)
"""
from __future__ import annotations

import argparse
import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Run local ToolBox + Text Masking + Semantic Policy stack")
    parser.add_argument("--host", default=os.environ.get("TOOLBOX_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("TOOLBOX_PORT", "8015")))
    parser.add_argument("--llm-port", type=int, default=int(os.environ.get("MASKING_LLM_PORT", "8099")))
    parser.add_argument("--sqlite-path", default=os.environ.get("TOOLBOX_SQLITE_PATH", ""))
    args = parser.parse_args()

    env = os.environ.copy()
    if args.sqlite_path:
        env["TOOLBOX_SQLITE_PATH"] = args.sqlite_path
    if not env.get("TOOLBOX_AUTH_SECRET"):
        env["TOOLBOX_AUTH_SECRET"] = secrets.token_hex(32)
    if not env.get("PAIRDROP_ASSERTION_SECRET"):
        env["PAIRDROP_ASSERTION_SECRET"] = secrets.token_hex(32)
    env.setdefault("TOOLBOX_DEV_AUTH", "1")
    env["MASKING_LLM_BASE_URL"] = f"http://127.0.0.1:{args.llm_port}/v1"
    env["MASKING_TEXT_MODEL"] = "local-semantic-v1"
    env["MASKING_LLM_KEY"] = "local-loopback-only"
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ROOT / "tool-box-ad"), env.get("PYTHONPATH"))))

    llm_proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "scripts" / "local_semantic_llm_server.py"),
            "--host",
            "127.0.0.1",
            "--port",
            str(args.llm_port),
        ],
        cwd=str(ROOT),
        env=env,
    )
    time.sleep(0.4)

    api_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app:app",
            "--host",
            args.host,
            "--port",
            str(args.port),
        ],
        cwd=str(ROOT / "tool-box-ad"),
        env=env,
    )

    def shutdown(*_a):
        for p in (api_proc, llm_proc):
            if p.poll() is None:
                p.terminate()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print(f"[text_masking_stack] ToolBox ready at http://{args.host}:{args.port}/tools/text-masking", flush=True)
    try:
        return api_proc.wait()
    finally:
        shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
