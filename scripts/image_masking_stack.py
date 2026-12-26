"""Run the local masking service alongside the existing ToolBox development stack."""
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

from masking_dev_keys import configure

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "liteidp" / "masking-kit"


def main():
    env = os.environ.copy()
    for key in ("MASKING_BUNDLE_SIGNING_KEY", "MASKING_FEEDBACK_KEY", "MASKING_HMAC_SECRET",
                "MASKING_REVIEW_SECRET", "TOOLBOX_AUTH_SECRET", "PAIRDROP_ASSERTION_SECRET"):
        env.pop(key, None)
    runtime = Path(env.get("MASKING_RUNTIME_DIR", ROOT / ".local-runtime/image-masking")).resolve()
    bundled_models = ROOT / "models" / "ocr"
    models = runtime / "models" if os.environ.get("MASKING_RUNTIME_DIR") and (runtime / "models").is_dir() else bundled_models
    env.setdefault("MASKING_DET_MODEL_DIR", str(models / "PP-OCRv5_mobile_det"))
    env.setdefault("MASKING_REC_MODEL_DIR", str(models / "korean_PP-OCRv5_mobile_rec"))
    for setting in ("MASKING_DET_MODEL_DIR", "MASKING_REC_MODEL_DIR"):
        if not (Path(env[setting]) / "inference.yml").is_file():
            sys.exit(f"Missing model for {setting}")
    port = int(env.get("MASKING_PORT", "8122"))
    env["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    env["PADDLE_PDX_CACHE_HOME"] = str(runtime / "paddlex")
    env["MASKING_USE_SHARED_CORE"] = "1"
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ROOT / "tool-box-ad"), env.get("PYTHONPATH"))))
    env["MASKING_API_KEY"] = secrets.token_urlsafe(32)
    # Paddle's Windows native loader cannot open non-ASCII absolute model paths.
    scratch = tempfile.TemporaryDirectory(prefix="toolbox-ocr-models-")
    if os.name == "nt":
        for setting in ("MASKING_DET_MODEL_DIR", "MASKING_REC_MODEL_DIR"):
            if not env[setting].isascii():
                folder = Path(scratch.name) / setting
                shutil.copytree(env[setting], folder)
                env[setting] = str(folder)
    ocr = subprocess.Popen([env.get("MASKING_PYTHON", sys.executable), "-m", "uvicorn",
                            "demo:create_app", "--factory", "--host", "127.0.0.1",
                            "--port", str(port), "--no-access-log"], cwd=KIT, env=env)
    gateway = None
    try:
        gateway_env = os.environ.copy()
        if gateway_env.get("TOOLBOX_ENV", "development") in {"development", "test"}:
            configure(gateway_env, gateway_env.get("MASKING_BUNDLE_PUBLIC_KEY_OUT",
                                                  ROOT / ".local-runtime/phase3c/bundle-public-key.txt"))
        gateway_env.setdefault("TOOLBOX_PORT", "8121")
        gateway_env.setdefault("PAIRDROP_PORT", "3121")
        gateway_env["PORT"] = gateway_env["PAIRDROP_PORT"]
        gateway_env.setdefault("TOOLBOX_SQLITE_PATH", str(ROOT / ".local-runtime/image-masking/toolbox.sqlite"))
        gateway_env.update(LITEIDP_MASKING_API_KEY=env["MASKING_API_KEY"],
                           LITEIDP_MASKING_URL=f"http://127.0.0.1:{port}", LITEIDP_MASKING_SHARED_CORE="1",
                           TOOLBOX_HOST="127.0.0.1")
        gateway = subprocess.Popen([sys.executable, str(ROOT / "scripts/dev_stack.py")], env=gateway_env)
        while ocr.poll() is None and gateway.poll() is None:
            time.sleep(1)
    finally:
        for process in (gateway, ocr):
            if process and process.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
                else:
                    process.terminate()
                process.wait()
        scratch.cleanup()


if __name__ == "__main__":
    main()
