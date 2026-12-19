"""Tool Box FastAPI Backend & Authenticated Static / WebSocket Reverse-Proxy Gateway.

PORTING NOTE:
- Static module-level router registration (`app.include_router(...)`) matches target ToolBox.
- Production routers to port:
    1) `api.recipe_publish.router` (`/api/recipes`)
    2) `api.floating_drop_proxy.router` (`/pairdrop/*`, `/pairdrop/server`)
- Dev harness routes (NOT copied on porting):
    - `api.tools.router` (`/api/tools`) — target ToolBox already provides catalog
    - `/api/auth/*` dev login/verify routes — target ToolBox provides SSO
    - `/tool-integrations/*` and SPA fallback — served by Nginx in production
"""
from __future__ import annotations

import mimetypes
from typing import Any, Dict, Optional

from fastapi import Body, Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, JSONResponse

from api import floating_drop_proxy, masking_policies, recipe_publish, text_masking, tools
from api import image_masking
from services.learning_recipe_service import purge_expired_examples
from contextlib import asynccontextmanager
import asyncio
from core.auth_dev import (
    DEV_EMPLOYEES,
    SESSION_COOKIE_NAME,
    create_pairdrop_assertion,
    create_session_token,
    get_current_user,
    get_optional_user,
    is_dev_auth_enabled,
    validate_required_secrets,
)
from core.config import INTEGRATIONS_DIR, TOOLBOX_BUILD_DIR
from core.db import ensure_db_initialized
from services.tool_registry_service import is_tool_active

# Ensure .mjs / .wasm / font / data MIME types are properly registered on Windows
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("font/woff", ".woff")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("text/plain", ".fnt")
mimetypes.add_type("application/manifest+json", ".webmanifest")


def create_app() -> FastAPI:
    validate_required_secrets()
    ensure_db_initialized()
    @asynccontextmanager
    async def lifespan(_app):
        async def purge():
            while True:
                await asyncio.to_thread(purge_expired_examples)
                await asyncio.sleep(900)

        task = asyncio.create_task(purge())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    application = FastAPI(title="Tool Box Backend & SSO Gateway", version="2026.11", lifespan=lifespan)

    # ---- Health & Dev Harness Auth / Nginx auth_request Endpoints ----
    @application.get("/api/health")
    def health():
        return {"status": "ok", "dev_auth": is_dev_auth_enabled()}

    @application.get("/api/auth/me")
    def auth_me(user: Optional[Dict[str, str]] = Depends(get_optional_user)):
        return {
            "authenticated": user is not None,
            "user": user,
            "dev_auth_enabled": is_dev_auth_enabled(),
            "dev_accounts": list(DEV_EMPLOYEES.values()) if is_dev_auth_enabled() else [],
        }

    @application.get("/api/auth/verify")
    def auth_verify_for_nginx(response: Response, user: Dict[str, str] = Depends(get_current_user)):
        """Used by Nginx `auth_request` to gate static `/tool-integrations/*` and `/pairdrop/*`."""
        assertion = create_pairdrop_assertion(user)
        response.headers["X-ToolBox-User-Id"] = user["id"]
        response.headers["X-ToolBox-Assertion"] = assertion
        return {"ok": True, "sub": user["id"]}

    @application.post("/api/auth/dev-login")
    def auth_dev_login(response: Response, payload: Dict[str, Any] = Body(...)):
        if not is_dev_auth_enabled():
            raise HTTPException(status_code=403, detail="운영 환경에서는 개발용 계정 전환이 비활성화되어 있습니다.")
        user_id = str(payload.get("user_id") or "user1")
        user = DEV_EMPLOYEES.get(user_id)
        if not user:
            raise HTTPException(status_code=400, detail="유효하지 않은 테스트 계정입니다.")
        token = create_session_token(user)
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=token,
            httponly=True,
            samesite="lax",
            path="/",
            max_age=8 * 3600,
        )
        return {"authenticated": True, "user": user, "token": token}

    @application.post("/api/auth/logout")
    def auth_logout(response: Response):
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
        return {"authenticated": False}

    # ---- Static Module-Level Feature Routers ----
    application.include_router(tools.router)
    application.include_router(image_masking.router)
    application.include_router(recipe_publish.router)
    application.include_router(floating_drop_proxy.router)
    application.include_router(masking_policies.router)
    application.include_router(text_masking.router)

    # ---- Dev Harness Protected Static Tool Bundles (`/tool-integrations/{tool_id}/...`) ----
    @application.get("/tool-integrations/{tool_id}")
    @application.get("/tool-integrations/{tool_id}/{file_path:path}")
    def serve_protected_integration(
        tool_id: str,
        file_path: str = "",
        user: Dict[str, str] = Depends(get_current_user),
    ):
        if tool_id not in ("pdf-write", "cyberchef"):
            raise HTTPException(status_code=404, detail="알 수 없는 통합 도구 경로입니다.")
        if not is_tool_active(tool_id):
            raise HTTPException(status_code=503, detail="현재 관리자에 의해 비활성화된 도구입니다.")

        base_dir = (INTEGRATIONS_DIR / tool_id).resolve()
        rel = file_path.strip("/") or "index.html"
        target = (base_dir / rel).resolve()
        if not str(target).startswith(str(base_dir)) or not target.is_file():
            raise HTTPException(status_code=404, detail="정적 자산을 찾을 수 없습니다.")

        media_type, _ = mimetypes.guess_type(str(target))
        if target.name.endswith(".traineddata.gz"):
            media_type = "application/gzip"
        headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Download-Options": "noopen",
            "Content-Disposition": "inline",
            "X-Frame-Options": "SAMEORIGIN",
            "Referrer-Policy": "same-origin",
        }
        if target.suffix in (".html", ""):
            headers["Cache-Control"] = "private, no-store"
        elif target.suffix in (".js", ".mjs", ".css"):
            headers["Cache-Control"] = "private, no-cache"
        else:
            headers["Cache-Control"] = "private, max-age=3600"
        return FileResponse(target, media_type=media_type or "application/octet-stream", headers=headers)

    # ---- Dev Harness Built React SPA Fallback (`tool-box/dist`) ----
    @application.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith(("api/", "tool-integrations/", "pairdrop/")):
            raise HTTPException(status_code=404, detail="Not Found")
        if TOOLBOX_BUILD_DIR.exists():
            candidate = (TOOLBOX_BUILD_DIR / full_path).resolve()
            if full_path and str(candidate).startswith(str(TOOLBOX_BUILD_DIR.resolve())) and candidate.is_file():
                media_type, _ = mimetypes.guess_type(str(candidate))
                return FileResponse(candidate, media_type=media_type)
            index_html = TOOLBOX_BUILD_DIR / "index.html"
            if index_html.is_file():
                return FileResponse(index_html, media_type="text/html")
        return JSONResponse(
            status_code=200,
            content={
                "service": "Tool Box Backend Gateway",
                "hint": "Build `tool-box` (`npm run build`) or access via Nginx / Vite dev server.",
            },
        )

    return application


app = create_app()
