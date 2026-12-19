"""Core data structures for the pure-Python Shared Masking Core.

Zero FastAPI/HTTP, database, or UI dependencies.
Shared across Text Masking, Image OCR Span Reverse-Mapping, and Local Agent Runtime.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Literal, Optional

_ASTRAL_CHAR_RE = re.compile(r"[\U00010000-\U0010FFFF]")


def has_astral_chars(text: str) -> bool:
    """Return True only if `text` contains non-BMP characters requiring 2 UTF-16 code units."""
    return _ASTRAL_CHAR_RE.search(text) is not None

DETECTOR_VERSION = "3.0.0"
DEFAULT_POLICY_VERSION = "2.0.0"

DetectionMode = Literal["fast", "balanced", "ai_precision"]

ConfidenceType = Literal[
    "verified_checksum",
    "deterministic_pattern",
    "contextual_rule",
    "fuzzy_match",
    "ner_model",
    "semantic_llm",
    "manual",
]

OperatorName = Literal[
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

RuleTypeV2 = Literal[
    "keyword",
    "regex",
    "context",
    "label_value",
    "schema",
    "fuzzy",
    "semantic",
]

SeverityLevel = Literal["critical", "high", "medium", "advisory"]

SEVERITY_RANK: Dict[str, int] = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "advisory": 1,
}


def build_utf16_offset_table(text: str) -> List[int]:
    """Map Python Unicode code-point index `0..len(text)` to JavaScript UTF-16 code-unit offset."""
    table = [0] * (len(text) + 1)
    acc = 0
    for idx, ch in enumerate(text):
        acc += 2 if ord(ch) > 0xFFFF else 1
        table[idx + 1] = acc
    return table


@dataclass
class RuleSpecV2:
    """Pure-Python representation of a v1.0 or v2.0 detection rule."""

    id: str
    type: RuleTypeV2
    category: str
    values: List[str] = field(default_factory=list)
    pattern: str = ""
    instruction: str = ""
    positive_examples: List[str] = field(default_factory=list)
    negative_examples: List[str] = field(default_factory=list)
    mandatory: bool = False
    severity: SeverityLevel = "high"
    min_confidence: float = 0.60
    context_follow_lines: int = 2
    required_proximity_terms: List[str] = field(default_factory=list)
    negative_context_terms: List[str] = field(default_factory=list)
    exclude_values: List[str] = field(default_factory=list)
    exclude_pattern: str = ""
    fuzzy_max_distance: int = 1
    column_names: List[str] = field(default_factory=list)
    forbid_partial_or_reversible: bool = False
    mask_value_only: bool = False

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "RuleSpecV2":
        rtype = str(raw.get("type") or "keyword")
        return cls(
            id=str(raw["id"]),
            type=rtype,  # type: ignore[arg-type]
            category=str(raw["category"]),
            values=list(raw.get("values") or []),
            pattern=str(raw.get("pattern") or ""),
            instruction=str(raw.get("instruction") or ""),
            positive_examples=list(raw.get("positive_examples") or []),
            negative_examples=list(raw.get("negative_examples") or []),
            mandatory=bool(raw.get("mandatory", False)),
            severity=str(raw.get("severity") or "high"),  # type: ignore[arg-type]
            min_confidence=float(raw.get("min_confidence", 0.60)),
            context_follow_lines=int(raw.get("context_follow_lines", 2 if rtype == "context" else 0)),
            required_proximity_terms=list(raw.get("required_proximity_terms") or []),
            negative_context_terms=list(raw.get("negative_context_terms") or []),
            exclude_values=list(raw.get("exclude_values") or []),
            exclude_pattern=str(raw.get("exclude_pattern") or ""),
            fuzzy_max_distance=int(raw.get("fuzzy_max_distance", 1)),
            column_names=list(raw.get("column_names") or []),
            forbid_partial_or_reversible=bool(raw.get("forbid_partial_or_reversible", False)),
            mask_value_only=bool(raw.get("mask_value_only", False)),
        )

    def to_v2_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "category": self.category,
            "values": list(self.values),
            "pattern": self.pattern,
            "instruction": self.instruction,
            "positive_examples": list(self.positive_examples),
            "negative_examples": list(self.negative_examples),
            "mandatory": self.mandatory,
            "severity": self.severity,
            "min_confidence": self.min_confidence,
            "context_follow_lines": self.context_follow_lines,
            "required_proximity_terms": list(self.required_proximity_terms),
            "negative_context_terms": list(self.negative_context_terms),
            "exclude_values": list(self.exclude_values),
            "exclude_pattern": self.exclude_pattern,
            "fuzzy_max_distance": self.fuzzy_max_distance,
            "column_names": list(self.column_names),
            "forbid_partial_or_reversible": self.forbid_partial_or_reversible,
        }


@dataclass
class PolicySpecV2:
    """Pure-Python representation of a composed Security Policy (compatible with v1.0 and v2.0)."""

    version: str = "2.0"
    policy_version: str = DEFAULT_POLICY_VERSION
    scope: str = "personal"
    enable_default_pii: bool = True
    disabled_optional_pii_ids: List[str] = field(default_factory=list)
    enable_text_llm: bool = True
    enable_vision_llm: bool = False
    enable_ner: bool = True
    padding_px: int = 4
    sensitivity: int = 65
    rules: List[RuleSpecV2] = field(default_factory=list)

    @classmethod
    def from_any(cls, policy_obj: Any, *, policy_version: str = DEFAULT_POLICY_VERSION) -> "PolicySpecV2":
        if isinstance(policy_obj, cls):
            return policy_obj
        if hasattr(policy_obj, "model_dump"):
            raw = policy_obj.model_dump()
        elif isinstance(policy_obj, dict):
            raw = policy_obj
        else:
            raw = {}
        rules = [
            r if isinstance(r, RuleSpecV2) else RuleSpecV2.from_dict(r if isinstance(r, dict) else r.model_dump())
            for r in (raw.get("rules") or [])
        ]
        return cls(
            version=str(raw.get("version") or "2.0"),
            policy_version=str(raw.get("policy_version") or policy_version),
            scope=str(raw.get("scope") or "personal"),
            enable_default_pii=bool(raw.get("enable_default_pii", True)),
            disabled_optional_pii_ids=list(raw.get("disabled_optional_pii_ids") or []),
            enable_text_llm=bool(raw.get("enable_text_llm", True)),
            enable_vision_llm=bool(raw.get("enable_vision_llm", False)),
            enable_ner=bool(raw.get("enable_ner", True)),
            padding_px=int(raw.get("padding_px", 4)),
            sensitivity=int(raw.get("sensitivity", 65)),
            rules=rules,
        )


@dataclass
class RawCandidateHit:
    """Internal candidate hit produced by any recognizer prior to score fusion & overlap union."""

    start: int
    end: int
    rule_id: str
    category: str
    source: str
    confidence_type: ConfidenceType = "deterministic_pattern"
    confidence_score: Optional[float] = 0.90
    mandatory: bool = False
    severity: SeverityLevel = "high"
    forbid_partial_or_reversible: bool = False
    whole_segment_fallback: bool = False


@dataclass
class OperatorSettings:
    """Operator configuration supporting global defaults and per-category overrides."""

    default_operator: OperatorName = "category_label"
    custom_char: str = "█"
    custom_label: str = "REDACTED"
    asterisk_preserve_length: bool = True
    label_style: Literal["masked_tag", "korean_bracket", "fixed_redacted"] = "masked_tag"
    category_operators: Dict[str, OperatorName] = field(default_factory=dict)
    pseudonym_seed: Optional[int] = None
    hmac_secret: Optional[bytes] = None
    hmac_token_hex_len: int = 12
    date_granularity: Literal["month", "quarter", "year", "decade"] = "month"

    @classmethod
    def from_legacy_mask_style(
        cls,
        mask_style: str = "category_tag",
        operator: Optional[str] = None,
        category_operators: Optional[Dict[str, str]] = None,
        custom_char: str = "█",
        custom_label: str = "REDACTED",
        date_granularity: str = "month",
        hmac_secret: Optional[bytes] = None,
        pseudonym_seed: Optional[int] = None,
    ) -> "OperatorSettings":
        cat_ops: Dict[str, OperatorName] = {}
        if category_operators:
            for k, v in category_operators.items():
                if v:
                    cat_ops[str(k)] = v  # type: ignore[assignment]

        if operator:
            return cls(
                default_operator=operator,  # type: ignore[arg-type]
                custom_char=custom_char or "█",
                custom_label=custom_label or "REDACTED",
                label_style="masked_tag",
                category_operators=cat_ops,
                pseudonym_seed=pseudonym_seed,
                hmac_secret=hmac_secret,
                date_granularity=date_granularity,  # type: ignore[arg-type]
            )

        if mask_style == "redact_blocks":
            return cls(
                default_operator="custom_char",
                custom_char="█",
                category_operators=cat_ops,
                hmac_secret=hmac_secret,
                pseudonym_seed=pseudonym_seed,
            )
        if mask_style == "fixed_redacted":
            return cls(
                default_operator="custom_label",
                custom_label="REDACTED",
                label_style="fixed_redacted",
                category_operators=cat_ops,
                hmac_secret=hmac_secret,
                pseudonym_seed=pseudonym_seed,
            )
        if mask_style == "asterisk":
            return cls(
                default_operator="asterisk",
                category_operators=cat_ops,
                hmac_secret=hmac_secret,
                pseudonym_seed=pseudonym_seed,
            )
        if mask_style == "pseudonym":
            return cls(
                default_operator="pseudonym",
                category_operators=cat_ops,
                hmac_secret=hmac_secret,
                pseudonym_seed=pseudonym_seed,
            )
        return cls(
            default_operator="category_label",
            label_style="masked_tag",
            category_operators=cat_ops,
            hmac_secret=hmac_secret,
            pseudonym_seed=pseudonym_seed,
        )


@dataclass
class DetectionSpan:
    """Resolved, raw-text-free detection span conforming to `detection_result.v2.schema.json`."""

    detection_id: str
    rule_id: str
    rule_ids: List[str]
    category: str
    categories: List[str]
    source: str
    sources: List[str]
    start: int
    end: int
    utf16_start: int
    utf16_end: int
    confidence_type: ConfidenceType
    confidence_score: Optional[float]
    mandatory: bool
    forbid_partial_or_reversible: bool
    requires_review: bool
    policy_version: str
    detector_version: str
    whole_segment_fallback: bool
    replacement: str
    applied_operator: str = "category_label"
    severity: SeverityLevel = "high"

    def to_public_dict(self) -> Dict[str, Any]:
        """Serialize without EVER including raw sensitive text."""
        return {
            "id": self.detection_id,
            "detection_id": self.detection_id,
            "rule_id": self.rule_id,
            "rule_ids": list(self.rule_ids),
            "category": self.category,
            "categories": list(self.categories),
            "source": self.source,
            "sources": list(self.sources),
            "start": self.start,
            "end": self.end,
            "codepoint_start": self.start,
            "codepoint_end": self.end,
            "utf16_start": self.utf16_start,
            "utf16_end": self.utf16_end,
            "length": self.end - self.start,
            "confidence_type": self.confidence_type,
            "confidence_score": round(self.confidence_score, 4) if self.confidence_score is not None else None,
            "mandatory": self.mandatory,
            "forbid_partial_or_reversible": self.forbid_partial_or_reversible,
            "requires_review": self.requires_review,
            "policy_version": self.policy_version,
            "detector_version": self.detector_version,
            "whole_segment_fallback": self.whole_segment_fallback,
            "replacement": self.replacement,
            "applied_operator": self.applied_operator,
            "severity": self.severity,
        }
