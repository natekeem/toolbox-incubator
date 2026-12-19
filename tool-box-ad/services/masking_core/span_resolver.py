"""Score Fusion & Conservative Overlap Span Resolver.

Invariants:
1. Sensitivity slider (`0..100`) maps to a non-mandatory confidence floor, NEVER to a fake probability display,
   and NEVER disables `mandatory=True` detections.
2. LLM cannot remove deterministic detections (all deterministic hits enter fusion directly; LLM only adds hits).
3. Overlapping or nested detections are merged via the Union Safety Principle (`[min_start, max_end)`) so
   the tail of a wider or overlapping sensitive span is NEVER left exposed.
4. Replaces end-to-start on `original_text` and emits exact Python code-point & JS UTF-16 offsets.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from services.masking_core.operators import EphemeralPseudonymSession, compute_operator_replacement
from services.masking_core.types import (
    DETECTOR_VERSION,
    SEVERITY_RANK,
    ConfidenceType,
    DetectionSpan,
    OperatorSettings,
    RawCandidateHit,
    SeverityLevel,
    build_utf16_offset_table,
    has_astral_chars,
)

CONFIDENCE_TYPE_PRIORITY: Dict[str, int] = {
    "manual": 7,
    "verified_checksum": 6,
    "deterministic_pattern": 5,
    "contextual_rule": 4,
    "fuzzy_match": 3,
    "ner_model": 2,
    "semantic_llm": 1,
}


def sensitivity_to_confidence_floor(sensitivity: int) -> float:
    """Map UI sensitivity knob (0..100, default 65) to a calibrated confidence floor in `[0.35, 0.92]`.

    - sensitivity = 100 (최고 민감도 / 보수적 보호) -> floor 0.35 (accepts low-confidence fuzzy/contextual cues)
    - sensitivity = 65  (기본 권장 균형)           -> floor 0.58
    - sensitivity = 0   (최소 오탐 / 고정밀 위주)   -> floor 0.92 (mandatory rules still ALWAYS active!)
    """
    clamped = max(0, min(100, int(sensitivity)))
    return round(0.92 - (clamped / 100.0) * 0.57, 4)


def fuse_and_resolve_spans(
    original_text: str,
    candidates: Sequence[RawCandidateHit],
    *,
    sensitivity: int = 65,
    operator_settings: Optional[OperatorSettings] = None,
    policy_version: str = "2.0.0",
    detector_version: str = DETECTOR_VERSION,
) -> Tuple[str, List[DetectionSpan]]:
    """Filter non-mandatory hits below sensitivity floor, fuse scores, union-merge overlaps, and apply operators."""
    op_cfg = operator_settings or OperatorSettings()
    n_len = len(original_text)
    conf_floor = sensitivity_to_confidence_floor(sensitivity)

    filtered: List[RawCandidateHit] = []
    for h in candidates:
        if not (0 <= h.start < h.end <= n_len):
            continue
        score = h.confidence_score if h.confidence_score is not None else 0.75
        if not h.mandatory and h.source != "manual" and score < conf_floor:
            continue
        filtered.append(h)

    if not filtered:
        return original_text, []

    utf16_table = build_utf16_offset_table(original_text) if has_astral_chars(original_text) else None

    # Sort ascending by start, then longest span first, then mandatory & higher score first
    ordered = sorted(
        filtered,
        key=lambda h: (
            h.start,
            -(h.end - h.start),
            0 if h.mandatory else 1,
            -(h.confidence_score or 0.75),
            h.rule_id,
        ),
    )

    clusters: List[Dict[str, Any]] = []
    for h in ordered:
        h_score = h.confidence_score if h.confidence_score is not None else 0.75
        if not clusters or h.start >= clusters[-1]["end"]:
            clusters.append(
                {
                    "start": h.start,
                    "end": h.end,
                    "primary_rule_id": h.rule_id,
                    "primary_category": h.category,
                    "primary_source": h.source,
                    "primary_conf_type": h.confidence_type,
                    "primary_rank": (
                        1 if h.mandatory else 0,
                        SEVERITY_RANK.get(h.severity, 2),
                        CONFIDENCE_TYPE_PRIORITY.get(h.confidence_type, 1),
                        h_score,
                        h.end - h.start,
                    ),
                    "primary_severity": h.severity,
                    "scores_by_source": {h.source: h_score},
                    "categories": {h.category},
                    "rule_ids": {h.rule_id},
                    "sources": {h.source},
                    "mandatory": bool(h.mandatory),
                    "forbid_partial_or_reversible": bool(h.forbid_partial_or_reversible),
                    "whole_segment_fallback": bool(h.whole_segment_fallback),
                }
            )
        else:
            cur = clusters[-1]
            # Union Safety Principle: cover [cur.start, max(cur.end, h.end))
            cur["end"] = max(cur["end"], h.end)
            cur["categories"].add(h.category)
            cur["rule_ids"].add(h.rule_id)
            cur["sources"].add(h.source)
            cur["mandatory"] = cur["mandatory"] or bool(h.mandatory)
            cur["forbid_partial_or_reversible"] = cur["forbid_partial_or_reversible"] or bool(
                h.forbid_partial_or_reversible
            )
            cur["whole_segment_fallback"] = cur["whole_segment_fallback"] or bool(h.whole_segment_fallback)
            prev_src_score = cur["scores_by_source"].get(h.source, 0.0)
            if h_score > prev_src_score:
                cur["scores_by_source"][h.source] = h_score

            cand_rank = (
                1 if h.mandatory else 0,
                SEVERITY_RANK.get(h.severity, 2),
                CONFIDENCE_TYPE_PRIORITY.get(h.confidence_type, 1),
                h_score,
                h.end - h.start,
            )
            if cand_rank > cur["primary_rank"]:
                cur["primary_rank"] = cand_rank
                cur["primary_rule_id"] = h.rule_id
                cur["primary_category"] = h.category
                cur["primary_source"] = h.source
                cur["primary_conf_type"] = h.confidence_type
                cur["primary_severity"] = h.severity

    all_raw_slices = {original_text[c["start"] : c["end"]] for c in clusters}
    pseudo_session = EphemeralPseudonymSession(all_raw_slices, seed=op_cfg.pseudonym_seed)

    resolved_spans: List[DetectionSpan] = []
    for idx, c in enumerate(clusters, start=1):
        s = c["start"]
        e = c["end"]
        src_scores = list(c["scores_by_source"].values())
        if len(src_scores) == 1:
            fused_score = src_scores[0]
        else:
            # Noisy-OR fusion across independent sources (`rule` + `pii_recognizer` + `semantic_llm`)
            prod_miss = 1.0
            for sc in sorted(src_scores, reverse=True):
                prod_miss *= max(0.01, 1.0 - min(0.99, sc))
            fused_score = min(0.995, max(src_scores[0], 1.0 - prod_miss))

        raw_slice = original_text[s:e]
        replacement, applied_op = compute_operator_replacement(
            raw_slice,
            c["primary_category"],
            forbid_partial_or_reversible=c["mandatory"] or c["forbid_partial_or_reversible"],
            settings=op_cfg,
            pseudo_session=pseudo_session,
        )

        det_id = f"det-{idx}"
        # Maintain legacy `"rule"` / `"text_llm"` compatibility in `sources` alongside granular source tags
        expanded_sources = set(c["sources"])
        if expanded_sources.intersection({"regex", "keyword", "context", "label_value", "schema", "fuzzy", "pii_recognizer"}):
            expanded_sources.add("rule")
        if "semantic_llm" in expanded_sources:
            expanded_sources.add("text_llm")
        sources_sorted = sorted(expanded_sources)
        resolved_spans.append(
            DetectionSpan(
                detection_id=det_id,
                rule_id=c["primary_rule_id"],
                rule_ids=sorted(c["rule_ids"]),
                category=c["primary_category"],
                categories=sorted(c["categories"]),
                source=c["primary_source"],
                sources=sources_sorted,
                start=s,
                end=e,
                utf16_start=utf16_table[s] if utf16_table is not None else s,
                utf16_end=utf16_table[e] if utf16_table is not None else e,
                confidence_type=c["primary_conf_type"],
                confidence_score=fused_score,
                mandatory=c["mandatory"],
                forbid_partial_or_reversible=c["mandatory"] or c["forbid_partial_or_reversible"],
                requires_review=True,
                policy_version=policy_version,
                detector_version=detector_version,
                whole_segment_fallback=c["whole_segment_fallback"],
                replacement=replacement,
                applied_operator=applied_op,
                severity=c["primary_severity"],
            )
        )

    # Single O(N) forward pass so multi-span chunks never copy large strings O(K*N) times
    pieces: List[str] = []
    cursor = 0
    for sp in resolved_spans:
        if sp.start > cursor:
            pieces.append(original_text[cursor : sp.start])
        pieces.append(sp.replacement)
        cursor = sp.end
    if cursor < n_len:
        pieces.append(original_text[cursor:])
    masked = "".join(pieces)

    return masked, resolved_spans
