"""Real OCR and both HTTP APIs, with a synthetic semantic classifier (no LLM weights)."""
import json
import os
import signal
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from e2e_text_masking_browser import pick_free_port, wait_http_ready
from image_masking_fixture import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from local_semantic_llm_server import classify_segments_locally


class Classifier(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        envelope = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        payload = json.loads(envelope["messages"][-1]["content"])
        blocks = payload.get("blocks")
        rows = classify_segments_locally(blocks if blocks is not None else payload["segments"], payload["rules"])
        if blocks is not None:
            rows = [{"block_id": r["segment_id"], "rule_id": r["rule_id"]} for r in rows]
        content = json.dumps({"detections": rows})
        body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    with ThreadingHTTPServer(("127.0.0.1", 0), Classifier) as server, tempfile.TemporaryDirectory() as tmp:
        Thread(target=server.serve_forever, daemon=True).start()
        ports = set()
        while len(ports) < 3:
            ports.add(pick_free_port())
        gateway, ocr, pairdrop = ports
        base = f"http://127.0.0.1:{gateway}"
        env = dict(os.environ, TOOLBOX_PORT=str(gateway), MASKING_PORT=str(ocr), PAIRDROP_PORT=str(pairdrop),
                   MASKING_LLM_BASE_URL=f"http://127.0.0.1:{server.server_port}/v1", MASKING_TEXT_MODEL="fixture",
                   MASKING_LLM_KEY="", MASKING_SEMANTIC_FIXTURE="1", IMAGE_MASKING_TEST_URL=base,
                   TOOLBOX_SQLITE_PATH=str(Path(tmp) / "fixture.sqlite"))
        proc = subprocess.Popen([sys.executable, str(ROOT / "scripts/image_masking_stack.py")],
                                env=env, cwd=ROOT, start_new_session=os.name != "nt")
        try:
            wait_http_ready(base + "/api/health", timeout_s=45)
            subprocess.run([sys.executable, str(ROOT / "tests/e2e_image_masking.py")],
                           env=env, cwd=ROOT, check=True, timeout=240)
        finally:
            server.shutdown()
            if proc.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
                else:
                    os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=10)


if __name__ == "__main__":
    main()
