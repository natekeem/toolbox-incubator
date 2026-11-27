"""CyberChef Recipe Publish CRUD & Validation Router (`/api/recipes`)."""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, Body, Depends, Query

from services.recipe_publish_service import (
    create_recipe,
    delete_recipe,
    get_recipe_detail,
    list_recipes_for_user,
    update_recipe,
    update_recipe_status,
    validate_recipe_payload,
)


def build_recipe_router(get_current_user: Callable[..., Dict[str, str]]) -> APIRouter:
    router = APIRouter(prefix="/api/recipes", tags=["CyberChef Recipe Publish"])

    @router.get("")
    def api_list_recipes(user: Dict[str, str] = Depends(get_current_user)):
        return {"recipes": list_recipes_for_user(user)}

    @router.post("/validate")
    def api_validate_recipe(
        payload: Dict[str, Any] = Body(...),
        user: Dict[str, str] = Depends(get_current_user),
    ):
        clean_steps = validate_recipe_payload(payload, require_non_empty=True)
        return {
            "valid": True,
            "step_count": len(clean_steps),
            "operations": [s["op"] for s in clean_steps],
        }

    @router.post("", status_code=201)
    def api_create_recipe(
        payload: Dict[str, Any] = Body(...),
        user: Dict[str, str] = Depends(get_current_user),
    ):
        return create_recipe(payload, user)

    @router.get("/{recipe_id}")
    def api_get_recipe(
        recipe_id: str,
        v: Optional[int] = Query(default=None, ge=1, description="특정 버전 고정 조회 (생략 시 최신 게시 버전)"),
        user: Dict[str, str] = Depends(get_current_user),
    ):
        return get_recipe_detail(recipe_id, user, pinned_version=v)

    @router.put("/{recipe_id}")
    def api_update_recipe(
        recipe_id: str,
        payload: Dict[str, Any] = Body(...),
        user: Dict[str, str] = Depends(get_current_user),
    ):
        return update_recipe(recipe_id, payload, user)

    @router.post("/{recipe_id}/status")
    def api_change_status(
        recipe_id: str,
        payload: Dict[str, Any] = Body(...),
        user: Dict[str, str] = Depends(get_current_user),
    ):
        return update_recipe_status(
            recipe_id,
            status=str(payload.get("status") or ""),
            visibility=payload.get("visibility"),
            user=user,
        )

    @router.delete("/{recipe_id}")
    def api_delete_recipe(
        recipe_id: str,
        user: Dict[str, str] = Depends(get_current_user),
    ):
        return delete_recipe(recipe_id, user)

    return router
