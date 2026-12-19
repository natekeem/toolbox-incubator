"""Security Policy Evaluation & 4-Mode Ablation Benchmark CLI Runner.

Compares independently on the synthetic semiconductor security dataset:
1. `regex_only`
2. `regex_keyword`
3. `regex_keyword_context`
4. `full_hybrid_semantic` (supports real OpenAI-compatible LLMs; strictly distinguishes
   real LLM inference vs unconfigured fail-safe partial mode vs protocol test stub;
   NEVER fabricates real LLM metrics).

Outputs:
- Machine-readable JSON benchmark report (`--output-json`)
- Human-readable Markdown evaluation & FP/FN/Partial-Exposure report (`--output-md`)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tool-box-ad") not in sys.path:
    sys.path.insert(0, str(ROOT / "tool-box-ad"))

from benchmarks.policy_pack_loader import (  # noqa: E402
    DEFAULT_PACK_DIR,
    EvalMode,
    builtins_for_mode,
    compile_pack_to_v1_policy,
    load_policy_pack,
)
from models.masking_policy import Policy, Rule  # noqa: E402
from models.text_masking import SemanticSelection, TextSegment  # noqa: E402
from services.masking_rules import spans  # noqa: E402
from services.text_masking_service import (  # noqa: E402
    OpenAICompatibleTextSemanticProvider,
    TextMaskingEngine,
    merge_raw_hits_and_mask,
)

ALL_MODES: Tuple[EvalMode, ...] = (
    "regex_only",
    "regex_keyword",
    "regex_keyword_context",
    "full_hybrid_semantic",
)

MODE_LABELS: Dict[str, str] = {
    "regex_only": "Regex only",
    "regex_keyword": "Regex + Keyword",
    "regex_keyword_context": "Regex + Keyword + Context",
    "full_hybrid_semantic": "Full Hybrid + Semantic LLM",
}

DEFAULT_DATASET_PATH = ROOT / "benchmarks" / "datasets" / "semi_security_eval_v1.jsonl"
DEFAULT_OUT_JSON = ROOT / "benchmarks" / "results" / "benchmark_results_v1.json"
DEFAULT_OUT_MD = ROOT / "benchmarks" / "results" / "BENCHMARK_REPORT.md"


class CountingSemanticProvider:
    """Wraps a `SemanticTextProvider` to record exact LLM HTTP invocation counts."""

    def __init__(self, inner: OpenAICompatibleTextSemanticProvider):
        self.inner = inner
        self.call_count = 0

    async def classify(
        self,
        segments: Sequence[TextSegment],
        rules: Sequence[Rule],
    ) -> List[SemanticSelection]:
        self.call_count += 1
        return await self.inner.classify(segments, rules)


def probe_llm_endpoint(base_url: str, api_key: str, model: str, timeout_sec: float = 10.0) -> Dict[str, Any]:
    """Probe an OpenAI-compatible endpoint to verify reachability and detect deterministic test stubs."""
    clean = base_url.strip().rstrip("/")
    headers: Dict[str, str] = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    info: Dict[str, Any] = {
        "configured": True,
        "base_url": clean,
        "model": model,
        "reachable": False,
        "backend_kind": "unreachable",
        "is_real_llm": False,
    }
    try:
        with httpx.Client(timeout=timeout_sec, follow_redirects=False, trust_env=False) as client:
            for probe_path in ("/models", "/health"):
                try:
                    r = client.get(f"{clean}{probe_path}", headers=headers)
                    hdr_kind = (r.headers.get("X-Semantic-Provider-Kind") or "").lower()
                    body_dict = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                    if hdr_kind == "deterministic-test-stub" or body_dict.get("provider_kind") == "deterministic_test_stub":
                        info["reachable"] = True
                        info["backend_kind"] = "deterministic_test_stub"
                        info["is_real_llm"] = False
                        return info
                    if r.status_code < 500:
                        info["reachable"] = True
                except Exception:
                    continue

            # Send a minimal 1-segment probe completion to confirm live chat/completions inference
            probe_resp = client.post(
                f"{clean}/chat/completions",
                headers={**headers, "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0,
                    "messages": [
                        {"role": "system", "content": 'Return JSON {"detections":[]}'},
                        {"role": "user", "content": '{"segments":[{"id":1,"text":"hello"}],"rules":[]}'},
                    ],
                },
            )
            hdr_kind = (probe_resp.headers.get("X-Semantic-Provider-Kind") or "").lower()
            if hdr_kind == "deterministic-test-stub":
                info["reachable"] = True
                info["backend_kind"] = "deterministic_test_stub"
                info["is_real_llm"] = False
                return info
            if probe_resp.status_code == 200:
                info["reachable"] = True
                info["backend_kind"] = "real_openai_compatible"
                info["is_real_llm"] = True
            else:
                info["backend_kind"] = f"http_error_{probe_resp.status_code}"
    except Exception as exc:
        info["backend_kind"] = f"connection_error:{type(exc).__name__}"
    return info


def load_dataset(jsonl_path: Path) -> List[Dict[str, Any]]:
    if not jsonl_path.is_file():
        raise FileNotFoundError(f"Dataset JSONL not found: {jsonl_path}")
    cases: List[Dict[str, Any]] = []
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            cases.append(json.loads(line))
    return cases


def _percentile(sorted_vals: Sequence[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return float(sorted_vals[lo])
    weight = rank - lo
    return float(sorted_vals[lo] * (1.0 - weight) + sorted_vals[hi] * weight)


def _safe_div(num: float, den: float) -> float:
    return round(num / den, 4) if den > 0 else 0.0


def _f1(p: float, r: float) -> float:
    return round((2.0 * p * r) / (p + r), 4) if (p + r) > 0 else 0.0


def _classify_fn_cause(case: Dict[str, Any]) -> str:
    tags = set(case.get("tags") or [])
    if "unicode_evasion" in tags:
        return "unicode_fullwidth_or_zero_width_evasion"
    if "newline_split_evasion" in tags:
        return "newline_header_value_split"
    if "typo_abbreviation" in tags:
        return "typo_or_unstandardized_abbreviation"
    if "semantic_only" in tags or "context_dependent" in tags:
        return "unlabeled_semantic_context_requires_llm"
    return "unmatched_pattern_or_vocabulary"


async def _run_single_case_deterministic(
    text: str,
    active_rules: Sequence[Rule],
) -> Dict[str, Any]:
    started = time.perf_counter()
    det_spans = await asyncio.to_thread(spans, text, active_rules)
    raw_hits = [(s, e, rid, cat, "rule", False) for (s, e, rid, cat) in det_spans]
    _, detections = await asyncio.to_thread(merge_raw_hits_and_mask, text, raw_hits, "category_tag")
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return {
        "status": "completed",
        "detections": detections,
        "warnings": [],
        "elapsed_ms": elapsed_ms,
    }


async def evaluate_mode(
    mode: EvalMode,
    cases: Sequence[Dict[str, Any]],
    pack: Dict[str, Any],
    *,
    llm_provider: Optional[CountingSemanticProvider] = None,
    llm_timeout_sec: float = 30.0,
) -> Dict[str, Any]:
    policy: Policy = compile_pack_to_v1_policy(pack, mode=mode)
    mode_builtins = builtins_for_mode(mode)
    det_rules = list(mode_builtins) + list(policy.rules)

    initial_llm_calls = llm_provider.call_count if llm_provider is not None else 0
    engine = TextMaskingEngine(llm_provider=llm_provider, llm_timeout_sec=llm_timeout_sec)

    latencies_ms: List[float] = []
    partial_count = 0
    failure_count = 0

    # Case-level counters
    pos_cases = 0
    neg_cases = 0
    tp_cases_any = 0
    tp_cases_full = 0
    fn_cases = 0
    fp_cases = 0

    # Span & character-level counters
    total_gt_spans = 0
    gt_full_masked = 0
    gt_partial_exposed = 0
    gt_completely_missed = 0

    total_pred_spans = 0
    tp_pred_spans = 0
    fp_pred_spans = 0

    total_gt_chars = 0
    covered_gt_chars = 0

    # Category & tag breakdowns
    cat_stats: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"gt_spans": 0, "full_masked": 0, "partial_exposed": 0, "missed": 0, "gt_chars": 0, "covered_chars": 0}
    )
    domain_stats: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"cases": 0, "sensitive_cases": 0, "benign_cases": 0, "detected_cases": 0, "full_protected_cases": 0, "fp_cases": 0}
    )
    tag_stats: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"gt_spans": 0, "full_masked": 0, "partial_exposed": 0, "missed": 0, "benign_cases": 0, "fp_cases": 0}
    )

    fn_records: List[Dict[str, Any]] = []
    partial_exposure_records: List[Dict[str, Any]] = []
    doc_partial_exposure_records: List[Dict[str, Any]] = []
    fp_records: List[Dict[str, Any]] = []
    fn_cause_counts: Dict[str, int] = defaultdict(int)

    for case in cases:
        text: str = case["text"]
        is_sens: bool = case["is_sensitive"]
        domain: str = case["domain"]
        tags: List[str] = case.get("tags") or []
        gt_spans: List[Dict[str, Any]] = case["ground_truth_spans"]

        domain_stats[domain]["cases"] += 1

        started = time.perf_counter()
        try:
            if mode == "full_hybrid_semantic":
                res = await engine.run(text, policy, include_masked_text=False)
                elapsed_ms = (time.perf_counter() - started) * 1000.0
            else:
                res = await _run_single_case_deterministic(text, det_rules)
                elapsed_ms = res["elapsed_ms"]
            latencies_ms.append(elapsed_ms)
            if res["status"] == "partial":
                partial_count += 1
            pred_spans = res["detections"]
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            latencies_ms.append(elapsed_ms)
            failure_count += 1
            pred_spans = []

        # Build boolean mask array over `len(text)` for exact character-level coverage & partial exposure
        mask_bitmap = bytearray(len(text))
        for p in pred_spans:
            ps = max(0, min(len(text), int(p["start"])))
            pe = max(0, min(len(text), int(p["end"])))
            for idx in range(ps, pe):
                mask_bitmap[idx] = 1

        # Evaluate predicted spans precision (does predicted span overlap >= 1 ground truth char?)
        total_pred_spans += len(pred_spans)
        gt_bitmap = bytearray(len(text))
        for g in gt_spans:
            for idx in range(int(g["start"]), int(g["end"])):
                gt_bitmap[idx] = 1

        for p in pred_spans:
            ps, pe = int(p["start"]), int(p["end"])
            if any(gt_bitmap[idx] == 1 for idx in range(ps, pe)):
                tp_pred_spans += 1
            else:
                fp_pred_spans += 1

        if is_sens:
            pos_cases += 1
            domain_stats[domain]["sensitive_cases"] += 1
            if pred_spans:
                tp_cases_any += 1
                domain_stats[domain]["detected_cases"] += 1
            else:
                fn_cases += 1

            case_all_gt_full = True
            for g in gt_spans:
                gs, ge = int(g["start"]), int(g["end"])
                gcat = g["category"]
                glen = ge - gs
                cov = sum(mask_bitmap[idx] for idx in range(gs, ge))

                total_gt_spans += 1
                total_gt_chars += glen
                covered_gt_chars += cov

                cat_stats[gcat]["gt_spans"] += 1
                cat_stats[gcat]["gt_chars"] += glen
                cat_stats[gcat]["covered_chars"] += cov
                for t in tags:
                    tag_stats[t]["gt_spans"] += 1

                if cov == glen:
                    gt_full_masked += 1
                    cat_stats[gcat]["full_masked"] += 1
                    for t in tags:
                        tag_stats[t]["full_masked"] += 1
                elif cov > 0:
                    case_all_gt_full = False
                    gt_partial_exposed += 1
                    cat_stats[gcat]["partial_exposed"] += 1
                    for t in tags:
                        tag_stats[t]["partial_exposed"] += 1
                    unmasked_chars = "".join(text[idx] for idx in range(gs, ge) if mask_bitmap[idx] == 0).strip()
                    partial_exposure_records.append(
                        {
                            "case_id": case["id"],
                            "domain": domain,
                            "category": gcat,
                            "tags": tags,
                            "gt_span_text": g["text"],
                            "coverage_ratio": round(cov / glen, 4),
                            "unmasked_leaked_fragment": unmasked_chars[:120],
                        }
                    )
                else:
                    case_all_gt_full = False
                    gt_completely_missed += 1
                    cat_stats[gcat]["missed"] += 1
                    for t in tags:
                        tag_stats[t]["missed"] += 1
                    cause = _classify_fn_cause(case)
                    fn_cause_counts[cause] += 1
                    fn_records.append(
                        {
                            "case_id": case["id"],
                            "domain": domain,
                            "category": gcat,
                            "tags": tags,
                            "cause": cause,
                            "missed_span_text": g["text"][:120],
                            "rationale": case["rationale"],
                        }
                    )

            if case_all_gt_full:
                tp_cases_full += 1
                domain_stats[domain]["full_protected_cases"] += 1
            elif pred_spans:
                leaked_spans_in_doc = [
                    g["text"][:80]
                    for g in gt_spans
                    if sum(mask_bitmap[idx] for idx in range(int(g["start"]), int(g["end"])))
                    < (int(g["end"]) - int(g["start"]))
                ]
                doc_partial_exposure_records.append(
                    {
                        "case_id": case["id"],
                        "domain": domain,
                        "tags": tags,
                        "masked_span_count": len(pred_spans),
                        "leaked_gt_spans": leaked_spans_in_doc,
                    }
                )
        else:
            neg_cases += 1
            domain_stats[domain]["benign_cases"] += 1
            for t in tags:
                tag_stats[t]["benign_cases"] += 1
            if pred_spans:
                fp_cases += 1
                domain_stats[domain]["fp_cases"] += 1
                for t in tags:
                    tag_stats[t]["fp_cases"] += 1
                fp_records.append(
                    {
                        "case_id": case["id"],
                        "domain": domain,
                        "tags": tags,
                        "triggered_rules": sorted({rid for p in pred_spans for rid in p.get("rule_ids", [])}),
                        "falsely_masked_fragments": [text[p["start"] : p["end"]][:100] for p in pred_spans],
                        "rationale": case["rationale"],
                    }
                )

    sorted_lat = sorted(latencies_ms)
    llm_calls_used = (llm_provider.call_count - initial_llm_calls) if llm_provider is not None else 0

    # Compute aggregate metrics
    span_precision = _safe_div(tp_pred_spans, total_pred_spans)
    span_overlap_recall = _safe_div(gt_full_masked + gt_partial_exposed, total_gt_spans)
    span_strict_recall = _safe_div(gt_full_masked, total_gt_spans)
    span_overlap_f1 = _f1(span_precision, span_overlap_recall)
    span_strict_f1 = _f1(span_precision, span_strict_recall)

    span_complete_fnr = _safe_div(gt_completely_missed, total_gt_spans)
    span_any_leak_fnr = _safe_div(gt_completely_missed + gt_partial_exposed, total_gt_spans)
    span_fpr_pred_ratio = _safe_div(fp_pred_spans, total_pred_spans)

    case_precision = _safe_div(tp_cases_any, tp_cases_any + fp_cases)
    case_recall = _safe_div(tp_cases_any, pos_cases)
    case_f1 = _f1(case_precision, case_recall)
    case_fnr = _safe_div(fn_cases, pos_cases)
    case_fpr = _safe_div(fp_cases, neg_cases)
    case_full_protection_rate = _safe_div(tp_cases_full, pos_cases)

    char_coverage = _safe_div(covered_gt_chars, total_gt_chars)

    category_table = {}
    for cat_name, st in sorted(cat_stats.items()):
        c_full_rec = _safe_div(st["full_masked"], st["gt_spans"])
        c_ov_rec = _safe_div(st["full_masked"] + st["partial_exposed"], st["gt_spans"])
        c_cov = _safe_div(st["covered_chars"], st["gt_chars"])
        category_table[cat_name] = {
            **st,
            "strict_recall": c_full_rec,
            "overlap_recall": c_ov_rec,
            "strict_fnr": round(1.0 - c_full_rec, 4),
            "char_coverage": c_cov,
        }

    domain_table = {}
    for dom_name, dst in sorted(domain_stats.items()):
        if dst["sensitive_cases"] > 0:
            d_rec = _safe_div(dst["detected_cases"], dst["sensitive_cases"])
            d_full = _safe_div(dst["full_protected_cases"], dst["sensitive_cases"])
            d_fpr = None
        else:
            d_rec = None
            d_full = None
            d_fpr = _safe_div(dst["fp_cases"], dst["benign_cases"])
        domain_table[dom_name] = {
            **dst,
            "case_detection_recall": d_rec,
            "case_full_protection_rate": d_full,
            "benign_fpr": d_fpr,
        }

    tag_table = {}
    for t_name, tst in sorted(tag_stats.items()):
        tag_table[t_name] = {
            **tst,
            "strict_span_recall": _safe_div(tst["full_masked"], tst["gt_spans"]) if tst["gt_spans"] else None,
            "benign_fpr": _safe_div(tst["fp_cases"], tst["benign_cases"]) if tst["benign_cases"] else None,
        }

    return {
        "mode": mode,
        "mode_label": MODE_LABELS[mode],
        "active_custom_rules": len(policy.rules),
        "active_builtin_rules": len(builtins_for_mode(mode)) if mode != "full_hybrid_semantic" else 7,
        "metrics": {
            "span_precision": span_precision,
            "span_overlap_recall": span_overlap_recall,
            "span_overlap_f1": span_overlap_f1,
            "span_strict_recall": span_strict_recall,
            "span_strict_f1": span_strict_f1,
            "span_complete_miss_fnr": span_complete_fnr,
            "span_any_exposure_fnr": span_any_leak_fnr,
            "predicted_span_fp_ratio": span_fpr_pred_ratio,
            "span_char_coverage": char_coverage,
            "case_precision": case_precision,
            "case_recall": case_recall,
            "case_f1": case_f1,
            "case_fnr": case_fnr,
            "case_fpr": case_fpr,
            "case_full_protection_rate": case_full_protection_rate,
            "case_partial_exposure_count": len(doc_partial_exposure_records),
            "case_partial_exposure_rate": _safe_div(len(doc_partial_exposure_records), pos_cases),
            "gt_spans_total": total_gt_spans,
            "gt_spans_full_masked": gt_full_masked,
            "gt_spans_partial_exposed": gt_partial_exposed,
            "gt_spans_completely_missed": gt_completely_missed,
            "predicted_spans_total": total_pred_spans,
            "predicted_spans_tp": tp_pred_spans,
            "predicted_spans_fp": fp_pred_spans,
            "latency_mean_ms": round(sum(sorted_lat) / len(sorted_lat), 3) if sorted_lat else 0.0,
            "latency_p50_ms": round(_percentile(sorted_lat, 50), 3),
            "latency_p95_ms": round(_percentile(sorted_lat, 95), 3),
            "latency_max_ms": round(sorted_lat[-1], 3) if sorted_lat else 0.0,
            "llm_call_count": llm_calls_used,
            "partial_status_count": partial_count,
            "partial_status_rate": _safe_div(partial_count, len(cases)),
            "failure_count": failure_count,
            "failure_rate": _safe_div(failure_count, len(cases)),
        },
        "by_category": category_table,
        "by_domain": domain_table,
        "by_tag": tag_table,
        "error_analysis": {
            "fn_by_cause": dict(sorted(fn_cause_counts.items(), key=lambda kv: -kv[1])),
            "false_negative_samples": fn_records[:40],
            "partial_exposure_samples": partial_exposure_records[:40],
            "document_partial_exposure_samples": doc_partial_exposure_records[:40],
            "false_positive_samples": fp_records,
        },
    }


def render_markdown_report(bundle: Dict[str, Any]) -> str:
    llm_meta = bundle["llm_environment"]
    ds_meta = bundle["dataset"]
    modes_res: List[Dict[str, Any]] = bundle["mode_results"]

    lines: List[str] = [
        "# Security Policy Detection Quality Benchmark Report",
        "",
        f"- **실행 시각 (UTC)**: `{bundle['generated_at_utc']}`",
        f"- **평가 Policy Pack**: `{bundle['policy_pack']['pack_id']}@{bundle['policy_pack']['pack_version']}` (총 {bundle['policy_pack']['authored_rule_count']}개 규칙, `policy.schema.json` v1.0 호환)",
        f"- **데이터셋**: `{ds_meta['path']}` — 총 **{ds_meta['total_cases']}건** (민감 {ds_meta['sensitive_cases']}건 / 정상·혼동 사례 {ds_meta['benign_cases']}건 / 정답 Span **{ds_meta['total_gt_spans']}개**, 100% 가상 데이터)",
        f"- **Semantic LLM 연결 상태**: `{llm_meta['backend_kind']}` (`real_llm_evaluated={str(llm_meta['is_real_llm']).lower()}`)",
        "",
    ]

    if not llm_meta["is_real_llm"]:
        lines.extend(
            [
                "> **중요 고지 (`real_llm_evaluated=false`)**: 현재 실행 환경에는 승인된 실제 OpenAI 호환 텍스트 LLM이 연결되지 않았습니다.",
                "> 따라서 `Full Hybrid + Semantic LLM` 모드는 실제 모델의 성능 수치를 임의 생성하지 않고, **LLM 미연결 시 엔진의 Fail-Closed 경고 동작(`status=partial`, `partial_status_rate=1.0`, `llm_call_count=0`)과 결정론 규칙 폴백 방어선**을 있는 그대로 기록했습니다. 사내 또는 로컬 OpenAI 호환 LLM 연결 시 아래 CLI에 `--llm-base-url` 및 `--llm-model`만 지정하면 동일한 평가가 즉시 수행됩니다.",
                "",
            ]
        )

    # 1. Mode comparison summary table
    lines.extend(
        [
            "## 1. 4대 탐지 모드 종합 성능 비교",
            "",
            "| 모드 | Span Precision | Span Recall (Strict 100% 마스킹) | Span F1 (Strict) | Span Recall (부분포함) | Span Char Coverage | 완전 미탐률 (Complete FNR) | 부분+완전 노출률 (Any-Leak FNR) | 정상 사례 오탐률 (Case FPR) | 평균 / P95 지연 (ms) | LLM 호출 수 | Partial 비율 |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for mr in modes_res:
        m = mr["metrics"]
        lines.append(
            f"| **{mr['mode_label']}** | {m['span_precision']:.4f} | {m['span_strict_recall']:.4f} | "
            f"{m['span_strict_f1']:.4f} | {m['span_overlap_recall']:.4f} | {m['span_char_coverage']:.4f} | "
            f"{m['span_complete_miss_fnr']:.4f} ({m['gt_spans_completely_missed']}건) | "
            f"{m['span_any_exposure_fnr']:.4f} ({m['gt_spans_completely_missed'] + m['gt_spans_partial_exposed']}건) | "
            f"{m['case_fpr']:.4f} | {m['latency_mean_ms']:.2f} / {m['latency_p95_ms']:.2f} | "
            f"{m['llm_call_count']} | {m['partial_status_rate']:.4f} |"
        )

    # 2. Category breakdown for best deterministic mode (`regex_keyword_context`) vs `regex_only`
    rkc = next((x for x in modes_res if x["mode"] == "regex_keyword_context"), modes_res[-1])
    rxo = next((x for x in modes_res if x["mode"] == "regex_only"), modes_res[0])

    lines.extend(
        [
            "",
            "## 2. 카테고리별 탐지 성능 (`Regex only` → `Regex + Keyword + Context` 단계별 향상)",
            "",
            "| 정답 카테고리 | 정답 Span 수 | Regex Only Strict Recall | Regex+KW+Context Strict Recall | 부분 노출 Span 수 (R+KW+Ctx) | 완전 미탐 Span 수 (R+KW+Ctx) | 문자 커버리지 (Char Coverage) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for cat_name, st in sorted(rkc["by_category"].items()):
        rx_rec = rxo["by_category"].get(cat_name, {}).get("strict_recall", 0.0)
        lines.append(
            f"| `{cat_name}` | {st['gt_spans']} | {rx_rec:.4f} | **{st['strict_recall']:.4f}** | "
            f"{st['partial_exposed']} | {st['missed']} | {st['char_coverage']:.4f} |"
        )

    # 3. Domain-level detection & Benign FPR
    lines.extend(
        [
            "",
            "## 3. 10대 도메인별 문서 탐지율 및 완전 보호율 (`Regex + Keyword + Context` 기준)",
            "",
            "| 도메인 | 총 사례 수 | 민감 사례 탐지율 (Case Recall) | 문서 100% 완전 보호율 | 정상 사례 오탐률 (Benign FPR) |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for dom_name, dst in sorted(rkc["by_domain"].items()):
        c_rec = f"{dst['case_detection_recall']:.4f}" if dst["case_detection_recall"] is not None else "N/A (정상군)"
        c_full = f"{dst['case_full_protection_rate']:.4f}" if dst["case_full_protection_rate"] is not None else "N/A (정상군)"
        b_fpr = f"{dst['benign_fpr']:.4f} ({dst['fp_cases']}/{dst['benign_cases']})" if dst["benign_fpr"] is not None else "N/A"
        lines.append(f"| `{dom_name}` | {dst['cases']} | {c_rec} | {c_full} | {b_fpr} |")

    # 4. Security-critical False Negative & Partial Exposure analysis
    err = rkc["error_analysis"]
    lines.extend(
        [
            "",
            "## 4. 미탐(False Negative) 원인 분류 및 부분 노출(Partial Exposure) 보안 분석",
            "",
            "### 4.1 결정론 엔진 완전 미탐(FN) 원인별 분포",
            "",
            "| 미탐 원인 분류 | 미탐 Span 건수 | 설명 및 대응 방향 |",
            "| --- | ---: | --- |",
        ]
    )
    cause_desc = {
        "unlabeled_semantic_context_requires_llm": "정형 코드나 콜론(`:`) 헤더 없이 자연어 회의록·이메일·약어 표에 서술된 공정 조건/수율/단가/인명 → **실제 Semantic LLM 연결 필수 영역**",
        "typo_or_unstandardized_abbreviation": "헤더 오탈자(`Recpe:`, `Prime Yeild:`), 구분자 변형(`RCP_ET24_905A`, `010.4455.8899`), `[at]` 변형 → **정규식 구분자 유연화 및 퍼지 사전(v2 제안) 필요**",
        "unicode_fullwidth_or_zero_width_evasion": "전각 문자(`ＰＲＯＪＥＣＴ－ＴＩＴＡＮ`) 및 제로폭 공백(`U+200B`) 삽입 우회 → **NFKC 정규화 + 오프셋 역매핑 전처리 필요**",
        "newline_header_value_split": "헤더(`Recipe:`) 다음 줄에 수치가 줄바꿈 배치되어 헤더만 가려지는 현상 → **다중 줄 컨텍스트 윈도우(`context_follow_lines`) 또는 Semantic LLM 보완 필요**",
        "unmatched_pattern_or_vocabulary": "사전에 미등록된 신규 패턴",
    }
    for cause_key, cnt in err["fn_by_cause"].items():
        lines.append(f"| `{cause_key}` | {cnt} | {cause_desc.get(cause_key, '')} |")

    lines.extend(
        [
            "",
            "### 4.2 민감정보 부분 노출(Partial Exposure) 대표 사례",
            "",
            "보안 마스킹에서 **부분 노출**은 문서가 '마스킹 처리됨'으로 보이지만 핵심 수치나 다음 줄 파라미터가 그대로 남는 고위험 유형입니다.",
            "",
            "| Case ID | 카테고리 | 정답 민감 구간 | 커버리지 | 실제 노출된 잔여 조각 (Leaked Fragment) |",
            "| --- | --- | --- | ---: | --- |",
        ]
    )
    for pe in err["partial_exposure_samples"][:12]:
        gt_disp = pe["gt_span_text"].replace("\n", " ↵ ")[:55]
        leak_disp = pe["unmasked_leaked_fragment"].replace("\n", " ↵ ")[:65]
        lines.append(
            f"| `{pe['case_id']}` | `{pe['category']}` | `{gt_disp}` | {pe['coverage_ratio']:.2f} | `{leak_disp}` |"
        )

    lines.extend(
        [
            "",
            f"#### 문서 내 복합 민감정보 중 일부 Span만 마스킹된 사례 (`case_partial_exposure_count = {rkc['metrics']['case_partial_exposure_count']}건 / {rkc['metrics']['case_partial_exposure_rate']:.2%}`)",
            "",
            "문서 내 코드명/티켓 번호에는 `[MASKED:...]` 태그가 붙어 외견상 비식별화된 것처럼 보이지만, 같은 문장·표 안의 서술형 수율·단가·다이 면적·성명이 그대로 노출된 고위험 사례입니다.",
            "",
            "| Case ID | 도메인 | 적용된 마스크 수 | 마스킹되지 않고 노출된 동반 민감 Span |",
            "| --- | --- | ---: | --- |",
        ]
    )
    for dpe in err.get("document_partial_exposure_samples", [])[:12]:
        leaked_joined = "; ".join(s.replace("\n", " ↵ ") for s in dpe["leaked_gt_spans"])
        lines.append(f"| `{dpe['case_id']}` | `{dpe['domain']}` | {dpe['masked_span_count']} | `{leaked_joined}` |")

    lines.extend(
        [
            "",
            "### 4.3 정상 사례 오탐(False Positive) 전수 분석",
            "",
            "| Case ID | 트리거된 규칙 ID | 잘못 마스킹된 정상 문자열 | 오탐 발생 원인 |",
            "| --- | --- | --- | --- |",
        ]
    )
    for fp in err["false_positive_samples"]:
        rules_str = ", ".join(fp["triggered_rules"])
        frags_str = ", ".join(fp["falsely_masked_fragments"]).replace("\n", " ↵ ")
        lines.append(f"| `{fp['case_id']}` | `{rules_str}` | `{frags_str}` | {fp['rationale']} |")

    lines.extend(
        [
            "",
            "## 5. 취약 슬라이스(Adversarial & Nuanced Tags) 탐지율",
            "",
            "| 태그 슬라이스 | 정답 Span 수 | Regex+KW+Context Strict Recall | 완전 미탐 수 | 부분 노출 수 |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for slice_tag in (
        "regex_target",
        "keyword_target",
        "context_target",
        "semantic_only",
        "partial_exposure_risk",
        "newline_split_evasion",
        "typo_abbreviation",
        "unicode_evasion",
        "prompt_injection",
        "long_context",
        "table",
        "code_block",
    ):
        tst = rkc["by_tag"].get(slice_tag)
        if tst and tst["gt_spans"]:
            lines.append(
                f"| `{slice_tag}` | {tst['gt_spans']} | {tst['strict_span_recall']:.4f} | "
                f"{tst['missed']} | {tst['partial_exposed']} |"
            )

    lines.extend(
        [
            "",
            "## 6. 실제 OpenAI 호환 LLM 연결 및 동일 벤치마크 실행 방법",
            "",
            "사내 승인된 OpenAI 호환 추론 서버(vLLM / SGLang / 사내 LLM 게이트웨이) 또는 로컬 추론 서버(Ollama `http://127.0.0.1:11434/v1`, LM Studio `http://127.0.0.1:1234/v1`)가 준비되면 코드 수정 없이 아래 명령으로 **실제 Semantic LLM 포함 4모드 벤치마크**를 즉시 실행할 수 있습니다.",
            "",
            "```powershell",
            "$env:MASKING_LLM_KEY = \"<APPROVED_API_KEY_OR_LOCAL_TOKEN>\"",
            ".\\.venv\\Scripts\\python.exe benchmarks\\run_policy_benchmark.py `",
            "  --llm-base-url \"https://llm-gateway.example.internal/v1\" `",
            "  --llm-model \"<approved-instruct-model>\" `",
            "  --require-real-llm `",
            "  --output-json benchmarks\\results\\benchmark_real_llm.json `",
            "  --output-md benchmarks\\results\\BENCHMARK_REPORT_REAL_LLM.md",
            "```",
            "",
            "- `--require-real-llm` 플래그는 대상 서버가 테스트용 스텁(`X-Semantic-Provider-Kind: deterministic-test-stub`)이거나 연결 불가할 경우 즉시 비정상 종료(exit code 2)하여 가짜/스텁 수치가 실제 LLM 결과로 혼입되는 것을 원천 차단합니다.",
            "",
        ]
    )
    return "\n".join(lines)


async def run_benchmark_suite(
    *,
    dataset_path: Path = DEFAULT_DATASET_PATH,
    pack_dir: Path = DEFAULT_PACK_DIR,
    modes: Sequence[EvalMode] = ALL_MODES,
    llm_base_url: str = "",
    llm_model: str = "",
    llm_api_key: str = "",
    llm_timeout_sec: float = 30.0,
    allow_test_stub: bool = False,
    require_real_llm: bool = False,
) -> Dict[str, Any]:
    pack = load_policy_pack(pack_dir)
    cases = load_dataset(dataset_path)

    llm_env_info: Dict[str, Any] = {
        "configured": False,
        "base_url": "",
        "model": "",
        "reachable": False,
        "backend_kind": "unconfigured_no_real_llm",
        "is_real_llm": False,
    }
    counting_provider: Optional[CountingSemanticProvider] = None

    if llm_base_url and llm_model:
        llm_env_info = probe_llm_endpoint(llm_base_url, llm_api_key, llm_model, timeout_sec=min(10.0, llm_timeout_sec))
        if llm_env_info["backend_kind"] == "deterministic_test_stub" and not allow_test_stub:
            if require_real_llm:
                raise RuntimeError("Refusing to run: endpoint is deterministic_test_stub while --require-real-llm is set.")
            # Do not silently treat test stub as a real LLM
            llm_env_info["backend_kind"] = "rejected_deterministic_test_stub"
        elif require_real_llm and not llm_env_info["is_real_llm"]:
            raise RuntimeError(f"Real OpenAI-compatible LLM required but probe returned: {llm_env_info['backend_kind']}")
        elif llm_env_info["reachable"]:
            raw_provider = OpenAICompatibleTextSemanticProvider(
                base_url=llm_base_url,
                api_key=llm_api_key,
                model=llm_model,
                timeout_sec=llm_timeout_sec,
            )
            counting_provider = CountingSemanticProvider(raw_provider)
    elif require_real_llm:
        raise RuntimeError("Real OpenAI-compatible LLM required (--require-real-llm), but --llm-base-url / --llm-model not configured.")

    mode_results: List[Dict[str, Any]] = []
    for m in modes:
        res = await evaluate_mode(
            m,
            cases,
            pack,
            llm_provider=counting_provider if m == "full_hybrid_semantic" else None,
            llm_timeout_sec=llm_timeout_sec,
        )
        mode_results.append(res)

    sens_cases = sum(1 for c in cases if c["is_sensitive"])
    total_gt = sum(len(c["ground_truth_spans"]) for c in cases)

    resolved_ds = dataset_path.resolve()
    ds_disp = (
        str(resolved_ds.relative_to(ROOT)).replace("\\", "/")
        if resolved_ds.is_relative_to(ROOT)
        else str(dataset_path)
    )

    return {
        "benchmark_version": "1.0.0",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "policy_pack": {
            "pack_id": pack["manifest"]["pack_id"],
            "pack_version": pack["manifest"]["pack_version"],
            "authored_rule_count": len(pack["authored_rules"]),
            "wire_schema_version": "1.0",
        },
        "dataset": {
            "path": ds_disp,
            "total_cases": len(cases),
            "sensitive_cases": sens_cases,
            "benign_cases": len(cases) - sens_cases,
            "total_gt_spans": total_gt,
            "synthetic_only": True,
        },
        "llm_environment": llm_env_info,
        "mode_results": mode_results,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="ToolBox Security Policy 4-Mode Benchmark Runner")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH, help="Path to evaluation JSONL dataset")
    parser.add_argument("--pack-dir", type=Path, default=DEFAULT_PACK_DIR, help="Path to Policy Pack directory")
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=list(ALL_MODES),
        default=list(ALL_MODES),
        help="Modes to evaluate",
    )
    parser.add_argument("--llm-base-url", default=os.getenv("MASKING_LLM_BASE_URL", ""), help="OpenAI-compatible API root (e.g. https://.../v1 or http://127.0.0.1:11434/v1)")
    parser.add_argument("--llm-model", default=os.getenv("MASKING_TEXT_MODEL", ""), help="Model identifier for chat/completions")
    parser.add_argument("--llm-api-key-env", default="MASKING_LLM_KEY", help="Environment variable holding the LLM API key")
    parser.add_argument("--llm-timeout", type=float, default=30.0, help="Per-call LLM timeout in seconds")
    parser.add_argument("--allow-test-stub", action="store_true", help="Allow running wire-protocol diagnostics against deterministic test stub (explicitly marked is_real_llm=false)")
    parser.add_argument("--require-real-llm", action="store_true", help="Fail closed if a verified real OpenAI-compatible LLM is not reachable")
    parser.add_argument("--output-json", type=Path, default=DEFAULT_OUT_JSON, help="Output path for JSON results")
    parser.add_argument("--output-md", type=Path, default=DEFAULT_OUT_MD, help="Output path for Markdown report")
    args = parser.parse_args(argv)

    api_key = os.getenv(args.llm_api_key_env, "")

    try:
        bundle = asyncio.run(
            run_benchmark_suite(
                dataset_path=args.dataset,
                pack_dir=args.pack_dir,
                modes=tuple(args.modes),
                llm_base_url=args.llm_base_url,
                llm_model=args.llm_model,
                llm_api_key=api_key,
                llm_timeout_sec=args.llm_timeout,
                allow_test_stub=args.allow_test_stub,
                require_real_llm=args.require_real_llm,
            )
        )
    except RuntimeError as exc:
        sys.stderr.write(f"BENCHMARK_ERROR: {exc}\n")
        return 2

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")

    md_text = render_markdown_report(bundle)
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text(md_text, encoding="utf-8")

    sys.stdout.write(
        f"BENCHMARK_COMPLETE cases={bundle['dataset']['total_cases']} "
        f"modes={len(bundle['mode_results'])} "
        f"real_llm={bundle['llm_environment']['is_real_llm']} "
        f"json={args.output_json} md={args.output_md}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
