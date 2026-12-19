"""Measure real five-file upload, OCR, review and ZIP export plus queue behavior."""
import argparse
import asyncio
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import threading
import time
from zipfile import ZipFile
import zlib

import httpx
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import expect, sync_playwright
import psutil

from benchmark_image_masking_phase3a import quantile
from image_masking_fixture import BASE, ROOT, document, session

ART = Path(os.getenv("MASKING_CAPACITY_ARTIFACTS", ROOT / ".local-runtime/image-masking/phase3a-capacity"))


def runtime_pids(log):
    pids = [int(pid) for pid in re.findall(r"Started server process \[(\d+)\]", log.read_text(errors="replace"))]
    return dict(zip(("ocr", "gateway"), pids[:2], strict=True))


class Memory:
    def __init__(self, pids):
        self.processes = {name: psutil.Process(pid) for name, pid in pids.items()}
        self.stopped = threading.Event()
        self.peak = {}
        self.start = self.sample()
        self.thread = threading.Thread(target=self.track, daemon=True)

    def sample(self):
        result = {name: proc.memory_info().rss for name, proc in self.processes.items()}
        browser = 0
        for proc in psutil.Process().children(recursive=True):
            try:
                if proc.name().lower() in {"msedge.exe", "chrome.exe", "chromium"}:
                    browser += proc.memory_info().rss
            except psutil.Error:
                continue
        if browser:
            result["browser_total_rss"] = browser
        return result

    def track(self):
        while not self.stopped.is_set():
            try:
                for name, rss in self.sample().items():
                    self.peak[name] = max(self.peak.get(name, 0), rss)
            except psutil.Error:
                pass
            self.stopped.wait(.15)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stopped.set()
        self.thread.join()

    def metrics(self):
        mib = lambda values: {key: round(value/1048576, 1) for key, value in values.items()}
        return {"start_mib": mib(self.start), "peak_mib": mib(self.peak), "after_mib": mib(self.sample())}


def capacity_fixture(path, target, index):
    import random

    height, width = 3000, 4000
    image = Image.new("RGB", (width, height), "white")
    font = ImageFont.truetype(os.getenv("MASKING_TEST_FONT", "malgun.ttf"), 122)
    text = ImageDraw.Draw(image)
    text.text((160, 110), f"Capacity test document {index}", font=font, fill="#161c2a")
    text.text((160, 320), "예금주", font=font, fill="#161c2a")
    text.text((950, 320), "가상인", font=font, fill="#161c2a")
    text.text((160, 545), "계좌번호", font=font, fill="#161c2a")
    text.text((950, 545), f"419-002-770{index}", font=font, fill="#161c2a")
    rows = int(target*.82)//(width*3)
    noise = random.Random(index).randbytes(width*rows*3)
    image.paste(Image.frombytes("RGB", (width, rows), noise), (0, height-rows))
    stream = io.BytesIO()
    image.save(stream, format="PNG", compress_level=1)
    data = stream.getvalue()
    # The real IDAT accounts for most bytes. A valid ignored private ancillary
    # chunk sets the wire size precisely, independent of zlib version.
    padding = target-len(data)-12
    if padding < 0:
        raise RuntimeError(f"capacity fixture needs {len(data)} bytes for target {target}")
    chunk = b"ruSt" + bytes(padding)
    with path.open("wb") as file:
        file.write(data[:-12])
        file.write(struct.pack(">I", padding))
        file.write(chunk)
        file.write(struct.pack(">I", zlib.crc32(chunk)))
        file.write(data[-12:])
    return {"file_bytes": path.stat().st_size, "idat_container_bytes": len(data), "pixels": width*height}


