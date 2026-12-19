"""Synthetic test document. No OCR transcripts or image data go into logs."""
import io
import json
import os
from contextlib import contextmanager
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "tests/fixtures/image_masking_policy.json"
LINES = ["가상문서", "DEMO-2048", "MEMO sample wafer", "LOT yield 87%", "PUBLIC"]
BASE = os.getenv("IMAGE_MASKING_TEST_URL", "http://127.0.0.1:8121")


def document():
    image = Image.new("RGB", (900, 580), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(os.environ.get("MASKING_TEST_FONT", "malgun.ttf"), 42)
    for i, line in enumerate(LINES):
        draw.text((50, 30 + i * 105), line, fill="#162033", font=font)
    stream = io.BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Comment", "SYNTHETIC-METADATA")
    image.save(stream, format="PNG", pnginfo=metadata)
    return stream.getvalue()


@contextmanager
def session():
    with httpx.Client(base_url=BASE, trust_env=False, timeout=180) as client:
        client.post("/api/auth/dev-login", json={"user_id": "user1"}).raise_for_status()
        yield client


def detect(client, raw, option="policy.default"):
    mime = "image/webp" if raw.startswith(b"RIFF") else "image/png"
    response = client.post("/api/image-masking/detect", files={"file": ("fixture", raw, mime)},
                           data={"policy_id": option})
    response.raise_for_status()
    return response.json()["data"]


if __name__ == "__main__":
    with session() as client:
        result = detect(client, document())
        print(result["status"], result["warnings"], [(r["rule_ids"], r["bbox"]) for r in result["regions"]])
