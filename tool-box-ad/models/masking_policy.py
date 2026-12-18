"""Shared Security Policy models conforming strictly to frozen `contracts/policy.schema.json` (v1.0).

Shared between AI Text Masking (`text-masking`) and AI Image Masking (`image-masking`).
Never accepts executable code or raw input/image data inside policy payloads.
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

import regex
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictPolicyModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Rule(StrictPolicyModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_.-]+$")
    type: Literal["keyword", "regex", "context", "semantic"]
    category: str = Field(min_length=1, max_length=80)
    values: List[str] = Field(default_factory=list, max_length=100)
    pattern: str = Field(default="", max_length=512)
    instruction: str = Field(default="", max_length=2000)
    positive_examples: List[str] = Field(default_factory=list, max_length=10)
    negative_examples: List[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def validate_rule(self) -> "Rule":
        if any(not v or not v.strip() or len(v) > 512 for v in self.values):
            raise ValueError("invalid keyword")
        if self.type in ("keyword", "context") and not self.values:
            raise ValueError("values required")
        if self.type == "regex":
            if not self.pattern:
                raise ValueError("pattern required")
            try:
                regex.compile(self.pattern, flags=regex.IGNORECASE)
            except regex.error as exc:
                raise ValueError(f"invalid regex pattern: {exc}") from None
        if self.type == "semantic" and not self.instruction.strip():
            raise ValueError("instruction required")
        if any(len(v) > 512 for v in self.positive_examples + self.negative_examples):
            raise ValueError("example too long")
        return self


class Policy(StrictPolicyModel):
    version: Literal["1.0"] = "1.0"
    rules: List[Rule] = Field(default_factory=list, max_length=50)
    enable_text_llm: bool = True
    enable_vision_llm: bool = False
    padding_px: int = Field(default=4, ge=0, le=50)

    @model_validator(mode="after")
    def validate_unique_and_reserved(self) -> "Policy":
        if len({r.id for r in self.rules}) != len(self.rules):
            raise ValueError("duplicate rule IDs")
        if any(r.id.startswith("builtin.") for r in self.rules):
            raise ValueError("reserved rule ID")
        return self


# ---- CRUD & Composition API Request Payloads ----

class SavedPolicyCreateRequest(StrictPolicyModel):
    title: str = Field(..., min_length=1, max_length=150)
    description: Optional[str] = Field(default="", max_length=2000)
    preset_ids: List[str] = Field(default_factory=list, max_length=20)
    policy: Dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False


class SavedPolicyUpdateRequest(StrictPolicyModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    preset_ids: Optional[List[str]] = Field(default=None, max_length=20)
    policy: Optional[Dict[str, Any]] = None
    is_default: Optional[bool] = None


class PolicyValidateRequest(StrictPolicyModel):
    policy: Dict[str, Any]


class PolicyResolveRequest(StrictPolicyModel):
    include_user_defaults: bool = True
    preset_ids: List[str] = Field(default_factory=list, max_length=20)
    policy_ids: List[str] = Field(default_factory=list, max_length=20)
    inline_policy: Optional[Dict[str, Any]] = None
