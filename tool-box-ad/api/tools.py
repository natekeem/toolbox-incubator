"""DEV HARNESS ONLY — Tool Registry & Feature-Flag Router (`/api/tools`).

이식 대상에서 제외: 이식 대상 ToolBox는 이미 카탈로그(`/api/tools`) API를 제공합니다.
로컬 개발 및 통합 검증을 위해 표준 계약(`CommonResponse`, PUT 대체 가능 toggle)으로 유지합니다.
"""
from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends

from core.auth_dev import get_current_user, require_admin_user
from models.recipe import ToolToggleRequest
from models.toolbox import CommonResponse
from services import tool_registry_service

router = APIRouter(prefix="/api/tools", tags=["Tool Registry (Dev Harness)"])


@router.get("", response_model=CommonResponse)
def list_tools(include_disabled: bool = False, user: Dict[str, str] = Depends(get_current_user)):
    tools = tool_registry_service.list_registered_tools(user, include_disabled=include_disabled)
    return CommonResponse(success=True, data={"tools": tools}, message=None)


@router.put("/{tool_id}/toggle", response_model=CommonResponse)
@router.patch("/{tool_id}/toggle", response_model=CommonResponse)
def toggle_tool(
    tool_id: str,
    payload: ToolToggleRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    require_admin_user(user)
    data = tool_registry_service.toggle_tool_status(
        tool_id,
        status=payload.status,
        enabled=payload.enabled,
    )
    return CommonResponse(success=True, data=data, message=None)
