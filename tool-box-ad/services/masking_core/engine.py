"""Pure-Python Shared Masking Core Engine (`SharedMaskingEngine`).

Orchestrates:
- `fast` mode:         Normalized Regex / Keyword / Multi-line Context / Label-Value / Fuzzy + 6-Domain Default PII
- `balanced` mode:     `fast` + Structured Schema/Column Recognizer + Structural/Contextual Entity Analyzer
- `ai_precision` mode: `balanced` + Hardened Semantic LLM over stable numbered segments (additive only; LLM can NEVER remove deterministic/mandatory detections)
- Post-masking `ResultVerifier`
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.masking_core.normalizer import normalize_for_detection
from services.masking_core.providers import (
    CoreSegment,
    HardenedOpenAISemanticProvider,
    StructuralEntityAnalyzer,
    inspect_runtime_engine_capabilities,
)
from services.masking_core.recognizers.deterministic import (
    evaluate_policy_deterministic_rules,
    inspect_schema_and_detect_columns,
)
from services.masking_core.recognizers.pii_recognizers import run_default_pii_recognizers
from services.masking_core.span_resolver import fuse_and_resolve_spans, sensitivity_to_confidence_floor
from services.masking_core.types import (
    DETECTOR_VERSION,
    DetectionMode,
    OperatorSettings,
    PolicySpecV2,
    RawCandidateHit,
    RuleSpecV2,
    build_utf16_offset_table,
)
from services.masking_core.verifier import verify_masked_output

DEFAULT_MAX_CORE_TEXT_LENGTH = 1_000_000
MAX_SEGMENTS = 2500
MAX_SEGMENT_CHARS = 500

BUILTIN_SEMANTIC_RULES: Tuple[RuleSpecV2, ...] = (
    RuleSpecV2(
        id="builtin.person",
        type="semantic",
        category="person_name",
        instruction="Select personal names, not field labels.",
        mandatory=False,
        severity="high",
    ),
    RuleSpecV2(
        id="builtin.employee",
        type="semantic",
        category="employee_id",
        instruction="Select employee identifiers, not field labels.",
        mandatory=False,
        severity="high",
    ),
)


def get_configured_max_web_chars() -> int:
    raw = os.environ.get("MASKING_MAX_WEB_CHARS", "").strip()
    if raw.isdigit():
        return max(10_000, min(int(raw), 2_000_000))
    return DEFAULT_MAX_CORE_TEXT_LENGTH


def segment_text_for_semantic(text: str, max_length: int = DEFAULT_MAX_CORE_TEXT_LENGTH) -> List[CoreSegment]:
    """Split text deterministically into stable numbered segments with exact Python code-point offsets."""
    if len(text) > max_length:
        raise ValueError("text limit")
    segments: List[CoreSegment] = []
    n = len(text)
    pos = 0
    while pos < n:
        nl = text.find("\n", pos)
        line_end = n if nl < 0 else nl
        content_end = line_end - 1 if (line_end > pos and text[line_end - 1] == "\r") else line_end

        if content_end > pos:
            line_slice = text[pos:content_end]
            if line_slice.strip():
                chunk_start = pos
                while chunk_start < content_end:
                    rem = content_end - chunk_start
                    if rem <= MAX_SEGMENT_CHARS:
                        chunk_end = content_end
                    else:
                        window = text[chunk_start : chunk_start + MAX_SEGMENT_CHARS]
                        split_rel = max(window.rfind(". "), window.rfind("; "), window.rfind(" "))
                        split_rel = MAX_SEGMENT_CHARS if split_rel <= MAX_SEGMENT_CHARS // 3 else (split_rel + 1)
                        chunk_end = chunk_start + split_rel
                    seg_str = text[chunk_start:chunk_end]
                    if seg_str.strip():
                        segments.append(
                            CoreSegment(
                                id=len(segments) + 1,
                                start=chunk_start,
                                end=chunk_end,
                                text=seg_str,
                            )
                        )
                        if len(segments) > MAX_SEGMENTS:
                            break
                    chunk_start = chunk_end
        if nl < 0 or len(segments) > MAX_SEGMENTS:
            break
        pos = nl + 1
    return segments


def map_semantic_selection_to_spans(
    seg: CoreSegment,
    matched_texts: Sequence[str],
) -> Tuple[List[Tuple[int, int]], bool]:
    cleaned = [m for m in matched_texts if isinstance(m, str) and m.strip()]
    if not cleaned:
        return [(seg.start, seg.end)], True

    local_spans: List[Tuple[int, int]] = []
    for sub in cleaned:
        cand = sub if sub in seg.text else sub.strip()
        if not cand or cand not in seg.text:
            return [(seg.start, seg.end)], True
        search_from = 0
        found_any = False
        while True:
            idx = seg.text.find(cand, search_from)
            if idx < 0:
                break
            found_any = True
            local_spans.append((seg.start + idx, seg.start + idx + len(cand)))
            search_from = idx + len(cand)
        if not found_any:
            return [(seg.start, seg.end)], True

    if not local_spans:
        return [(seg.start, seg.end)], True
    return local_spans, False


def build_default_semantic_provider() -> Optional[HardenedOpenAISemanticProvider]:
    base_url = os.environ.get("MASKING_LLM_BASE_URL", "").strip()
    model = os.environ.get("MASKING_TEXT_MODEL", "").strip()
    api_key = os.environ.get("MASKING_LLM_KEY", "").strip()
    if not base_url or not model:
        return None
    try:
        timeout_sec = float(os.environ.get("MASKING_LLM_TIMEOUT_SEC", "30"))
    except ValueError:
        timeout_sec = 30.0
    try:
        budget = int(os.environ.get("MASKING_LLM_TOKEN_BUDGET", "24000"))
    except ValueError:
        budget = 24_000
    return HardenedOpenAISemanticProvider(
        base_url=base_url,
        api_key=api_key,
        model=model,
        timeout_sec=timeout_sec,
        token_budget=budget,
    )


class SharedMaskingEngine:
    """Unified, framework-agnostic hybrid masking engine."""

    def __init__(
        self,
        llm_provider: Any = None,
        *,
        llm_timeout_sec: float = 30.0,
        max_text_length: Optional[int] = None,
    ) -> None:
        self.llm_provider = llm_provider
        self.llm_timeout_sec = llm_timeout_sec
        self.max_text_length = max_text_length or get_configured_max_web_chars()
        self.structural_analyzer = StructuralEntityAnalyzer()

    def _run_sync_deterministic_stage(
        self,
        text: str,
        policy_v2: PolicySpecV2,
        mode: DetectionMode,
    ) -> Tuple[List[RawCandidateHit], List[Dict[str, Any]]]:
        norm_view = normalize_for_detection(text)
        raw_hits: List[RawCandidateHit] = []

        # 1) Policy deterministic rules (`keyword`, `regex`, `context`, `label_value`, `fuzzy`)
        raw_hits.extend(evaluate_policy_deterministic_rules(norm_view, policy_v2.rules))

        # 2) Comprehensive 6-domain Default PII & Infrastructure Security suite
        raw_hits.extend(run_default_pii_recognizers(
            norm_view, disabled_optional_ids=set(policy_v2.disabled_optional_pii_ids),
            mandatory_only=not policy_v2.enable_default_pii,
        ))

        # 3) Schema / Column inspection + Structural Contextual Analyzer in `balanced` & `ai_precision`
        schema_recommendations: List[Dict[str, Any]] = []
        if mode in ("balanced", "ai_precision"):
            schema_rules = [r for r in policy_v2.rules if r.type == "schema"]
            recs, schema_hits = inspect_schema_and_detect_columns(text, schema_rules)
            schema_recommendations = recs
            raw_hits.extend(schema_hits)
            if policy_v2.enable_ner:
                active_cats = {r.category for r in policy_v2.rules}
                raw_hits.extend(self.structural_analyzer.detect(norm_view, active_cats))
        else:
            # Even in fast mode, honor explicit user-authored `schema` rules if present
            schema_rules = [r for r in policy_v2.rules if r.type == "schema"]
            if schema_rules:
                recs, schema_hits = inspect_schema_and_detect_columns(text, schema_rules)
                schema_recommendations = recs
                raw_hits.extend(schema_hits)

        return raw_hits, schema_recommendations

    async def analyze(
        self,
        text: str,
        policy: Any,
        *,
        mode: Optional[DetectionMode] = None,
        sensitivity: Optional[int] = None,
        operator_settings: Optional[OperatorSettings] = None,
        include_masked_text: bool = True,
        run_verifier: bool = True,
        policy_sources: Optional[Sequence[str]] = None,
        policy_version: Optional[str] = None,
    ) -> Dict[str, Any]:
        started = time.monotonic()
        if len(text) > self.max_text_length:
            raise ValueError("text limit")

        policy_v2 = PolicySpecV2.from_any(policy, policy_version=policy_version or "2.0.0")
        effective_mode: DetectionMode = mode or ("ai_precision" if True else "balanced")
        effective_sens = policy_v2.sensitivity if sensitivity is None else max(0, min(100, int(sensitivity)))
        op_cfg = operator_settings or OperatorSettings()

        warnings: List[str] = []
        raw_hits, schema_recommendations = await asyncio.to_thread(
            self._run_sync_deterministic_stage,
            text,
            policy_v2,
            effective_mode,
        )

        # Semantic LLM stage (only in `ai_precision` mode; additive only — can NEVER delete deterministic hits)
        policy_sem_rules = [r for r in policy_v2.rules if r.type == "semantic"]
        all_sem_rules: List[RuleSpecV2] = (
            (list(BUILTIN_SEMANTIC_RULES) if policy_v2.enable_default_pii else []) + policy_sem_rules
        )
        sem_rule_map = {r.id: r for r in all_sem_rules}

        segments: List[CoreSegment] = []
        llm_call_count = 0
        llm_estimated_tokens = 0

        needs_semantic = effective_mode == "ai_precision" or any(rule.mandatory for rule in policy_sem_rules)
        if needs_semantic and all_sem_rules and text.strip():
            segments = await asyncio.to_thread(segment_text_for_semantic, text, self.max_text_length)
            if not policy_v2.enable_text_llm:
                warnings.append("semantic_detection_disabled")
            elif self.llm_provider is None:
                warnings.append("text_llm_unavailable")
            elif segments:
                seg_by_id = {s.id: s for s in segments}
                allowed_sem_ids = set(sem_rule_map.keys())
                try:
                    # Convert CoreSegment -> compatible model object for legacy injected test providers too
                    from models.masking_policy import Rule as V1Rule
                    from models.text_masking import TextSegment as V1Segment

                    v1_segs = [V1Segment(id=s.id, start=s.start, end=s.end, text=s.text) for s in segments]
                    v1_rules = [
                        V1Rule(
                            id=r.id if not r.id.startswith("builtin.") else r.id,
                            type="semantic",
                            category=r.category,
                            instruction=r.instruction,
                            positive_examples=r.positive_examples[:10],
                            negative_examples=r.negative_examples[:10],
                        )
                        for r in all_sem_rules
                    ]
                    selections = await asyncio.wait_for(
                        self.llm_provider.classify(v1_segs, v1_rules),
                        timeout=self.llm_timeout_sec,
                    )
                    llm_call_count = int(getattr(self.llm_provider, "last_call_count", 1) or 1)
                    llm_estimated_tokens = int(getattr(self.llm_provider, "last_estimated_tokens", 0) or 0)
                    if getattr(self.llm_provider, "budget_exceeded", False):
                        warnings.append("text_llm_token_budget_exceeded")

                    for sel in selections:
                        sid = int(getattr(sel, "segment_id", -1))
                        rid = str(getattr(sel, "rule_id", ""))
                        m_texts = getattr(sel, "matched_texts", []) or []
                        if sid not in seg_by_id or rid not in allowed_sem_ids:
                            warnings.append("text_llm_invalid_selection")
                            continue
                        seg = seg_by_id[sid]
                        s_rule = sem_rule_map[rid]
                        mapped_spans, used_fallback = map_semantic_selection_to_spans(seg, m_texts)
                        for ms, me in mapped_spans:
                            raw_hits.append(
                                RawCandidateHit(
                                    start=ms,
                                    end=me,
                                    rule_id=s_rule.id,
                                    category=s_rule.category,
                                    source="semantic_llm",
                                    confidence_type="semantic_llm",
                                    confidence_score=0.72 if used_fallback else 0.85,
                                    mandatory=s_rule.mandatory,
                                    severity=s_rule.severity,
                                    forbid_partial_or_reversible=s_rule.forbid_partial_or_reversible,
                                    whole_segment_fallback=used_fallback,
                                )
                            )
                except asyncio.TimeoutError:
                    warnings.append("text_llm_timeout")
                except Exception:
                    warnings.append("text_llm_failed")

        masked_text, resolved_spans = await asyncio.to_thread(
            fuse_and_resolve_spans,
            text,
            raw_hits,
            sensitivity=effective_sens,
            operator_settings=op_cfg,
            policy_version=policy_v2.policy_version,
        )

        verification: Optional[Dict[str, Any]] = None
        if run_verifier:
            verification = await asyncio.to_thread(
                verify_masked_output,
                masked_text,
                policy_v2,
                applied_operator=op_cfg.default_operator,
            )

        utf16_total = build_utf16_offset_table(text)[-1]
        unique_warnings = sorted(set(warnings))
        status = "partial" if unique_warnings else "completed"
        capabilities = inspect_runtime_engine_capabilities(self.llm_provider)

        result: Dict[str, Any] = {
            "status": status,
            "requires_review": True,
            "automated_release_allowed": False,
            "detector_version": DETECTOR_VERSION,
            "policy_version": policy_v2.policy_version,
            "detection_mode": effective_mode,
            "sensitivity": effective_sens,
            "confidence_floor": sensitivity_to_confidence_floor(effective_sens),
            "engine_capabilities": capabilities,
            "llm_metrics": {
                "call_count": llm_call_count,
                "estimated_tokens": llm_estimated_tokens,
            },
            "text_meta": {
                "char_length": len(text),
                "byte_length": len(text.encode("utf-8")),
                "utf16_length": utf16_total,
                "segment_count": len(segments),
                "offset_unit": "python_codepoint_and_utf16",
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            },
            "detection_count": len(resolved_spans),
            "detections": [sp.to_public_dict() for sp in resolved_spans],
            "schema_recommendations": schema_recommendations,
            "verification": verification,
            "warnings": unique_warnings,
            "policy_sources": list(policy_sources or ["builtin"]),
            "elapsed_ms": round((time.monotonic() - started) * 1000),
        }
        if include_masked_text:
            result["masked_text"] = masked_text
        return result
