"""Pydantic models for AI Text Masking requests, tabular processing, segments, and semantic detections."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import Field

from models.masking_policy import StrictPolicyModel

MaskStyleLiteral = Literal[
    "category_tag",
    "redact_blocks",
    "fixed_redacted",
    "asterisk",
    "pseudonym",
]

OperatorLiteral = Literal[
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


class TextSegment(StrictPolicyModel):
    id: int = Field(ge=1)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    text: str


class SemanticSelection(StrictPolicyModel):
    segment_id: int
    rule_id: str
    matched_texts: List[str] = Field(default_factory=list, max_length=20)


class SemanticSelections(StrictPolicyModel):
    detections: List[SemanticSelection] = Field(default_factory=list, max_length=2000)


class TextMaskRequest(StrictPolicyModel):
    text: str = Field(..., max_length=1_000_000)
    include_user_defaults: bool = True
    preset_ids: List[str] = Field(default_factory=list, max_length=30)
    policy_ids: List[str] = Field(default_factory=list, max_length=30)
    policy: Optional[Dict[str, Any]] = None
    rules_v2: Optional[List[Dict[str, Any]]] = Field(default=None, max_length=200)
    enable_default_pii: bool = True
    disabled_optional_pii_ids: List[str] = Field(default_factory=list, max_length=60)
    detection_mode: Optional[Literal["fast", "balanced", "ai_precision"]] = None
    sensitivity: int = Field(default=65, ge=0, le=100)
    mask_style: MaskStyleLiteral = "category_tag"
    operator: Optional[OperatorLiteral] = None
    custom_char: str = Field(default="█", max_length=4)
    custom_label: str = Field(default="REDACTED", max_length=40)
    date_granularity: Literal["month", "quarter", "year", "decade"] = "month"
    category_operators: Dict[str, OperatorLiteral] = Field(default_factory=dict)


class TabularInspectRequest(StrictPolicyModel):
    text: str = Field(..., max_length=1_000_000)
    delimiter: Optional[Literal[",", "\t"]] = None
    max_preview_rows: int = Field(default=50, ge=1, le=200)
    include_user_defaults: bool = True
    preset_ids: List[str] = Field(default_factory=list, max_length=30)
    policy_ids: List[str] = Field(default_factory=list, max_length=30)


class TableColumnPlan(StrictPolicyModel):
    index: int = Field(ge=0, lt=512)
    action: Literal["auto", "keep", "mask", "drop"] = "auto"
    operator: Optional[OperatorLiteral] = None
    header: Optional[str] = Field(default=None, max_length=200)


class TabularApplyRequest(StrictPolicyModel):
    text: str = Field(..., max_length=1_000_000)
    delimiter: Optional[Literal[",", "\t"]] = None
    include_user_defaults: bool = True
    preset_ids: List[str] = Field(default_factory=list, max_length=30)
    policy_ids: List[str] = Field(default_factory=list, max_length=30)
    drop_columns: List[str] = Field(default_factory=list, max_length=100)
    mask_all_in_columns: List[str] = Field(default_factory=list, max_length=100)
    column_operators: Dict[str, str] = Field(default_factory=dict)
    selected_cells: List[Dict[str, int]] = Field(default_factory=list, max_length=5000)
    default_operator: OperatorLiteral = "category_label"
    sensitivity: int = Field(default=65, ge=0, le=100)
    neutralize_formulas: bool = True
    columns: List[TableColumnPlan] = Field(default_factory=list, max_length=512)


class TextEdit(StrictPolicyModel):
    utf16_start: int = Field(ge=0)
    utf16_end: int = Field(gt=0)
    replacement: str = Field(max_length=1_000_000)


class TextPreviewSpan(StrictPolicyModel):
    id: str = Field(max_length=128)
    category: str = Field(max_length=80)
    utf16_start: int = Field(ge=0)
    utf16_end: int = Field(gt=0)


class TextTransformRequest(StrictPolicyModel):
    analysis: TextMaskRequest
    review_receipt: str = Field(max_length=1_500_000)
    spans: List[TextPreviewSpan] = Field(max_length=4000)
    operator: OperatorLiteral
    category_operators: Dict[str, OperatorLiteral] = Field(default_factory=dict)
    custom_char: str = Field(default="█", max_length=4)
    custom_label: str = Field(default="REDACTED", max_length=40)
    date_granularity: Literal["month", "quarter", "year", "decade"] = "month"


class TextExportRequest(StrictPolicyModel):
    analysis: TextMaskRequest
    review_receipt: str = Field(max_length=1_500_000)
    checked: Literal[True]
    edits: Optional[List[TextEdit]] = Field(default=None, max_length=4000)
    edited_text: Optional[str] = Field(default=None, max_length=2_000_000)
    table_format: Optional[Literal["csv", "tsv", "txt"]] = None
