"""Unit, integration, security, and regression tests for Phase 2 Policy Packs, Dataset, and 4-Mode Benchmark Runner."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import subprocess
import sys
import threading
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tool-box-ad") not in sys.path:
    sys.path.insert(0, str(ROOT / "tool-box-ad"))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import local_semantic_llm_server  # noqa: E402
from benchmarks.build_synthetic_dataset import build_all_cases  # noqa: E402
from benchmarks.policy_pack_loader import (  # noqa: E402
    compile_pack_to_v1_policy,
    load_policy_pack,
    verify_pack_deterministic_unit_tests,
)
from benchmarks.run_policy_benchmark import (  # noqa: E402
    ALL_MODES,
    DEFAULT_DATASET_PATH,
    evaluate_mode,
    load_dataset,
    run_benchmark_suite,
)
from models.masking_policy import Rule  # noqa: E402
from services.masking_rules import MAX_TEXT_LENGTH, spans  # noqa: E402


REQUIRED_10_DOMAINS = {
    "process_recipe",
    "yield_defect",
    "equipment_facility",
    "product_project",
    "unpublished_schedule",
    "quality_capa",
    "production_capacity",
    "customer_supplier",
    "pii_credential",
    "public_technical_general",
}


def _load_kit_policy_model():
    kit_root = ROOT / "liteidp" / "masking-kit"
    if not (kit_root / "app" / "models" / "image_masking.py").is_file():
        kit_root = ROOT.parent.parent / "liteidp" / "masking-kit"
    saved = {k: v for k, v in sys.modules.items() if k == "app" or k.startswith("app.")}
    for k in list(saved.keys()):
        sys.modules.pop(k, None)
    sys.path.insert(0, str(kit_root))
    try:
        spec = importlib.util.spec_from_file_location(
            "kit_models_phase2",
            kit_root / "app" / "models" / "image_masking.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.Policy
    finally:
        if str(kit_root) in sys.path:
            sys.path.remove(str(kit_root))
        for k in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
            sys.modules.pop(k, None)
        sys.modules.update(saved)


def test_policy_pack_compiles_to_frozen_v1_contract_and_passes_unit_tests():
    kit_policy_cls = _load_kit_policy_model()
    pack = load_policy_pack()
    verify_summary = verify_pack_deterministic_unit_tests(pack)
    assert verify_summary["checked_deterministic_rules"] == 24
    assert verify_summary["total_authored_rules"] == 32
    assert verify_summary["passed_assertions"] >= 60

    for mode in ALL_MODES:
        compiled = compile_pack_to_v1_policy(pack, mode=mode)
        wire_json = compiled.model_dump_json()
        # Must validate identically against LiteIDP's frozen Policy model
        kit_parsed = kit_policy_cls.model_validate_json(wire_json)
        assert kit_parsed.version == "1.0"
        assert len(kit_parsed.rules) <= 50


def test_synthetic_dataset_integrity_200_plus_cases_and_10_domains():
    cases = load_dataset(DEFAULT_DATASET_PATH)
    assert len(cases) >= 200
    assert len(cases) == len(build_all_cases())

    domains_present = {c["domain"] for c in cases}
    assert domains_present == REQUIRED_10_DOMAINS

    langs_present = {c["language"] for c in cases}
    assert {"ko", "en", "ko-en"}.issubset(langs_present)

    formats_present = {c["format_type"] for c in cases}
    assert {"log", "markdown", "email", "minutes", "doc", "code", "note"}.issubset(formats_present)

    for c in cases:
        text = c["text"]
        assert isinstance(c["rationale"], str) and len(c["rationale"]) >= 5
        if c["is_sensitive"]:
            assert len(c["ground_truth_spans"]) >= 1
            for sp in c["ground_truth_spans"]:
                s, e = sp["start"], sp["end"]
                assert 0 <= s < e <= len(text)
                assert text[s:e] == sp["text"]
        else:
            assert c["ground_truth_spans"] == []


def test_benchmark_runner_4_modes_monotonic_lift_and_partial_exposure_detection():
    bundle = asyncio.run(run_benchmark_suite())
    by_mode = {m["mode"]: m["metrics"] for m in bundle["mode_results"]}

    r_rx = by_mode["regex_only"]["span_strict_recall"]
    r_kw = by_mode["regex_keyword"]["span_strict_recall"]
    r_ctx = by_mode["regex_keyword_context"]["span_strict_recall"]

    assert 0.15 < r_rx < r_kw < r_ctx
    assert by_mode["regex_keyword_context"]["span_char_coverage"] > by_mode["regex_keyword"]["span_char_coverage"]
    assert by_mode["regex_keyword_context"]["gt_spans_partial_exposed"] >= 5
    assert by_mode["regex_keyword_context"]["case_partial_exposure_count"] >= 5

    # Without a real LLM configured, full_hybrid_semantic must NOT invent semantic scores:
    assert bundle["llm_environment"]["is_real_llm"] is False
    assert by_mode["full_hybrid_semantic"]["llm_call_count"] == 0
    assert by_mode["full_hybrid_semantic"]["partial_status_rate"] == 1.0


def test_benchmark_rejects_test_stub_when_require_real_llm_and_supports_real_openai_wire(tmp_path: Path):
    # 1) Deterministic stub MUST be rejected when `--require-real-llm` is requested
    stub_srv = local_semantic_llm_server.start_server("127.0.0.1", 0)
    stub_port = stub_srv.server_address[1]
    t_stub = threading.Thread(target=stub_srv.serve_forever, daemon=True)
    t_stub.start()
    try:
        with pytest.raises(RuntimeError, match="deterministic_test_stub"):
            asyncio.run(
                run_benchmark_suite(
                    llm_base_url=f"http://127.0.0.1:{stub_port}/v1",
                    llm_model="local-stub",
                    require_real_llm=True,
                )
            )
    finally:
        stub_srv.shutdown()
        stub_srv.server_close()

    # 2) Simulated OpenAI-compatible server (without test-stub header) verifies real-LLM runner wiring,
    #    call counter (`llm_call_count`), and hybrid lift on a 4-case mini dataset!
    class MiniOpenAIHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            body = json.dumps({"object": "list", "data": [{"id": "approved-qwen-instruct"}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or "0"))
            req = json.loads(raw.decode("utf-8"))
            user_msg = req["messages"][-1]["content"]
            payload = json.loads(user_msg) if user_msg.startswith("{") else {}
            dets = []
            for seg in payload.get("segments") or []:
                if "620도" in seg["text"] and "180 sccm" in seg["text"]:
                    dets.append(
                        {
                            "segment_id": seg["id"],
                            "rule_id": "pack.process.semantic",
                            "matched_texts": ["챔버 온도를 620도로 올리고 SiH4 180 sccm"],
                        }
                    )
            out = json.dumps(
                {"choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps({"detections": dets})}}]}
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

    mini_srv = ThreadingHTTPServer(("127.0.0.1", 0), MiniOpenAIHandler)
    mini_port = mini_srv.server_address[1]
    t_mini = threading.Thread(target=mini_srv.serve_forever, daemon=True)
    t_mini.start()
    try:
        mini_ds = tmp_path / "mini_eval.jsonl"
        sample_cases = [
            {
                "id": "M-1",
                "domain": "process_recipe",
                "language": "ko",
                "format_type": "minutes",
                "is_sensitive": True,
                "tags": ["semantic_only"],
                "text": "오늘 실험에서 챔버 온도를 620도로 올리고 SiH4 180 sccm 조건으로 진행함.",
                "ground_truth_spans": [
                    {
                        "start": 8,
                        "end": 38,
                        "text": "챔버 온도를 620도로 올리고 SiH4 180 sccm",
                        "category": "process_recipe",
                    }
                ],
                "rationale": "서술형 공정 조건",
            },
            {
                "id": "M-2",
                "domain": "public_technical_general",
                "language": "ko",
                "format_type": "doc",
                "is_sensitive": False,
                "tags": ["textbook_definition"],
                "text": "ALD는 박막 증착 공정 기술이다.",
                "ground_truth_spans": [],
                "rationale": "일반 설명",
            },
        ]
        mini_ds.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in sample_cases), encoding="utf-8")

        res_bundle = asyncio.run(
            run_benchmark_suite(
                dataset_path=mini_ds,
                modes=("regex_keyword_context", "full_hybrid_semantic"),
                llm_base_url=f"http://127.0.0.1:{mini_port}/v1",
                llm_model="approved-qwen-instruct",
                require_real_llm=True,
            )
        )
        assert res_bundle["llm_environment"]["is_real_llm"] is True
        det_m = res_bundle["mode_results"][0]["metrics"]
        hyb_m = res_bundle["mode_results"][1]["metrics"]
        assert det_m["span_strict_recall"] == 0.0
        assert hyb_m["span_strict_recall"] == 1.0
        assert hyb_m["llm_call_count"] == 2
        assert hyb_m["partial_status_rate"] == 0.0
    finally:
        mini_srv.shutdown()
        mini_srv.server_close()


def test_security_adversarial_redos_unicode_nfd_long_input_and_newline_evasion():
    pack = load_policy_pack()

    # 1) Malicious ReDoS rule in benchmark evaluation fails safely within < 2.0s and records failure_count
    bad_pack: Dict[str, Any] = {
        **pack,
        "authored_rules": [
            {
                "id": "adv.redos.rule",
                "type": "regex",
                "category": "process_recipe",
                "pattern": r"((a+)+)+b",
                "purpose": "ReDoS resilience test",
                "context_conditions": ["test"],
                "known_exceptions": ["none"],
            }
        ],
    }
    redos_case = [
        {
            "id": "ADV-REDOS-1",
            "domain": "process_recipe",
            "language": "en",
            "format_type": "log",
            "is_sensitive": True,
            "tags": ["adversarial_redos"],
            "text": ("a" * 300) + "b" + ("a" * 300),
            "ground_truth_spans": [{"start": 0, "end": 10, "text": "a" * 10, "category": "process_recipe"}],
            "rationale": "Catastrophic backtracking timeout resilience",
        }
    ]
    t0 = time.monotonic()
    redos_res = asyncio.run(evaluate_mode("regex_only", redos_case, bad_pack))
    assert (time.monotonic() - t0) < 2.0
    assert redos_res["metrics"]["failure_count"] == 1

    # 2) Long input boundary: 199,000 chars succeeds fast; 200,001 chars rejected by MAX_TEXT_LENGTH guard
    long_valid = ("정상 로그 라인입니다.\n" * 14000) + "과제: PROJECT-ALPHA\n"
    assert len(long_valid) < MAX_TEXT_LENGTH
    kw_rule = Rule(id="kw.alpha", type="keyword", category="product_project", values=["PROJECT-ALPHA"])
    hits = spans(long_valid, [kw_rule])
    assert len(hits) == 1

    with pytest.raises(ValueError, match="text limit"):
        spans("x" * (MAX_TEXT_LENGTH + 1), [kw_rule])

    # 3) Unicode NFD Hangul Jamo decomposition evasion verification (`공정조건:` NFC vs NFD)
    nfc_text = "공정조건: 940C, N2 1200 sccm"
    nfd_text = unicodedata.normalize("NFD", nfc_text)
    ctx_rule = Rule(id="ctx.ko", type="context", category="process_recipe", values=["공정조건:"])
    assert len(spans(nfc_text, [ctx_rule])) == 1
    # Documented v1.0 limitation: NFD decomposed Hangul bypasses NFC literal match unless NFKC-normalized
    assert len(spans(nfd_text, [ctx_rule])) == 0


def test_benchmark_cli_end_to_end_writes_json_and_markdown(tmp_path: Path):
    out_json = tmp_path / "out.json"
    out_md = tmp_path / "out.md"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "benchmarks" / "run_policy_benchmark.py"),
            "--modes",
            "regex_only",
            "regex_keyword_context",
            "--output-json",
            str(out_json),
            "--output-md",
            str(out_md),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert out_json.is_file()
    assert out_md.is_file()
    parsed = json.loads(out_json.read_text(encoding="utf-8"))
    assert parsed["dataset"]["total_cases"] >= 200
    assert len(parsed["mode_results"]) == 2
    assert "## 1. 4대 탐지 모드 종합 성능 비교" in out_md.read_text(encoding="utf-8")
