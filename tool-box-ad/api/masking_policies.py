"""Shared Security Policy, Rule Builder, Adaptive Learning & Masking Recipe Router (`/api/masking-policies`).

Shared by AI Text Masking, AI Image Masking, and Agent Skill CLI:
- Module-level `router` statically registered in `app.py`
- SSO authentication (`Depends(get_current_user)`) + `CommonResponse` + `Cache-Control: no-store`
- Per-user policy CRUD, cloning, versioning, diff, restore/rollback, conflict checking, and Policy Bundle export
- 7-Mode Rule Builder deterministic inference & ReDoS/positive/negative sandbox test endpoints
- Adaptive Learning explicit feedback, candidate generation, approval, and rollback endpoints
- Masking Recipe CRUD endpoints
"""
from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from core.auth_dev import get_current_user
from models.masking_policy import (
    CandidateReviewRequest,
    FeedbackSubmitRequest,
    MaskingRecipeCreateRequest,
    MaskingRecipeUpdateRequest,
    PolicyBundleExportRequest,
    PolicyResolveRequest,
    PolicyValidateRequest,
    PolicyVersionRestoreRequest,
    RuleBuilderInferRequest,
    RuleBuilderTestRequest,
    SavedPolicyCreateRequest,
    SavedPolicyUpdateRequest,
)
from models.toolbox import CommonResponse
from services import learning_recipe_service, masking_policy_service, rule_builder_service
from services.masking_core.compiler import detect_policy_conflicts
from services.masking_core.types import RuleSpecV2

router = APIRouter(prefix="/api/masking-policies", tags=["Masking Policies"])