def browser_capacity(pids, folder):
    with session() as api:
        caps = api.get("/api/image-masking/capabilities").json()
    limit = caps["max_batch_bytes"]
    first_bytes = caps["max_file_bytes"]-1024
    rest_bytes = (limit-first_bytes)//4-1024
    paths = [folder / f"capacity-{i+1}.png" for i in range(5)]
    fixtures = [capacity_fixture(file, first_bytes if i == 0 else rest_bytes, i) for i, file in enumerate(paths)]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.getenv("MASKING_BROWSER_EXE"))
        page = browser.new_page(viewport={"width": 1570, "height": 1030}, accept_downloads=True)
        page.goto(BASE)
        page.get_by_role("button", name="User 1", exact=False).click()
        page.locator("nav").get_by_role("link", name="AI Image Masking", exact=False).click()
        results = []
        def capture(response):
            if response.url.endswith("/api/image-masking/detect") and response.ok:
                data = response.json()["data"]
                assert {"account_number","person_name"} <= {r["category"] for r in data["regions"]}
                results.append({key: data[key] for key in ("queue_ms", "decode_ms", "ocr_ms", "rules_ms", "elapsed_ms")})

        page.on("response", capture)
        with Memory(pids) as monitor:
            start = time.monotonic()
            page.get_by_label("이미지 업로드").set_input_files([str(p) for p in paths])
            expect(page.locator(".im-file")).to_have_count(5, timeout=90000)
            button = page.get_by_role("button", name="자동 마스킹")
            expect(button).to_be_enabled(timeout=90000)
            upload_s = time.monotonic()-start
            button.click()
            expect(page.locator(".im-file").filter(has_text="완료")).to_have_count(5, timeout=180000)
            detection_s = time.monotonic()-start-upload_s
            review_start = time.monotonic()
            for path in paths:
                page.locator(".im-file-pick").filter(has_text=path.name).click()
                page.get_by_label("영역과 탐지 상태를 검토했습니다.").check(timeout=45000)
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path=str(ART / "max-batch.png"), full_page=True)
            zip_start = time.monotonic()
            with page.expect_download(timeout=180000) as pending:
                page.get_by_role("button", name="전체 ZIP 다운로드").click()
            target = folder / "batch.zip"
            pending.value.save_as(target)
            zip_s = time.monotonic()-zip_start
            total_s = time.monotonic()-start
            page.get_by_role("button", name="전체 초기화").click()
            expect(page.locator(".im-file")).to_have_count(0)
        time.sleep(.3)
        memory = monitor.metrics()
        browser.close()
    assert len(results) == 5
    with ZipFile(target) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        assert len(manifest["files"]) == 5 and bundle.testzip() is None
        for item in manifest["files"]:
            raw = bundle.read(item["name"])
            assert hashlib.sha256(raw).hexdigest() == item["sha256"]
            with Image.open(io.BytesIO(raw)) as img:
                assert img.mode == "RGB" and img.width*img.height == 12000000 and not img.info and not img.getexif()
    return {"fixtures": fixtures, "total_bytes": sum(item["file_bytes"] for item in fixtures),
            "upload_prepare_s": round(upload_s, 2), "detect_s": round(detection_s, 2),
            "review_s": round(zip_start-review_start, 2), "zip_s": round(zip_s, 2), "total_s": round(total_s, 2),
            "zip_bytes": target.stat().st_size, "per_image": results, "memory": memory}


async def queue_capacity(pids):
    inputs = []
    for index in range(10):
        with Image.open(io.BytesIO(document())) as image:
            edited = image.copy()
            edited.putpixel((0,0), (index, 0, 0))
            stream = io.BytesIO()
            edited.save(stream, format="PNG")
            inputs.append(stream.getvalue())
    async with httpx.AsyncClient(base_url=BASE, timeout=75, trust_env=False) as first, \
            httpx.AsyncClient(base_url=BASE, timeout=75, trust_env=False) as second:
        for client, user in ((first, "user1"), (second, "user2")):
            (await client.post("/api/auth/dev-login", json={"user_id": user})).raise_for_status()

        async def send(client, raw):
            start = time.monotonic()
            response = await client.post("/api/image-masking/detect",
                files={"file": ("upload", raw, "image/png")},
                data={"policy_id": "policy.default", "settings": '{"mode":"balanced"}'})
            return {"status": response.status_code, "ms": round(1000*(time.monotonic()-start)),
                    "queue_ms": int(response.headers.get("X-Masking-Queue-Ms", "0"))}

        report = []
        for count in [1, 2, 5, 10, 10]:
            with Memory(pids) as monitor:
                responses = await asyncio.gather(*(send(first if i%2 == 0 else second, inputs[i]) for i in range(count)))
            good = [row for row in responses if row["status"] == 200]
            report.append({"parallel": count, "success": len(good), "failures": count - len(good), "responses": responses,
                           "p50_ms": quantile([r["ms"] for r in good], .5), "p95_ms": quantile([r["ms"] for r in good], .95),
                           "queue_p95_ms": quantile([r["queue_ms"] for r in good], .95), "memory": monitor.metrics()})
        return report


def malformed_cases():
    with session() as api:
        def status(raw, mime):
            return api.post("/api/image-masking/detect", files={"file": ("upload", raw, mime)},
                data={"policy_id": "policy.default", "settings": '{"mode":"balanced"}'}).status_code

        huge = io.BytesIO()
        Image.new("1", (4001,3000)).save(huge, format="PNG")
        cases = {"corrupt": status(b"broken", "image/png"), "unsupported_mime": status(document(), "application/pdf"),
                 "spoofed_image_mime": status(document(), "image/jpeg"), "pixel_limit": status(huge.getvalue(), "image/png")}
        assert cases == {"corrupt": 422, "unsupported_mime": 415, "spoofed_image_mime": 422, "pixel_limit": 422}
        return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--part", choices=["queue", "batch", "all"], default="all")
    args = parser.parse_args()
    ART.mkdir(parents=True, exist_ok=True)
    pids = runtime_pids(args.log)
    report = {"limits": malformed_cases()}
    if args.part in ("queue", "all"):
        report["queue"] = asyncio.run(queue_capacity(pids))
        (ART / "queue.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.part in ("batch", "all"):
        with tempfile.TemporaryDirectory(prefix="masking-capacity-") as temp:
            report["browser_max_batch"] = browser_capacity(pids, Path(temp))
    (ART / f"{args.part}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
