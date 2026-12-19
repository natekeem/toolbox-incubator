"""Exercise the actual local runtime on synthetic TXT input at selectable sizes."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tool-box-ad"))
from services.large_file_runtime import execute_and_verify_local_file, STREAM_CHUNK_CHARS
from services.masking_core.types import PolicySpecV2

MARKER = b"boundary-contact@example.test"


def run(mib):
    if os.getenv("MASKING_PSUTIL_SITE"):
        sys.path.append(os.environ["MASKING_PSUTIL_SITE"])
    import psutil

    size = mib*1048576
    with tempfile.TemporaryDirectory(prefix="tb-phase3c-runtime-") as temp:
        root = Path(temp)
        source, output = root/"input.txt", root/"output.txt"
        position = STREAM_CHUNK_CHARS - len(MARKER)//2
        with source.open("wb") as file:
            pre = (b"Public operational summary: synthetic material remains available.\n" * 2000)[:position-1]
            file.write(pre + b" " + MARKER + b" safe boundary sentinel\n")
            block = b"Public operational summary: accepted synthetic record.\n" * 19000
            while size-file.tell() >= len(block):
                file.write(block)
            file.write(block[:size-file.tell()])
        proc = psutil.Process()
        sample_interval = 16*1048576
        heap_peak = 0
        next_sample = sample_interval
        sampling = True
        tracemalloc.start()

        def progress(processed, _):
            nonlocal heap_peak, next_sample, sampling
            if sampling:
                heap_peak = max(heap_peak, tracemalloc.get_traced_memory()[1])
                tracemalloc.stop()
                sampling = False
            elif processed >= next_sample:
                tracemalloc.start()
                sampling = True
                next_sample += sample_interval

        start = time.monotonic()
        try:
            results = execute_and_verify_local_file(source, output, PolicySpecV2(enable_text_llm=False),
                {"encoding": "utf-8", "detected_format": "txt"}, progress_callback=progress)
        finally:
            if tracemalloc.is_tracing():
                tracemalloc.stop()
        elapsed = time.monotonic()-start
        with output.open("rb") as file:
            first = file.read(2*STREAM_CHUNK_CHARS)
        assert MARKER not in first and b"safe boundary sentinel" in first
        assert results["verified_clean"] and results["detection_count"] >= 1 and source.stat().st_size == size
        memory = proc.memory_info()
        return {"mib": mib, "elapsed_s": round(elapsed,2), "throughput_mib_s": round(mib/elapsed,3),
                "verification_s": results["verification_ms"]/1000,
                "peak_rss_mib": round(getattr(memory,"peak_wset",memory.rss)/1048576,2),
                "sampled_python_heap_peak_mib": round(heap_peak/1048576,2),
                "chunk_boundary_verified": True, "output_bytes": results["output_bytes"]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mib", type=int)
    args = ap.parse_args()
    print(json.dumps(run(args.mib), indent=2), flush=True)
