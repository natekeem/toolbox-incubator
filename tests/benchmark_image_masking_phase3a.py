"""Real OCR paired evaluation for Phase 3A. All images and annotations are synthetic."""
import asyncio
from collections import Counter, defaultdict
import io
import json
import os
import math
import subprocess
import sys
import time
import types

from PIL import Image, ImageChops

from benchmark_image_masking_phase3 import DOCS, EXTRA, KIT, ROOT, STANDARD, area, drawing, mask


TEMPLATES = DOCS + [
    ("development", "id", "SYNTHETIC ID CARD", [
        ("성명", "이합성", "person_name"), ("주민등록번호", ("000000", "-1000000"), "identity_number")]),
    ("development", "messenger", "Synthetic inbox", [
        ("Email", "chat@example.test", "email"), ("고객명", "장가상", "person_name")]),
    ("development", "spreadsheet", "Synthetic spreadsheet", [
        ("Account No", "300 002 7701", "account_number"), ("Phone", "010-0000-7575", "phone")]),
    ("development", "source-code", "Synthetic settings and tokens", [
        ("Network", "198.51.100.31", "ip_address"), ("Auth", "token=DEMO_372", "credential")]),
]


def transformed(case, style):
    raw, expected = drawing(case)
    from app.services.image_masking import decode

    image = decode(raw)
    fields = []
    for category, values in expected:
        gt = mask(image.size, [bbox for _, bbox in values])
        fields.append((category, " ".join(text for text, _ in values), gt))
    if style == 1:
        angle = 5
    elif style == 2:
        angle = -4
    else:
        angle = 0
    factor = .65 if style == 3 else .84 if style == 4 else 1
    if factor != 1:
        size = (round(image.width*factor), round(image.height*factor))
        image = image.resize(size, Image.Resampling.LANCZOS)
        fields = [(cat, text, gt.resize(size)) for cat, text, gt in fields]
    if angle:
        image = image.rotate(angle, expand=True, fillcolor="white", resample=Image.Resampling.BICUBIC)
        fields = [(cat, text, gt.rotate(angle, expand=True, fillcolor=0)) for cat, text, gt in fields]
    output = io.BytesIO()
    if style == 4:
        exif = Image.Exif()
        exif[274] = 6
        image.transpose(Image.Transpose.ROTATE_90).save(output, format="JPEG", quality=69, exif=exif)
    else:
        image.save(output, format="PNG")
    return output.getvalue(), fields


HOLDOUT_VALUES = {
    "person_name": ("도합성", "Avery Sample"), "address": (("합성시 검증구", "검증길 307"),)*2,
    "account_number": (("716-099", "781-23"), "760 118 0027"), "phone": ("010-0000-8891", "010-0000-3764"),
    "identity_number": (("000000", "-2000000"), "000000-3000000"),
    "diagnosis": ("평가용 합성 증상", "Synthetic condition"), "patient_id": ("DEMO-P41", "DEMO-Q95"),
    "disease_code": ("Z73.0", "J89.2"), "email": ("first@example.test", "second@example.test"),
    "ip_address": ("192.0.2.192", "198.51.100.52"), "credential": ("token=HOLDOUT_SYNTH_41", "secret=HOLDOUT_SYNTH_95"),
}


def holdout_case(case, index):
    split, name, title, fields = case
    alternatives = []
    for label, value, category in fields:
        other = HOLDOUT_VALUES.get(category, (value, value))[index]
        if isinstance(value, str) and isinstance(other, tuple):
            other = " ".join(other)
        if isinstance(value, tuple) and isinstance(other, str):
            other = tuple(other.split(" ", 1)) if " " in other else (other,)
        alternatives.append((label, other, category))
    return split, name, title + " B", alternatives


