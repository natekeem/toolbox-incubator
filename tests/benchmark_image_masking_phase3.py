"""Synthetic image-only evaluation using real PaddleOCR. No OCR text is written to disk."""
import asyncio
from collections import Counter
from difflib import SequenceMatcher
import io
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time

from PIL import Image, ImageChops, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "liteidp/masking-kit"

# Each field carries source text and its independently drawn ground truth rectangle.
# These fixtures are generated here for this benchmark and contain synthetic identifiers.
DOCS = [
    ("development", "bank", "가상 은행 거래내역", [
        ("예금주", "오가상", "person_name"), ("계좌번호", "919 7001 0023", "account_number"),
        ("연락처", "010-0000-0000", "phone")]),
    ("development", "medical", "가상 병원 진단서", [
        ("환자명", "이가상", "person_name"), ("환자번호", "P-DEMO-91", "patient_id"),
        ("진단명", "합성 평가 증상", "diagnosis"), ("질병코드", "Z00.0", "disease_code")]),
    ("development", "meeting", "Synthetic meeting notes", [
        ("고객명", "단가상", "person_name"), ("Email", "notes@example.test", "email")]),
    ("development", "config", "Synthetic application settings", [
        ("Server", "192.0.2.14", "ip_address"), ("Config", "api_key: DEMO_CONFIG", "credential")]),
    ("holdout", "bank-split", "합성 금융 거래 확인", [
        ("계좌번호", ("883-105", "338-11"), "account_number"), ("예금주", "나가상 님", "person_name")]),
    ("holdout", "medical-rotated", "합성 의료 확인서", [
        ("환자명", "다가상", "person_name"), ("주소", ("가상시 시험구", "가상로 100"), "address"),
        ("연락처", "010-0000-0199", "phone"), ("질병코드", "J99.8", "disease_code")]),
    ("holdout", "mail", "Synthetic mail capture", [
        ("From", "referral@example.test", "email"), ("Full Name", "Casey Example", "person_name")]),
    ("holdout", "report", "Synthetic status report", [
        ("고객명", "가가상", "person_name"), ("대상주소", "198.51.100.45", "ip_address")]),
    ("holdout", "equipment", "Synthetic equipment log", [
        ("Source", "203.0.113.17", "ip_address"), ("Auth", "token=EQUIP_DEMO", "credential"),
        ("Tool", "ETCH-DEMO-09", "synthetic.equipment")]),
    ("holdout", "process-table", "Synthetic process worksheet", [
        ("Recipe", "RF-DEMO-71", "synthetic.recipe"), ("Operator", "가상 테스트", None),
        ("Event", "test sequence 147", None)]),
    ("holdout", "mes", "Synthetic MES capture", [
        ("Account No", "623-001-8840", "account_number"), ("Tool", "ETCH-DEMO-09", "synthetic.equipment")]),
    ("holdout", "terminal-lowres", "Synthetic terminal capture", [
        ("Gateway", "198.51.100.33", "ip_address"), ("Session", "secret=DEMO_TERM", "credential")]),
    ("final_holdout", "bank-declaration", "합성 송금 확인증", [
        ("수취인", "모가상", "person_name"), ("계좌번호", ("702-002", "099-314"), "account_number"),
        ("주민등록번호", "000000-1000000", "identity_number")]),
    ("final_holdout", "clinic-followup", "Synthetic appointment note", [
        ("Patient Name", "Jordan Example", "person_name"), ("ICD-10", "Z99.1", "disease_code"),
        ("Phone", "010-0000-7050", "phone")]),
    ("final_holdout", "mixed-email", "가상 업무용 이메일", [
        ("Sender", "team@example.test", "email"), ("Account No", "104-020-1885", "account_number"),
        ("Gateway", "192.0.2.137", "ip_address")]),
]
EXTRA = [("synthetic.equipment", "ETCH-DEMO-09"), ("synthetic.recipe", "RF-DEMO-71")]
STANDARD = {"phone", "email", "identity_number", "ip_address"}


