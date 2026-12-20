"""Phase 3D local quality review using valid synthetic files and sampled process RSS."""
import argparse
import asyncio
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".local-runtime/phase3d-review"
CLI = ROOT / "tool-box-ad/skills/text-masking/mask_text.py"
EMAIL = "reviewer@example.test"


def children_rss(process, psutil):
    try:
        processes = [process, *process.children(recursive=True)]
    except psutil.Error:
        return 0
    values = []
    for child in processes:
        try:
            values.append(child.memory_info().rss)
        except psutil.Error:
            pass
    return sum(values)


def rss_execute(args, psutil):
    start = time.monotonic()
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8") as child:
        process = psutil.Process(child.pid)
        peak = 0
        while child.poll() is None:
            peak = max(peak, children_rss(process, psutil))
            time.sleep(.025)
        _, error = child.communicate()
        if child.returncode:
            # The harness generates only test data. Keep the archived evidence payload-free.
            raise RuntimeError(f"CLI status={child.returncode}; stderr_present={bool(error)}")
    return {"peak_sampled_rss_mib": round(peak/1048576, 2), "wall_s": round(time.monotonic()-start, 2)}


def fixtures(path, size):
    note = "Public synthetic review notes, with approved neutral content. " * 64
    count = max(1, size//len(note))
    if path.suffix == ".csv":
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["note", "contact"])
            for i in range(count):
                writer.writerow([note, EMAIL if i in (0,count-1) else "Public"])
        return count
    if path.suffix == ".json":
        rows = [{"note": note, "contact": EMAIL if i in (0,count-1) else "Public"} for i in range(count)]
        path.write_text(json.dumps(rows), encoding="utf-8")
        return count
    # Place the editorial fixture across the runtime's literal 65,536-character input boundary.
    start = 65536-len(EMAIL)//2
    with path.open("w", encoding="utf-8") as file:
        file.write(("Synthetic public record, " * 4000)[:start-1] + "," + EMAIL + ", end marker\n")
        for _ in range(max(0, count-17)):
            file.write(note + "\n")
    return None


def validate(path, count):
    text = path.read_text(encoding="utf-8")
    assert EMAIL not in text
    if path.suffix == ".csv":
        rows = list(csv.reader(text.splitlines()))
        assert rows[0] == ["note", "contact"] and len(rows)-1 == count
        assert all(len(row) == 2 and row[0].startswith("Public synthetic review notes") for row in rows[1:])
    elif path.suffix == ".json":
        rows = json.loads(text)
        assert len(rows) == count
        assert all(set(row) == {"note", "contact"} and row["note"].startswith("Public synthetic review notes") for row in rows)
    else:
        assert ", end marker" in text and text.startswith("Synthetic public record")


def runtime(mib, psutil_site):
    if psutil_site:
        sys.path.append(str(psutil_site))
    import psutil

    report = {}
    with tempfile.TemporaryDirectory(prefix="phase3d-rss-") as tmp:
        root = Path(tmp)
        for extension in ("txt", "csv", "json"):
            path, output, manifest = root/f"input.{extension}", root/f"output.{extension}", root/f"{extension}.manifest.json"
            count = fixtures(path, mib*1048576)
            with path.open("rb") as file:
                before = hashlib.file_digest(file, "sha256").hexdigest()
            result = rss_execute([sys.executable, str(CLI), "mask", str(path), str(output), "--reviewed",
                                  "--manifest", str(manifest)], psutil)
            with path.open("rb") as file:
                assert hashlib.file_digest(file, "sha256").hexdigest() == before
            validate(output, count)
            assert manifest.exists() and not list(root.glob(".tb_mask_*.tmp"))
            report[extension] = {**result, "input_bytes": path.stat().st_size, "source_preserved": True,
                                 "structure_or_boundary_verified": True}
    return report


def text_key(text):
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def skeleton(row):
    text = row["text"]
    for span in sorted(row["ground_truth_spans"], key=lambda s: s["start"], reverse=True):
        text = text[:span["start"]] + "<" + span["category"] + ">" + text[span["end"]:]
    return re.sub(r"\d+", "#", text_key(text))


async def quality():
    sys.path.insert(0, str(ROOT))
    import benchmarks.run_phase3_benchmark as benchmark

    dev, holdout, legacy = (benchmark._load_jsonl(path) for path in (
        benchmark.DEV_OUT, benchmark.HOLDOUT_OUT, benchmark.SEMI_232_PATH))
    dev_text, holdout_text, legacy_text = ({text_key(r["text"]) for r in rows} for rows in (dev, holdout, legacy))
    dev_shapes = {skeleton(r) for r in dev}
    holdout_shapes = {skeleton(r) for r in holdout}
    policy = benchmark.PolicySpecV2(policy_version="3.0.0", enable_default_pii=True,
                                    enable_text_llm=False, rules=benchmark._atomic_deterministic_rules())
    prior_policy = benchmark.PolicySpecV2(enable_default_pii=True, enable_text_llm=False,
                                         rules=benchmark._pack_rules_v2({"regex", "keyword", "context"}))
    output = {}
    for name, rows, selected in (("legacy", legacy, prior_policy), ("dev", dev, policy), ("holdout", holdout, policy)):
        result = await benchmark._evaluate_dataset_async(name, rows, selected, mode="balanced")
        output[name] = {k: result[k] for k in ("metrics", "target_tiers") if k in result}
    output["split_audit"] = {
        "sizes": {"dev": len(dev), "holdout": len(holdout), "legacy": len(legacy)},
        "exact_after_normalization_dev_vs_holdout": len(dev_text & holdout_text),
        "exact_after_normalization_legacy_vs_holdout": len(legacy_text & holdout_text),
        "shared_redacted_skeletons": len(dev_shapes & holdout_shapes),
        "holdout_rows_with_dev_skeleton": sum(skeleton(row) in dev_shapes for row in holdout),
    }
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("part", choices=["runtime", "quality"])
    parser.add_argument("--mib", type=int, default=16)
    parser.add_argument("--psutil-site", type=Path)
    args = parser.parse_args()
    report = runtime(args.mib, args.psutil_site) if args.part == "runtime" else asyncio.run(quality())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/f"{args.part}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
