"""Shared Security Policy models conforming strictly to frozen `contracts/policy.schema.json` (v1.0),
plus Phase 3 Policy Manager, Rule Builder, Adaptive Learning, and Masking Recipe request models.

`Rule` and `Policy` preserve 100% byte-for-byte JSON Schema parity with `contracts/policy.schema.json` v1.0.
Never accepts executable code or raw document/image payloads inside persisted policy endpoints.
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


# ---- Policy Manager CRUD, Versioning, Diff & Bundle Payloads ----

class SavedPolicyCreateRequest(StrictPolicyModel):
    title: str = Field(..., min_length=1, max_length=150)
    description: Optional[str] = Field(default="", max_length=2000)
    preset_ids: List[str] = Field(default_factory=list, max_length=30)
    policy: Dict[str, Any] = Field(default_factory=dict)
    rules_v2: Optional[List[Dict[str, Any]]] = Field(default=None, max_length=200)
    scope: Literal["personal", "team", "corporate_mandatory"] = "personal"
    enabled: bool = True
    is_default: bool = False
    change_note: Optional[str] = Field(default="", max_length=500)


class SavedPolicyUpdateRequest(StrictPolicyModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    preset_ids: Optional[List[str]] = Field(default=None, max_length=30)
    policy: Optional[Dict[str, Any]] = None
    rules_v2: Optional[List[Dict[str, Any]]] = Field(default=None, max_length=200)
    scope: Optional[Literal["personal", "team", "corporate_shared", "corporate_mandatory"]] = None
    enabled: Optional[bool] = None
    is_default: Optional[bool] = None
    change_note: Optional[str] = Field(default=None, max_length=500)


class PolicyVersionRestoreRequest(StrictPolicyModel):
    target_version: int = Field(..., ge=1)
    change_note: Optional[str] = Field(default="", max_length=500)


class PolicyValidateRequest(StrictPolicyModel):
    policy: Dict[str, Any]
    rules_v2: Optional[List[Dict[str, Any]]] = None


class PolicyResolveRequest(StrictPolicyModel):
    include_user_defaults: bool = True
    preset_ids: List[str] = Field(default_factory=list, max_length=30)
    policy_ids: List[str] = Field(default_factory=list, max_length=30)
    inline_policy: Optional[Dict[str, Any]] = None
    rules_v2: Optional[List[Dict[str, Any]]] = None
    enable_default_pii: bool = True
    disabled_optional_pii_ids: List[str] = Field(default_factory=list, max_length=60)
    sensitivity: int = Field(default=65, ge=0, le=100)


class PolicyBundleExportRequest(StrictPolicyModel):
    include_user_defaults: bool = True
    preset_ids: List[str] = Field(default_factory=list, max_length=30)
    policy_ids: List[str] = Field(default_factory=list, max_length=30)
    default_operator: str = Field(default="category_label", max_length=32)
    category_operators: Dict[str, str] = Field(default_factory=dict)
    ttl_hours: int = Field(default=24, ge=1, le=720)


# ---- Rule Builder Payloads (Stateless Sandbox Only) ----

class RuleBuilderInferRequest(StrictPolicyModel):
    category: str = Field(default="custom_sensitive", min_length=1, max_length=80)
    positive_examples: List[str] = Field(default_factory=list, max_length=30)
    negative_examples: List[str] = Field(default_factory=list, max_length=30)
    sample_snippet: str = Field(default="", max_length=10_000)
    selection_start: Optional[int] = Field(default=None, ge=0)
    selection_end: Optional[int] = Field(default=None, ge=0)
    column_name: str = Field(default="", max_length=80)
    column_values: List[str] = Field(default_factory=list, max_length=50)
    existing_rules: List[Dict[str, Any]] = Field(default_factory=list, max_length=200)


class RuleBuilderTestRequest(StrictPolicyModel):
    rule: Dict[str, Any]
    positive_examples: List[str] = Field(default_factory=list, max_length=30)
    negative_examples: List[str] = Field(default_factory=list, max_length=30)
    preview_snippet: str = Field(default="", max_length=20_000)
    existing_rules: List[Dict[str, Any]] = Field(default_factory=list, max_length=200)


# ---- Adaptive Learning & Masking Recipe Payloads ----

class FeedbackSubmitRequest(StrictPolicyModel):
    feedback_type: Literal[
        "false_negative",
        "false_positive",
        "wrong_category",
        "span_boundary_error",
        "repeated_miss",
        "user_rule_proposal",
        "llm_rule_proposal",
    ]
    category: str = Field(..., min_length=1, max_length=80)
    related_rule_id: str = Field(default="", max_length=80)
    policy_id: str = Field(default="", max_length=64)
    policy_version: str = Field(default="2.0.0", max_length=40)
    detector_engine: str = Field(default="balanced", max_length=40)
    scope: Literal["personal", "global_proposal"] = "personal"
    generalized_shape: str = Field(default="", max_length=240)
    ephemeral_token: str = Field(default="", max_length=256)
    minimized_context: Dict[str, Any] = Field(default_factory=dict)
    explicit_consent: bool = False
    retention_days: int = Field(default=7, ge=1, le=30)
    auto_generate_candidate: bool = True
    proposed_rule: Optional[Dict[str, Any]] = None
    positive_examples: List[str] = Field(default_factory=list, max_length=15)
    negative_examples: List[str] = Field(default_factory=list, max_length=15)


class CandidateReviewRequest(StrictPolicyModel):
    action: Literal["approve", "reject", "start_review", "test"]
    positive_examples: List[str] = Field(default_factory=list, max_length=15)
    negative_examples: List[str] = Field(default_factory=list, max_length=15)
    target_policy_id: Optional[str] = Field(default=None, max_length=64)
    review_note: str = Field(default="", max_length=500)


class MaskingRecipeCreateRequest(StrictPolicyModel):
    title: str = Field(..., min_length=1, max_length=150)
    description: str = Field(default="", max_length=2000)
    visibility: Literal["owner", "shared"] = "owner"
    policy_id: str = Field(default="", max_length=64)
    policy_version: str = Field(default="2.0.0", max_length=40)
    preset_ids: List[str] = Field(default_factory=list, max_length=30)
    input_format: str = Field(default="auto", max_length=32)
    output_format: str = Field(default="same", max_length=32)
    processing_mode: Literal["fast", "balanced", "ai_precision"] = "balanced"
    sensitivity: int = Field(default=65, ge=0, le=100)
    default_operator: str = Field(default="category_label", max_length=32)
    category_operators: Dict[str, str] = Field(default_factory=dict)
    column_mapping: Dict[str, str] = Field(default_factory=dict)
    column_operators: Dict[str, str] = Field(default_factory=dict)
    drop_columns: List[str] = Field(default_factory=list, max_length=100)
    pseudonym_scope: Literal["document", "row", "session"] = "document"
    verify_conditions: Dict[str, Any] = Field(default_factory=lambda: {"block_on_residual": True})


class MaskingRecipeUpdateRequest(StrictPolicyModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    policy_id: Optional[str] = Field(default=None, max_length=64)
    preset_ids: Optional[List[str]] = Field(default=None, max_length=30)
    input_format: Optional[str] = Field(default=None, max_length=32)
    output_format: Optional[str] = Field(default=None, max_length=32)
    processing_mode: Optional[Literal["fast", "balanced", "ai_precision"]] = None
    sensitivity: Optional[int] = Field(default=None, ge=0, le=100)
    default_operator: Optional[str] = Field(default=None, max_length=32)
    category_operators: Optional[Dict[str, str]] = None
    column_mapping: Optional[Dict[str, str]] = None
    column_operators: Optional[Dict[str, str]] = None
    drop_columns: Optional[List[str]] = Field(default=None, max_length=100)
    pseudonym_scope: Optional[Literal["document", "row", "session"]] = None
    verify_conditions: Optional[Dict[str, Any]] = None