def drawing(case):
    _, name, title, rows = case
    res = .65 if name.endswith("lowres") else 1
    image = Image.new("RGB", (int(1040*res), int(120+len(rows)*85*res)), "#ffffff")
    font = ImageFont.truetype(os.getenv("MASKING_TEST_FONT", "malgun.ttf"), int(38*res))
    draw = ImageDraw.Draw(image)
    expected = []

    def text(x, y, content):
        coords = draw.textbbox((x, y), content, font=font)
        draw.text((x, y), content, font=font, fill="#162033")
        return coords

    text(28, 16, title)
    for i, (caption, value, category) in enumerate(rows):
        y = 86 + int(i*85*res)
        use_columns = name in {"process-table", "mes"} and i < 2
        if use_columns:
            x = 25+i*480
            y = 95
            text(x, y, caption)
            values = [value]
            boxes = [text(x, y+53, value)]
        else:
            x = int(380*res)
            text(28, y, caption)
            values = value if isinstance(value, tuple) else [value]
            boxes = [text(x, y+int(pos*39*res), phrase) for pos, phrase in enumerate(values)]
        if category:
            expected.append((category, list(zip(values, boxes))))
    stream = io.BytesIO()
    if name.endswith("rotated"):
        exif = Image.Exif()
        exif[274] = 6
        image.transpose(Image.Transpose.ROTATE_90).save(stream, format="JPEG", quality=90, exif=exif)
    else:
        image.save(stream, format="PNG")
    return stream.getvalue(), expected


def mask(size, boxes):
    result = Image.new("1", size)
    draw = ImageDraw.Draw(result)
    for x, y, right, bottom in boxes:
        draw.rectangle((x, y, right-1, bottom-1), fill=1)
    return result


def area(image):
    return sum(count for count, value in image.getcolors(256) if value)


def measurements(size, fields, regions):
    expected = mask(size, [b for _, values in fields for _, b in values])
    actual = mask(size, [r["bbox"] for r in regions])
    tp = area(ImageChops.logical_and(expected, actual))
    counts = Counter(fields=len(fields), expected_px=area(expected), mask_px=area(actual), covered_px=tp)
    counts["standard_fields"] = sum(category in STANDARD for category, _ in fields)
    matched = set()
    for category, values in fields:
        field = mask(size, [b for _, b in values])
        candidates = [i for i, r in enumerate(regions) if r["category"] == category
                      and area(ImageChops.logical_and(field, mask(size, [r["bbox"]]))) > 0]
        matched.update(candidates)
        typed = mask(size, [regions[i]["bbox"] for i in candidates])
        covered = area(ImageChops.logical_and(field, typed))
        complete = covered == area(field)
        counts["strict"] += complete
        counts["standard_strict"] += complete and category in STANDARD
        counts["partial_fields"] += 0 < covered < area(field)
    counts["regions"] = len(regions)
    counts["matching_regions"] = len(matched)
    counts["complete_documents"] = counts["strict"] == counts["fields"]
    return counts


def phase_metrics(rows):
    totals = sum((row for row in rows), Counter())
    percent = lambda num, den: round(100*totals[num]/max(1, totals[den]), 2)
    return {**totals, "strict_recall_pct": percent("strict", "fields"),
            "standard_strict_recall_pct": percent("standard_strict", "standard_fields"),
            "region_precision_pct": percent("matching_regions", "regions"),
            "pixel_coverage_pct": percent("covered_px", "expected_px"),
            "partial_fields_pct": percent("partial_fields", "fields"),
            "false_positive_px": totals["mask_px"]-totals["covered_px"],
            "fully_masked_documents_pct": round(100*totals["complete_documents"]/len(rows), 2)}


def baseline_regions(blocks, rules, size, padding, spans):
    # Mirrors Phase 2 block order, text join, rule evaluation and bounding geometry.
    text = "\n".join(block.text for block in blocks)
    hits = spans(text, rules)
    offsets = 0
    regions = []
    for block in blocks:
        end = offsets + len(block.text)
        for category in sorted({category for a, z, _, category in hits if a < end and z > offsets}):
            x, y, right, bottom = block.bbox
            regions.append({"category": category, "bbox": [max(0, x-padding), max(0, y-padding),
                            min(size[0], right+padding), min(size[1], bottom+padding)]})
        offsets = end + 1
    return regions


