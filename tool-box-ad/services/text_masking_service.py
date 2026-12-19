"""Hybrid AI Text Masking Service delegating to the pure-Python `SharedMaskingEngine`.

Maintains 100% backward compatibility with all Phase 1~2 public symbols (`TextMaskingEngine`,
`OpenAICompatibleTextSemanticProvider`, `build_semantic_provider_from_env`, `build_utf16_offset_table`,
`segment_text`, `map_semantic_selection_to_spans`, `format_replacement`, `merge_raw_hits_and_mask`,
`run_text_masking`) while adding Phase 3 capabilities:
- 3 Detection Modes (`fast`, `balanced`, `ai_precision`)
- Sensitivity calibration (`0..100`) without disabling mandatory rules
- All 12 Masking Operators + per-category overrides + consistent pseudonymization
- Unicode normalization with index projection, multi-line context, fuzzy, label-value, schema recognizers
- Post-masking deterministic `ResultVerifier`
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple, Union

from models.masking_policy import Policy, Rule
from models.text_masking import SemanticSelection, TextSegment
from services.masking_core.engine import (
    SharedMaskingEngine,
    build_default_semantic_provider,
    get_configured_max_web_chars,
)
from services.masking_core.providers import (
    CoreSegment,
    HardenedOpenAISemanticProvider,
    inspect_runtime_engine_capabilities,
)
from services.masking_core.types import (
    DetectionMode,
    OperatorSettings,
    PolicySpecV2,
    build_utf16_offset_table,
)
from services.masking_rules import MAX_TEXT_LENGTH

MAX_SEGMENTS = 2500
MAX_SEGMENT_CHARS = 500
DEFAULT_LLM_TIMEOUT_SEC = 30.0


class SemanticTextProvider(Protocol):
    async def classify(
        self,
        segments: Sequence[TextSegment],
        rules: Sequence[Rule],
    ) -> List[SemanticSelection]:
        ...


class OpenAICompatibleTextSemanticProvider(HardenedOpenAISemanticProvider):
    """Backward-compatible alias over `HardenedOpenAISemanticProvider` returning `SemanticSelection` models."""

    async def classify(
        self,
        segments: Sequence[TextSegment],
        rules: Sequence[Rule],
    ) -> List[SemanticSelection]:
        core_sels = await super().classify(segments, rules)
        return [
            SemanticSelection(
                segment_id=s.segment_id,
                rule_id=s.rule_id,
                matched_texts=list(s.matched_texts),
            )
            for s in core_sels
        ]


def build_semantic_provider_from_env() -> Optional[OpenAICompatibleTextSemanticProvider]:
    base_url = os.environ.get("MASKING_LLM_BASE_URL", "").strip()
    model = os.environ.get("MASKING_TEXT_MODEL", "").strip()
    api_key = os.environ.get("MASKING_LLM_KEY", "").strip()
    if not base_url or not model:
        return None
    try:
        timeout_sec = float(os.environ.get("MASKING_LLM_TIMEOUT_SEC", str(DEFAULT_LLM_TIMEOUT_SEC)))
    except ValueError:
        timeout_sec = DEFAULT_LLM_TIMEOUT_SEC
    return OpenAICompatibleTextSemanticProvider(
        base_url=base_url,
        api_key=api_key,
        model=model,
        timeout_sec=max(1.0, min(timeout_sec, 120.0)),
    )


def segment_text(text: str, max_len: int = MAX_TEXT_LENGTH) -> List[TextSegment]:
    from services.masking_core.engine import segment_text_for_semantic

    segs = segment_text_for_semantic(text, max_length=max_len)
    return [TextSegment(id=s.id, start=s.start, end=s.end, text=s.text) for s in segs]


def map_semantic_selection_to_spans(
    seg: TextSegment,
    matched_texts: Sequence[str],
) -> Tuple[List[Tuple[int, int]], bool]:
    from services.masking_core.engine import map_semantic_selection_to_spans as _core_map

    return _core_map(CoreSegment(id=seg.id, start=seg.start, end=seg.end, text=seg.text), matched_texts)


def format_replacement(category: str, span_len: int, mask_style: str) -> str:
    if mask_style == "fixed_redacted":
        return "[REDACTED]"
    if mask_style == "redact_blocks":
        return "█" * max(4, min(span_len, 16))
    if mask_style == "asterisk":
        return "*" * max(4, min(span_len, 24))
    safe_cat = re.sub(r"[^A-Za-z0-9_.-]+", "_", category.strip()).upper() or "SENSITIVE"
    return f"[MASKED:{safe_cat}]"


def merge_raw_hits_and_mask(
    text: str,
    raw_hits: Sequence[Tuple[int, int, str, str, str, bool]],
    mask_style: str = "category_tag",
) -> Tuple[str, List[Dict[str, Any]]]:
    """Legacy helper retained for Phase 1~2 unit & benchmark callers."""
    utf16_table = build_utf16_offset_table(text)
    valid_hits = [
        (s, e, rid, cat, src, fb)
        for (s, e, rid, cat, src, fb) in raw_hits
        if 0 <= s < e <= len(text)
    ]
    if not valid_hits:
        return text, []

    sorted_hits = sorted(valid_hits, key=lambda h: (h[0], -(h[1] - h[0]), h[2]))
    merged_clusters: List[Dict[str, Any]] = []
    for start, end, rid, cat, src, fb in sorted_hits:
        if not merged_clusters or start >= merged_clusters[-1]["end"]:
            merged_clusters.append(
                {
                    "start": start,
                    "end": end,
                    "primary_category": cat,
                    "primary_len": end - start,
                    "categories": {cat},
                    "rule_ids": {rid},
                    "sources": {src},
                    "whole_segment_fallback": bool(fb),
                }
            )
        else:
            cur = merged_clusters[-1]
            if (end - start) > cur["primary_len"]:
                cur["primary_category"] = cat
                cur["primary_len"] = end - start
            cur["end"] = max(cur["end"], end)
            cur["categories"].add(cat)
            cur["rule_ids"].add(rid)
            cur["sources"].add(src)
            cur["whole_segment_fallback"] = cur["whole_segment_fallback"] or bool(fb)

    detections: List[Dict[str, Any]] = []
    for idx, cluster in enumerate(merged_clusters, start=1):
        s, e = cluster["start"], cluster["end"]
        primary_cat = cluster["primary_category"]
        replacement = format_replacement(primary_cat, e - s, mask_style)
        detections.append(
            {
                "id": f"det-{idx}",
                "detection_id": f"det-{idx}",
                "start": s,
                "end": e,
                "codepoint_start": s,
                "codepoint_end": e,
                "utf16_start": utf16_table[s],
                "utf16_end": utf16_table[e],
                "length": e - s,
                "category": primary_cat,
                "categories": sorted(cluster["categories"]),
                "rule_id": sorted(cluster["rule_ids"])[0],
                "rule_ids": sorted(cluster["rule_ids"]),
                "source": sorted(cluster["sources"])[0],
                "sources": sorted(cluster["sources"]),
                "replacement": replacement,
                "whole_segment_fallback": cluster["whole_segment_fallback"],
            }
        )

    masked = text
    for det in reversed(detections):
        masked = masked[: det["start"]] + det["replacement"] + masked[det["end"] :]
    return masked, detections


class TextMaskingEngine:
    """Hybrid deterministic + structural + semantic text masking engine wrapping `SharedMaskingEngine`."""

    def __init__(
        self,
        llm_provider: Optional[Any] = None,
        llm_timeout_sec: float = DEFAULT_LLM_TIMEOUT_SEC,
        max_text_length: Optional[int] = None,
    ) -> None:
        self.llm_provider = llm_provider
        self.llm_timeout_sec = llm_timeout_sec
        self.core_engine = SharedMaskingEngine(
            llm_provider=llm_provider,
            llm_timeout_sec=llm_timeout_sec,
            max_text_length=max_text_length or get_configured_max_web_chars(),
        )

    async def run(
        self,
        text: str,
        policy: Union[Policy, PolicySpecV2, Dict[str, Any]],
        *,
        include_masked_text: bool = True,
        mask_style: str = "category_tag",
        operator: Optional[str] = None,
        custom_char: str = "█",
        custom_label: str = "REDACTED",
        date_granularity: str = "month",
        category_operators: Optional[Dict[str, str]] = None,
        detection_mode: Optional[DetectionMode] = None,
        sensitivity: Optional[int] = None,
        policy_sources: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        op_settings = OperatorSettings.from_legacy_mask_style(
            mask_style=mask_style,
            operator=operator,
            category_operators=category_operators,
            custom_char=custom_char,
            custom_label=custom_label,
            date_granularity=date_granularity,
        )
        eff_mode: DetectionMode = detection_mode or "ai_precision"
        return await self.core_engine.analyze(
            text,
            policy,
            mode=eff_mode,
            sensitivity=sensitivity,
            operator_settings=op_settings,
            include_masked_text=include_masked_text,
            policy_sources=policy_sources,
        )


async def run_text_masking(
    text: str,
    policy: Union[Policy, PolicySpecV2, Dict[str, Any]],
    *,
    include_masked_text: bool = True,
    mask_style: str = "category_tag",
    operator: Optional[str] = None,
    custom_char: str = "█",
    custom_label: str = "REDACTED",
    date_granularity: str = "month",
    category_operators: Optional[Dict[str, str]] = None,
    detection_mode: Optional[DetectionMode] = None,
    sensitivity: Optional[int] = None,
    policy_sources: Optional[Sequence[str]] = None,
    llm_provider: Optional[Any] = None,
) -> Dict[str, Any]:
    provider = llm_provider if llm_provider is not None else (
        build_default_semantic_provider() if (detection_mode in (None, "ai_precision")) else None
    )
    engine = TextMaskingEngine(llm_provider=provider)
    return await engine.run(
        text,
        policy,
        include_masked_text=include_masked_text,
        mask_style=mask_style,
        operator=operator,
        custom_char=custom_char,
        custom_label=custom_label,
        date_granularity=date_granularity,
        category_operators=category_operators,
        detection_mode=detection_mode,
        sensitivity=sensitivity,
        policy_sources=policy_sources,
    )


def get_text_masking_capabilities(injected_provider: Any = None) -> Dict[str, Any]:
    caps = inspect_runtime_engine_capabilities(injected_provider)
    caps["max_web_chars"] = get_configured_max_web_chars()
    caps["supported_operators"] = [
        "asterisk",
        "custom_char",
        "category_label",
        "custom_label",
        "redact_delete",
        "partial_mask",
        "pseudonym",
        "synthetic_random",
        "hmac_token",
        "numeric_bucket",
        "date_generalize",
        "column_drop",
    ]
    caps["supported_modes"] = ["fast", "balanced", "ai_precision"]
    return caps