@router.get("/catalog", response_model=CommonResponse)
def get_catalog(response: Response, user: Dict[str, str] = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    data = masking_policy_service.get_policy_catalog()
    return CommonResponse(success=True, data=data, message=None)


@router.get("/options", response_model=CommonResponse)
def list_policy_options(response: Response, user: Dict[str, str] = Depends(get_current_user)):
    """Return `{id, name, value}` options conforming strictly to frozen `policy.schema.json` v1.0."""
    response.headers["Cache-Control"] = "no-store"
    options = masking_policy_service.list_resolved_policy_options(user)
    return CommonResponse(success=True, data={"policies": options}, message=None)


@router.get("", response_model=CommonResponse)
def list_policies(response: Response, user: Dict[str, str] = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    policies = masking_policy_service.list_user_policies(user)
    corp_policies = masking_policy_service.list_corporate_policies()
    return CommonResponse(
        success=True,
        data={
            "policies": policies,
            "corporate_policies": corp_policies,
            "shared_policies": masking_policy_service.list_shared_policies(user),
            "user_role": user.get("role", "employee"),
        },
        message=None,
    )


@router.post("/validate", response_model=CommonResponse)
def validate_policy(
    payload: PolicyValidateRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    validated = masking_policy_service.parse_and_validate_policy(payload.policy)
    v2_specs = (
        masking_policy_service.parse_and_validate_rules_v2(payload.rules_v2)
        if payload.rules_v2 is not None
        else [RuleSpecV2.from_dict(r.model_dump()) for r in validated.rules]
    )
    conflicts = detect_policy_conflicts(v2_specs)
    return CommonResponse(
        success=True,
        data={
            "valid": True,
            "version": validated.version,
            "rule_count": len(validated.rules),
            "v2_rule_count": len(v2_specs),
            "conflicts": conflicts,
            "policy": validated.model_dump(),
        },
        message=None,
    )


@router.post("/resolve", response_model=CommonResponse)
def resolve_policy(
    payload: PolicyResolveRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    resolved = masking_policy_service.resolve_effective_policy(
        user,
        include_user_defaults=payload.include_user_defaults,
        preset_ids=payload.preset_ids,
        policy_ids=payload.policy_ids,
        inline_policy=payload.inline_policy,
        inline_rules_v2=payload.rules_v2,
        enable_default_pii=payload.enable_default_pii,
        disabled_optional_pii_ids=payload.disabled_optional_pii_ids,
        sensitivity=payload.sensitivity,
    )
    return CommonResponse(
        success=True,
        data={
            "policy": resolved["policy_dict"],
            "policy_v2": resolved["policy_v2_dict"],
            "policy_json": resolved["policy_json"],
            "sources": resolved["sources"],
            "conflicts": resolved["conflicts"],
            "builtin_rule_count": resolved["builtin_rule_count"],
            "default_pii_rule_count": resolved["default_pii_rule_count"],
            "custom_rule_count": resolved["custom_rule_count"],
            "v2_rule_count": resolved["v2_rule_count"],
        },
        message=None,
    )


@router.post("/bundle", response_model=CommonResponse)
def export_policy_bundle(
    payload: PolicyBundleExportRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    bundle = masking_policy_service.export_approved_policy_bundle(
        user,
        include_user_defaults=payload.include_user_defaults,
        preset_ids=payload.preset_ids,
        policy_ids=payload.policy_ids,
        default_operator=payload.default_operator,
        category_operators=payload.category_operators,
        ttl_hours=payload.ttl_hours,
    )
    return CommonResponse(success=True, data={"bundle": bundle}, message=None)


# ---- Rule Builder Endpoints (Stateless Sandbox — Zero Persistence) ----

@router.post("/rule-builder/infer", response_model=CommonResponse)
def infer_rule_builder_candidates(
    payload: RuleBuilderInferRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    existing = [RuleSpecV2.from_dict(r) for r in payload.existing_rules if isinstance(r, dict) and r.get("id")]
    res = rule_builder_service.infer_rule_candidates(
        category=payload.category,
        positive_examples=payload.positive_examples,
        negative_examples=payload.negative_examples,
        sample_text=payload.sample_snippet,
        selection_start=payload.selection_start,
        selection_end=payload.selection_end,
        column_name=payload.column_name,
        column_values=payload.column_values,
        existing_rules=existing,
    )
    return CommonResponse(success=True, data=res, message=None)


@router.post("/rule-builder/test", response_model=CommonResponse)
def test_rule_builder_candidate(
    payload: RuleBuilderTestRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    try:
        rule_spec = RuleSpecV2.from_dict(payload.rule)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"규칙 정의가 올바르지 않습니다: {exc}") from None
    existing = [RuleSpecV2.from_dict(r) for r in payload.existing_rules if isinstance(r, dict) and r.get("id")]
    report = rule_builder_service.test_rule_candidate(
        rule_spec,
        positive_examples=payload.positive_examples,
        negative_examples=payload.negative_examples,
        preview_text=payload.preview_snippet,
        existing_rules=existing,
    )
    return CommonResponse(success=True, data=report, message=None)


# ---- Adaptive Learning Endpoints ----

@router.get("/learning/dashboard", response_model=CommonResponse)
def get_learning_dashboard(
    response: Response,
    admin_view: bool = False,
    request_offset: int | None = Query(None, ge=0),
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    data = learning_recipe_service.list_learning_dashboard(user, admin_view=admin_view, request_offset=request_offset)
    return CommonResponse(success=True, data=data, message=None)


@router.post("/learning/feedback", status_code=201, response_model=CommonResponse)
def submit_learning_feedback(
    payload: FeedbackSubmitRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    created = learning_recipe_service.submit_feedback(payload.model_dump(), user)
    return CommonResponse(success=True, data=created, message=None)


@router.post("/learning/feedback/{feedback_id}/complete", response_model=CommonResponse)
def complete_learning_feedback(feedback_id: str, user: Dict[str, str] = Depends(get_current_user)):
    learning_recipe_service.complete_recorded_feedback(feedback_id, user)
    return CommonResponse(success=True, data={"status": "reviewed"}, message=None)


@router.delete("/learning/feedback/{feedback_id}", status_code=204)
def delete_learning_feedback(feedback_id: str, user: Dict[str, str] = Depends(get_current_user)):
    learning_recipe_service.delete_owned_feedback(feedback_id, user)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/learning/candidates/{candidate_id}/review", response_model=CommonResponse)
def review_learning_candidate(
    candidate_id: str,
    payload: CandidateReviewRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    updated = learning_recipe_service.review_candidate(
        candidate_id,
        action=payload.action,
        target_policy_id=payload.target_policy_id,
        review_note=payload.review_note,
        user=user,
        positive_examples=payload.positive_examples,
        negative_examples=payload.negative_examples,
    )
    return CommonResponse(success=True, data=updated, message=None)


@router.post("/learning/candidates/{candidate_id}/rollback", response_model=CommonResponse)
def rollback_learning_candidate(
    candidate_id: str,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    rolled = learning_recipe_service.rollback_candidate(candidate_id, user)
    return CommonResponse(success=True, data=rolled, message=None)


# ---- Masking Recipe Endpoints ----

@router.get("/recipes/list", response_model=CommonResponse)
def list_masking_recipes(
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    items = learning_recipe_service.list_recipes(user)
    return CommonResponse(success=True, data={"recipes": items}, message=None)


@router.post("/recipes", status_code=201, response_model=CommonResponse)
def create_masking_recipe(
    payload: MaskingRecipeCreateRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    created = learning_recipe_service.create_recipe(payload.model_dump(), user)
    return CommonResponse(success=True, data=created, message=None)


@router.get("/recipes/{recipe_id}", response_model=CommonResponse)
def get_masking_recipe(
    recipe_id: str,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    rec = learning_recipe_service.get_recipe(recipe_id, user)
    return CommonResponse(success=True, data=rec, message=None)


@router.put("/recipes/{recipe_id}", response_model=CommonResponse)
def update_masking_recipe(
    recipe_id: str,
    payload: MaskingRecipeUpdateRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    updated = learning_recipe_service.update_recipe(
        recipe_id,
        payload.model_dump(exclude_unset=True),
        user,
    )
    return CommonResponse(success=True, data=updated, message=None)


@router.delete("/recipes/{recipe_id}", response_model=CommonResponse)
def delete_masking_recipe(
    recipe_id: str,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    deleted = learning_recipe_service.delete_recipe(recipe_id, user)
    return CommonResponse(success=True, data=deleted, message=None)


@router.get("/share-requests", response_model=CommonResponse)
def list_share_requests(response: Response, user: Dict[str, str] = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return CommonResponse(success=True, data={"requests": masking_policy_service.list_share_requests(user)})


@router.post("/share-requests/{request_id}/review", response_model=CommonResponse)
def review_share_request(request_id: str, approved: bool, response: Response, user: Dict[str, str] = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return CommonResponse(success=True, data=masking_policy_service.review_share_request(request_id, approved, user))


@router.post("/{policy_id}/share-request", response_model=CommonResponse)
def submit_share_request(policy_id: str, response: Response, user: Dict[str, str] = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return CommonResponse(success=True, data=masking_policy_service.submit_share_request(policy_id, user))


# ---- Saved Policy CRUD, Clone, Versioning & Diff ----

@router.post("", status_code=201, response_model=CommonResponse)
def create_policy(
    payload: SavedPolicyCreateRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    created = masking_policy_service.create_user_policy(payload.model_dump(), user)
    return CommonResponse(success=True, data=created, message=None)


@router.get("/{policy_id}", response_model=CommonResponse)
def get_policy(
    policy_id: str,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    item = masking_policy_service.get_user_policy(policy_id, user)
    return CommonResponse(success=True, data=item, message=None)


@router.put("/{policy_id}", response_model=CommonResponse)
def update_policy(
    policy_id: str,
    payload: SavedPolicyUpdateRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    updated = masking_policy_service.update_user_policy(
        policy_id,
        payload.model_dump(exclude_unset=True),
        user,
    )
    return CommonResponse(success=True, data=updated, message=None)


@router.post("/{policy_id}/clone", status_code=201, response_model=CommonResponse)
def clone_policy(
    policy_id: str,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    cloned = masking_policy_service.clone_user_policy(policy_id, user)
    return CommonResponse(success=True, data=cloned, message=None)


@router.get("/{policy_id}/versions", response_model=CommonResponse)
def list_versions(
    policy_id: str,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    versions = masking_policy_service.list_policy_versions(policy_id, user)
    return CommonResponse(success=True, data={"versions": versions}, message=None)


@router.get("/{policy_id}/diff", response_model=CommonResponse)
def diff_versions(
    policy_id: str,
    response: Response,
    from_version: int = Query(..., ge=1),
    to_version: int = Query(..., ge=1),
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    diff = masking_policy_service.compare_policy_versions(policy_id, from_version, to_version, user)
    return CommonResponse(success=True, data=diff, message=None)


@router.post("/{policy_id}/restore", response_model=CommonResponse)
def restore_version(
    policy_id: str,
    payload: PolicyVersionRestoreRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    restored = masking_policy_service.restore_policy_version(
        policy_id,
        payload.target_version,
        user,
        change_note=payload.change_note or "",
    )
    return CommonResponse(success=True, data=restored, message=None)


@router.delete("/{policy_id}", response_model=CommonResponse)
def delete_policy(
    policy_id: str,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    deleted = masking_policy_service.delete_user_policy(policy_id, user)
    return CommonResponse(success=True, data=deleted, message=None)