def dataset():
    for style in range(5):
        for case in TEMPLATES:
            split = "development" if style in (0, 1, 3) else "holdout"
            sample = holdout_case(case, (style//2)-1) if split == "holdout" else case
            yield split, case[1], f"{case[1]}-{style}", *transformed(sample, style)


def engine_at(ref):
    """Load the pinned Phase 3 source so both engines receive the same real OCR blocks."""
    def load(path, name):
        source = subprocess.check_output(["git", "show", f"{ref}:liteidp/masking-kit/app/services/{path}.py"], cwd=ROOT)
        module = types.ModuleType(name)
        exec(compile(source, f"{ref}:{path}", "exec"), module.__dict__)
        return module

    name = "app.services.masking_layout"
    current = sys.modules[name]
    sys.modules[name] = load("masking_layout", name)
    try:
        return load("image_masking", "phase3_baseline").MaskingEngine
    finally:
        sys.modules[name] = current


def counts(image_size, fields, regions):
    expected = Image.new("1", image_size)
    actual = mask(image_size, [r["bbox"] for r in regions])
    by_category = {category: mask(image_size, [r["bbox"] for r in regions if r["category"] == category])
                   for category, _, _ in fields}
    result = Counter(documents=1, fields=len(fields))
    for category, _, region in fields:
        expected = ImageChops.logical_or(expected, region)
        covered = area(ImageChops.logical_and(region, by_category[category]))
        complete = covered == area(region)
        result["strict"] += complete
        result["partial"] += 0 < covered < area(region)
        result["standard"] += category in STANDARD
        result["standard_strict"] += complete and category in STANDARD
    result["complete"] = result["strict"] == result["fields"]
    result["sensitive_pixels"] = area(expected)
    result["covered_pixels"] = area(ImageChops.logical_and(expected, actual))
    result["outside_pixels"] = area(actual) - result["covered_pixels"]
    result["normal_pixels"] = image_size[0]*image_size[1] - area(expected)
    return result


def summarize(records):
    counts = sum(records, Counter())
    pct = lambda a, b: round(100*counts[a]/max(1, counts[b]), 2)
    return {**counts, "field_recall_pct": pct("strict", "fields"),
            "pixel_coverage_pct": pct("covered_pixels", "sensitive_pixels"),
            "partial_pct": pct("partial", "fields"), "documents_complete_pct": pct("complete", "documents"),
            "normal_masking_pct": pct("outside_pixels", "normal_pixels")}


def quantile(values, ratio):
    return round(sorted(values)[math.ceil(len(values)*ratio)-1])


async def evaluate():
    sys.path.insert(0, str(KIT))
    import psutil
    from app.models.image_masking import DetectionSettings, Policy, Rule
    from app.services.image_masking import MaskingEngine, decode
    from app.services.masking_providers import PaddleProvider

    shared = None
    if os.getenv("MASKING_BENCH_SHARED_CORE") == "1":
        sys.path.insert(0, str(ROOT / "tool-box-ad"))
        from app.services.shared_image_core import analyze_image_blocks
        shared = analyze_image_blocks

    baseline = engine_at("2c40d30")
    provider = PaddleProvider()
    policy = Policy(enable_text_llm=False, rules=[Rule(id=rid, type="keyword", category=rid, values=[sample])
                                                   for rid, sample in EXTRA])
    settings = DetectionSettings(mode="balanced", medical_layout=True)
    results = []
    groups = defaultdict(lambda: {"before": [], "after": []})
    process = psutil.Process()
    peak = 0

    async def sample(split, name, label, raw, fields):
        nonlocal peak
        start = time.monotonic()
        image = decode(raw)
        blocks = await provider.recognize(image)
        ocr_ms = round(1000*(time.monotonic()-start))

        class CachedOCR:
            async def recognize(self, image):
                return blocks

        v2 = dict(policy.model_dump(), version="2.0") if shared else None
        now = await MaskingEngine(CachedOCR(), shared=shared).run(raw, policy, False, settings, shared_policy=v2)
        before = await baseline(CachedOCR()).run(raw, policy, False, settings)
        record = {key: counts(image.size, fields, result["regions"]) for key, result in (("before", before), ("after", now))}
        for group in (split, f"{split}/{name}"):
            for key in record:
                groups[group][key].append(record[key])
        memory = process.memory_info()
        peak = max(peak, getattr(memory, "peak_wset", memory.rss))
        results.append({"split": split, "name": label, **record, "ocr_ms": ocr_ms, "pipeline_ms": ocr_ms+now["elapsed_ms"]})

    try:
        for case in DOCS:
            raw, fields = transformed(case, 0)
            await sample("phase3_regression", case[1], case[1], raw, fields)
        for row in dataset():
            await sample(*row)
    finally:
        provider.executor.shutdown()
    latencies = [row["pipeline_ms"] for row in results[1:]]
    return {"documents": len(results), "p50_ms": quantile(latencies, .50), "p95_ms": quantile(latencies, .95),
            "peak_mib": round(peak/1048576, 1),
            "groups": {group: {key: summarize(rows) for key, rows in pieces.items()} for group, pieces in groups.items()},
            "results": results}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(evaluate()), ensure_ascii=False, indent=2))
