"""Shared Security Policy Router (`/api/masking-policies`).

Shared by AI Text Masking and AI Image Masking:
- Module-level `router` statically registered in `app.py`
- SSO authentication (`Depends(get_current_user)`) + `CommonResponse` + `Cache-Control: no-store`
- Per-user policy CRUD with strict ownership isolation
- Frozen `contracts/policy.schema.json` (v1.0) validation & additive composition (`/resolve`, `/options`)
"""
from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends, Response

from core.auth_dev import get_current_user
from models.masking_policy import (
    PolicyResolveRequest,
    PolicyValidateRequest,
    SavedPolicyCreateRequest,
    SavedPolicyUpdateRequest,
)
from models.toolbox import CommonResponse
from services import masking_policy_service

router = APIRouter(prefix="/api/masking-policies", tags=["Masking Policies"])


@router.get("/catalog", response_model=CommonResponse)
def get_catalog(response: Response, user: Dict[str, str] = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    data = masking_policy_service.get_policy_catalog()
    return CommonResponse(success=True, data=data, message=None)


@router.get("/options", response_model=CommonResponse)
def list_policy_options(response: Response, user: Dict[str, str] = Depends(get_current_user)):
    """Return `{id, name, value}` options conforming to frozen `policy.schema.json` for Image & Text Masking UIs."""
    response.headers["Cache-Control"] = "no-store"
    options = masking_policy_service.list_resolved_policy_options(user)
    return CommonResponse(success=True, data={"policies": options}, message=None)


@router.get("", response_model=CommonResponse)
def list_policies(response: Response, user: Dict[str, str] = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    policies = masking_policy_service.list_user_policies(user)
    return CommonResponse(success=True, data={"policies": policies}, message=None)


@router.post("/validate", response_model=CommonResponse)
def validate_policy(
    payload: PolicyValidateRequest,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    validated = masking_policy_service.parse_and_validate_policy(payload.policy)
    return CommonResponse(
        success=True,
        data={
            "valid": True,
            "version": validated.version,
            "rule_count": len(validated.rules),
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
    )
    return CommonResponse(
        success=True,
        data={
            "policy": resolved["policy_dict"],
            "policy_json": resolved["policy_json"],
            "sources": resolved["sources"],
            "builtin_rule_count": resolved["builtin_rule_count"],
            "custom_rule_count": resolved["custom_rule_count"],
        },
        message=None,
    )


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


@router.delete("/{policy_id}", response_model=CommonResponse)
def delete_policy(
    policy_id: str,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    deleted = masking_policy_service.delete_user_policy(policy_id, user)
    return CommonResponse(success=True, data=deleted, message=None)
