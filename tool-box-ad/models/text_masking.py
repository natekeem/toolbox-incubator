"""Pydantic models for AI Text Masking requests, segments, and semantic detections."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import Field

from models.masking_policy import StrictPolicyModel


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
    text: str = Field(..., max_length=200_000)
    include_user_defaults: bool = True
    preset_ids: List[str] = Field(default_factory=list, max_length=20)
    policy_ids: List[str] = Field(default_factory=list, max_length=20)
    policy: Optional[Dict[str, Any]] = None
    mask_style: Literal["category_tag", "redact_blocks", "fixed_redacted"] = "category_tag"
