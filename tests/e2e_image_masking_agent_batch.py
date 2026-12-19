"""Run an interrupted/retried 20-file image Agent job against real ToolBox and LiteIDP."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from PIL import Image

from image_masking_fixture import BASE, ROOT, document, session

ART = ROOT / ".local-runtime/image-masking/phase3a-agent"


def abort(proc):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=True)
    else:
        proc.terminate()
    proc.wait(timeout=10)


def main():
    ART.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="masking-cli-test-") as temp, session() as api:
        folder = Path(temp)
        inputs = folder / "source"
        nested = inputs / "nested"
        nested.mkdir(parents=True)
        output = folder / "out"
        originals = {}
        for i in range(20):
            path = nested / f"test-sensitive-filename-{i:02}.png"
            if i == 19:
                path.write_bytes(b"synthetic invalid image")
                continue
            with Image.open(io.BytesIO(document())) as sample:
                image = sample.copy()
                image.putpixel((0,0), (i,0,0))
                image.save(path)
                originals[path] = hashlib.sha256(path.read_bytes()).hexdigest()

        env = dict(os.environ, TOOLBOX_IMAGE_MASKING_URL=BASE + "/api/image-masking/mask",
                   TOOLBOX_API_TOKEN=api.cookies["tb_session"])
        cli = [sys.executable, str(ROOT / "tool-box-ad/skills/image-masking/mask_image.py"),
               str(inputs), "policy.default", str(output), "--mode", "balanced", "--recursive"]
        checkpoint = folder / "checkpoint.json"
        review_incomplete = folder / "review-incomplete.json"
        before = time.monotonic()
        process = subprocess.Popen(cli + ["--checkpoint", str(checkpoint)], env=env, stdout=subprocess.DEVNULL)
        interrupted = 0
        try:
            deadline = time.monotonic()+45
            while time.monotonic() < deadline and process.poll() is None:
                if checkpoint.exists():
                    interrupted = len(json.loads(checkpoint.read_text(encoding="utf-8"))["files"])
                if interrupted >= 4:
                    break
                time.sleep(.1)
            assert process.poll() is None and 4 <= interrupted < 20
        finally:
            if process.poll() is None:
                abort(process)

        time.sleep(2)
        recovered = subprocess.run(cli + ["--checkpoint", str(checkpoint), "--resume", "--manifest", str(review_incomplete)],
                                   env=env, stdout=subprocess.DEVNULL, timeout=180)
        assert recovered.returncode == 1
        error_rows = [row for row in json.loads(review_incomplete.read_text())["files"] if row["action"] == "failed"]
        assert len(error_rows) == 1 and error_rows[0]["index"] == 20
        path = nested / "test-sensitive-filename-19.png"
        path.write_bytes(document())
        originals[path] = hashlib.sha256(path.read_bytes()).hexdigest()

        review = folder / "review.json"
        exported = folder / "exported.json"
        subprocess.run(cli + ["--retry", str(review_incomplete), "--manifest", str(review)],
                       env=env, stdout=subprocess.DEVNULL, timeout=40, check=True)
        subprocess.run(cli + ["--reviews", str(review), "--manifest", str(exported)],
                       env=env, stdout=subprocess.DEVNULL, timeout=180, check=True)
        subprocess.run(cli + ["--verify", str(exported)], env=env, check=True)
        data = json.loads(exported.read_text())
        assert len(data["files"]) == 20 and all(row.get("verified") for row in data["files"])
        assert all(hashlib.sha256(path.read_bytes()).hexdigest() == digest for path, digest in originals.items())
        assert not any("test-sensitive-filename" in path.name for path in output.iterdir())
        first_input = nested / "test-sensitive-filename-00.png"
        first_review = json.loads(review.read_text())["files"][0]["review_id"]
        single = cli[:2] + [str(first_input), "policy.default", str(output / "masked-00001.png"),
                            "--mode", "balanced", "--reviewed", first_review]
        first_export = output / "masked-00001.png"
        before_overwrite = first_export.read_bytes()
        protected = subprocess.run(single, env=env, capture_output=True, timeout=40)
        assert protected.returncode != 0 and first_export.read_bytes() == before_overwrite
        assert not list(output.glob("*.tmp"))
        report = {"reviewed": len(data["files"]), "verified": len(list(output.glob("masked-*.png"))),
                  "resumed_after": interrupted, "retried_failures": 1, "originals_preserved": len(originals),
                  "would_overwrite_blocked": True, "wall_seconds": round(time.monotonic()-before, 2)}
        (ART / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
