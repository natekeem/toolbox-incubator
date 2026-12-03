"""DEV HARNESS ONLY — Tool Registry service.

이식 대상 ToolBox는 이미 자체 카탈로그(`/api/tools`) 및 `tool_registry` 조회 로직을
제공하므로 이 모듈은 이식 대상에서 제외합니다.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core.db import execute_query, execute_update, utc_now_iso

ALLOWED_STATUSES = {"active", "maintenance", "inactive"}


def is_tool_active(tool_id: str) -> bool:
    rows = execute_query("SELECT status FROM tool_registry WHERE tool_id = ?", (tool_id,))
    return bool(rows and rows[0]["status"] == "active")


def list_registered_tools(user: Dict[str, str], include_disabled: bool = False) -> List[Dict[str, Any]]:
    if include_disabled and user.get("role") == "admin":
        rows = execute_query("SELECT * FROM tool_registry ORDER BY sort_order ASC")
    else:
        rows = execute_query(
            "SELECT * FROM tool_registry WHERE status = 'active' ORDER BY sort_order ASC"
        )
    return [
        {
            "tool_id": r["tool_id"],
            "slug": r["tool_id"],
            "name": r["name"],
            "category": r["category"],
            "description": r["description"],
            "route_path": r["route_path"],
            "icon": r["icon"],
            "status": r["status"],
            "enabled": r["status"] == "active",
            "sort_order": r["sort_order"],
            "has_run_action": bool(r["has_run_action"]),
        }
        for r in rows
    ]


def toggle_tool_status(
    tool_id: str,
    status: Optional[str] = None,
    enabled: Optional[bool] = None,
) -> Dict[str, Any]:
    rows = execute_query("SELECT * FROM tool_registry WHERE tool_id = ?", (tool_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="등록된 도구를 찾을 수 없습니다.")

    if status is not None:
        if status not in ALLOWED_STATUSES:
            raise HTTPException(status_code=400, detail="status는 active, maintenance, inactive 중 하나여야 합니다.")
        next_status = status
    elif enabled is not None:
        next_status = "active" if enabled else "inactive"
    else:
        next_status = "inactive" if rows[0]["status"] == "active" else "active"

    execute_update(
        "UPDATE tool_registry SET status = ?, updated_at = ? WHERE tool_id = ?",
        (next_status, utc_now_iso(), tool_id),
    )
    return {
        "tool_id": tool_id,
        "slug": tool_id,
        "status": next_status,
        "enabled": next_status == "active",
    }
