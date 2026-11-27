"""Tool Registry & Feature-Flag Router (`/api/tools`)."""
from __future__ import annotations

from typing import Any, Callable, Dict

from fastapi import APIRouter, Body, Depends, HTTPException

from auth import require_admin_user
from db import get_db, utc_now_iso


def build_tools_router(get_current_user: Callable[..., Dict[str, str]]) -> APIRouter:
    router = APIRouter(prefix="/api/tools", tags=["Tool Registry"])

    @router.get("")
    def list_tools(include_disabled: bool = False, user: Dict[str, str] = Depends(get_current_user)):
        with get_db() as conn:
            if include_disabled and user.get("role") == "admin":
                rows = conn.execute("SELECT * FROM tool_registry ORDER BY sort_order ASC").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM tool_registry WHERE enabled = 1 ORDER BY sort_order ASC"
                ).fetchall()
        return {
            "tools": [
                {
                    "slug": r["slug"],
                    "name": r["name"],
                    "category": r["category"],
                    "description": r["description"],
                    "route_path": r["route_path"],
                    "static_path": r["static_path"],
                    "icon": r["icon"],
                    "upstream_repo": r["upstream_repo"],
                    "upstream_sha": r["upstream_sha"],
                    "license_spdx": r["license_spdx"],
                    "data_boundary": r["data_boundary"],
                    "enabled": bool(r["enabled"]),
                    "min_role": r["min_role"],
                }
                for r in rows
            ]
        }

    @router.patch("/{slug}/toggle")
    def toggle_tool(
        slug: str,
        payload: Dict[str, Any] = Body(...),
        user: Dict[str, str] = Depends(get_current_user),
    ):
        require_admin_user(user)
        enabled = 1 if payload.get("enabled") else 0
        with get_db() as conn:
            row = conn.execute("SELECT * FROM tool_registry WHERE slug = ?", (slug,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="등록된 도구를 찾을 수 없습니다.")
            conn.execute(
                "UPDATE tool_registry SET enabled = ?, updated_at = ? WHERE slug = ?",
                (enabled, utc_now_iso(), slug),
            )
        return {"slug": slug, "enabled": bool(enabled)}

    return router