async def evaluate():
    sys.path.insert(0, str(KIT))
    import psutil
    from app.models.image_masking import DetectionSettings, Policy, Rule
    from app.services.image_masking import MaskingEngine, decode
    from app.services.masking_providers import PaddleProvider
    from app.services.masking_rules import BUILTINS, spans

    paddle = PaddleProvider()
    policy = Policy(enable_text_llm=False, rules=[Rule(id=rid, type="keyword", category=rid, values=[sample])
                                                   for rid, sample in EXTRA])
    settings = DetectionSettings(mode="balanced", medical_layout=True)
    groups = {split: {"baseline": [], "phase3": []} for split in ("development", "holdout", "final_holdout")}
    process = psutil.Process()
    peak = process.memory_info().rss
    cases = []
    ocr_times = []
    elapsed_times = []
    try:
        for case in DOCS:
            split, name, _, _ = case
            raw, fields = drawing(case)
            img = decode(raw)
            start = time.perf_counter()
            blocks = await paddle.recognize(img)
            duration = (time.perf_counter()-start)*1000

            class Cache:
                async def recognize(self, image):
                    return blocks

            new = await MaskingEngine(Cache()).run(raw, policy, False, settings)
            old = baseline_regions(blocks, BUILTINS+policy.rules, img.size, policy.padding_px, spans)
            before = measurements(img.size, fields, old)
            after = measurements(img.size, fields, new["regions"])
            groups[split]["baseline"].append(before)
            groups[split]["phase3"].append(after)
            scores = []
            for _, values in fields:
                for value, box in values:
                    found = [b.text for b in blocks if b.bbox[0] < box[2] and b.bbox[2] > box[0]
                             and b.bbox[1] < box[3] and b.bbox[3] > box[1]]
                    scores.append(max((SequenceMatcher(None, value.casefold(), txt.casefold()).ratio()
                                       for txt in found), default=0))
            memory = process.memory_info()
            peak = max(peak, getattr(memory, "peak_wset", memory.rss))
            cases.append({"split": split, "case": name, "baseline": before, "phase3": after,
                          "ocr_similarity_pct": round(100*statistics.mean(scores), 2),
                          "ocr_ms": round(duration), "pipeline_ms": round(duration+new["elapsed_ms"])})
            ocr_times.append(duration)
            elapsed_times.append(duration+new["elapsed_ms"])
    finally:
        paddle.executor.shutdown()
    aggregate = {split: {mode: phase_metrics(rows) for mode, rows in results.items()} for split, results in groups.items()}
    p95 = lambda data: round(sorted(data)[math.ceil(len(data)*.95)-1])
    return {"evaluation": aggregate, "cases": cases, "ocr_p95_ms": p95(ocr_times[1:]), "pipeline_p95_ms": p95(elapsed_times[1:]),
            "cold_ocr_ms": round(ocr_times[0]), "peak_wset_mib": round(peak/1048576, 1),
            "ocr_mean_similarity_pct": round(statistics.mean(c["ocr_similarity_pct"] for c in cases), 2)}


async def http_burst():
    import httpx

    base = os.environ.get("IMAGE_MASKING_TEST_URL", "http://127.0.0.1:8131")
    inputs = [drawing(case)[0] for case in DOCS[:5]]
    async with httpx.AsyncClient(base_url=base, timeout=40, trust_env=False) as first, \
            httpx.AsyncClient(base_url=base, timeout=40, trust_env=False) as second:
        for client, user in ((first, "user1"), (second, "user2")):
            (await client.post("/api/auth/dev-login", json={"user_id": user})).raise_for_status()

        async def post(client, raw):
            start = time.monotonic()
            response = await client.post("/api/image-masking/detect",
                data={"policy_id": "policy.default", "settings": '{"mode":"balanced","medical_layout":true}'},
                files={"file": ("upload", raw, "image/png")})
            return {"status": response.status_code, "ms": round(1000*(time.monotonic()-start))}

        await post(first, inputs[0])
        output = []
        for count in (1, 2, 5):
            results = await asyncio.gather(*(post(first if i % 2 == 0 else second, inputs[i]) for i in range(count)))
            good = [row["ms"] for row in results if row["status"] == 200]
            output.append({"parallel": count, "responses": results, "successful_p95_ms": max(good, default=None),
                           "failures": count-len(good)})
        return output


if __name__ == "__main__":
    print(json.dumps(asyncio.run(http_burst() if "--http" in sys.argv else evaluate()), indent=2))
