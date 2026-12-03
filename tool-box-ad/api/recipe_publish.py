"""CyberChef Recipe Publish CRUD & Validation Router (`/api/recipes`).

Target ToolBox standard contract:
- Module-level `router` (registered statically in `app.py` via `include_router`)
- All endpoints require SSO authentication (`Depends(get_current_user)`) and return `CommonResponse`
- Zero business logic in router (delegated to `services.recipe_service`)
- On porting: replace `from core.auth_dev import get_current_user` with target ToolBox auth module
"""
from __future__ import annotations

from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query

from core.auth_dev import get_current_user
from models.recipe import (
    RecipeCreateRequest,
    RecipeStatusUpdateRequest,
    RecipeUpdateRequest,
    RecipeValidateRequest,
)
from models.toolbox import CommonResponse
from services import recipe_service

router = APIRouter(prefix="/api/recipes", tags=["Recipes"])


@router.get("", response_model=CommonResponse)
def list_recipes(user: Dict[str, str] = Depends(get_current_user)):
    data = {"recipes": recipe_service.list_recipes_for_user(user)}
    return CommonResponse(success=True, data=data, message=None)


@router.post("/validate", response_model=CommonResponse)
def validate_recipe(
    payload: RecipeValidateRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    clean_steps = recipe_service.validate_recipe_payload(payload.model_dump(), require_non_empty=True)
    data = {
        "valid": True,
        "step_count": len(clean_steps),
        "operations": [s["op"] for s in clean_steps],
    }
    return CommonResponse(success=True, data=data, message=None)


@router.post("", status_code=201, response_model=CommonResponse)
def create_recipe(
    payload: RecipeCreateRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    data = recipe_service.create_recipe(payload.model_dump(), user)
    return CommonResponse(success=True, data=data, message=None)


@router.get("/{recipe_id}", response_model=CommonResponse)
def get_recipe(
    recipe_id: str,
    v: Optional[int] = Query(default=None, ge=1, description="특정 버전 고정 조회 (생략 시 최신 게시 버전)"),
    user: Dict[str, str] = Depends(get_current_user),
):
    data = recipe_service.get_recipe_detail(recipe_id, user, pinned_version=v)
    return CommonResponse(success=True, data=data, message=None)


@router.put("/{recipe_id}", response_model=CommonResponse)
def update_recipe(
    recipe_id: str,
    payload: RecipeUpdateRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    data = recipe_service.update_recipe(recipe_id, payload.model_dump(exclude_unset=True), user)
    return CommonResponse(success=True, data=data, message=None)


@router.put("/{recipe_id}/status", response_model=CommonResponse)
@router.post("/{recipe_id}/status", response_model=CommonResponse)
def change_recipe_status(
    recipe_id: str,
    payload: RecipeStatusUpdateRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    data = recipe_service.update_recipe_status(
        recipe_id,
        status=payload.status,
        visibility=payload.visibility,
        user=user,
    )
    return CommonResponse(success=True, data=data, message=None)


@router.delete("/{recipe_id}", response_model=CommonResponse)
def delete_recipe(
    recipe_id: str,
    user: Dict[str, str] = Depends(get_current_user),
):
    data = recipe_service.delete_recipe(recipe_id, user)
    return CommonResponse(success=True, data=data, message=None)
