"""Tool Box FastAPI Backend & Authenticated Static / WebSocket Reverse-Proxy Gateway.

Responsibilities:
1. SSO Session verification (`/api/auth/me`, `/api/auth/verify` for Nginx `auth_request`).
2. `tool_registry` & feature-flag rollback endpoints (`/api/tools`).
3. CyberChef Recipe Publish CRUD, versioning, and secret scanner (`/api/recipes`).
4. Server-side SSO enforcement on static tool bundles (`/tool-integrations/pdf-write/*`,
   `/tool-integrations/cyberchef/*`) and standalone PairDrop HTTP + WebSocket (`/pairdrop/*`).
"""
from __future__ import annotations

import asyncio
import mimetypes
import os
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
import websockets
from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse

from api.recipe_publish import build_recipe_router
from api.tools import build_tools_router
from auth import (
    DEV_EMPLOYEES,
    SESSION_COOKIE_NAME,
    create_pairdrop_assertion,
    create_session_token,
    extract_user_from_raw,
    get_current_user,
    get_optional_user,
    is_dev_auth_enabled,
)
from db import ensure_db_initialized, get_db

# Ensure .mjs / .wasm / font / data MIME types are properly registered on Windows
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("font/woff", ".woff")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("text/plain", ".fnt")
mimetypes.add_type("application/manifest+json", ".webmanifest")

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLBOX_PUBLIC_DIR = ROOT_DIR / "tool-box" / "public"
TOOLBOX_BUILD_DIR = ROOT_DIR / "tool-box" / "dist"
INTEGRATIONS_DIR = TOOLBOX_PUBLIC_DIR / "tool-integrations"


def _pairdrop_upstream() -> str:
    return os.environ.get("PAIRDROP_INTERNAL_URL", "http://127.0.0.1:3009").rstrip("/")


def _is_tool_enabled(slug: str) -> bool:
    with get_db() as conn:
        row = conn.execute("SELECT enabled FROM tool_registry WHERE slug = ?", (slug,)).fetchone()
    return bool(row and row["enabled"])


def create_app() -> FastAPI:
    ensure_db_initialized()
    app = FastAPI(title="Tool Box Backend & SSO Gateway", version="2026.11")

    # ---- Auth & Nginx auth_request Endpoints ----
    @app.get("/api/health")
    def health():
        return {"status": "ok", "dev_auth": is_dev_auth_enabled()}

    @app.get("/api/auth/me")
    def auth_me(user: Optional[Dict[str, str]] = Depends(get_optional_user)):
        return {
            "authenticated": user is not None,
            "user": user,
            "dev_auth_enabled": is_dev_auth_enabled(),
            "dev_accounts": list(DEV_EMPLOYEES.values()) if is_dev_auth_enabled() else [],
        }

    @app.get("/api/auth/verify")
    def auth_verify_for_nginx(response: Response, user: Dict[str, str] = Depends(get_current_user)):
        """Used by Nginx `auth_request` to gate static `/tool-integrations/*` and `/pairdrop/*`."""
        assertion = create_pairdrop_assertion(user)
        response.headers["X-ToolBox-User-Id"] = user["id"]
        response.headers["X-ToolBox-Assertion"] = assertion
        return {"ok": True, "sub": user["id"]}

    @app.post("/api/auth/dev-login")
    def auth_dev_login(response: Response, payload: Dict[str, Any] = Body(...)):
        if not is_dev_auth_enabled():
            raise HTTPException(status_code=403, detail="운영 환경에서는 개발용 계정 전환이 비활성화되어 있습니다.")
        emp_id = str(payload.get("user_id") or "emp-1001")
        user = DEV_EMPLOYEES.get(emp_id)
        if not user:
            raise HTTPException(status_code=400, detail="유효하지 않은 테스트 사번입니다.")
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

    @app.post("/api/auth/logout")
    def auth_logout(response: Response):
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
        return {"authenticated": False}

    # ---- Feature Routers ----
    app.include_router(build_tools_router(get_current_user))
    app.include_router(build_recipe_router(get_current_user))

    # ---- Protected Static Tool Bundles (`/tool-integrations/{slug}/{file_path:path}`) ----
    @app.get("/tool-integrations/{tool_slug}")
    @app.get("/tool-integrations/{tool_slug}/{file_path:path}")
    def serve_protected_integration(
        tool_slug: str,
        file_path: str = "",
        user: Dict[str, str] = Depends(get_current_user),
    ):
        if tool_slug not in ("pdf-write", "cyberchef"):
            raise HTTPException(status_code=404, detail="알 수 없는 통합 도구 경로입니다.")
        if not _is_tool_enabled(tool_slug):
            raise HTTPException(status_code=503, detail="현재 관리자에 의해 비활성화된 도구입니다.")

        base_dir = (INTEGRATIONS_DIR / tool_slug).resolve()
        rel = file_path.strip("/") or "index.html"
        target = (base_dir / rel).resolve()
        if not str(target).startswith(str(base_dir)) or not target.is_file():
            raise HTTPException(status_code=404, detail="정적 자산을 찾을 수 없습니다.")

        media_type, encoding = mimetypes.guess_type(str(target))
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

    # ---- Protected PairDrop HTTP & WebSocket Proxy (`/pairdrop/...`) ----
    @app.api_route("/pairdrop/{path:path}", methods=["GET", "POST", "HEAD"])
    async def proxy_pairdrop_http(
        path: str,
        request: Request,
        user: Dict[str, str] = Depends(get_current_user),
    ):
        if not _is_tool_enabled("floating-drop"):
            raise HTTPException(status_code=503, detail="현재 Floating Drop 도구가 비활성화되어 있습니다.")
        if ".." in path.split("/"):
            raise HTTPException(status_code=400, detail="잘못된 경로입니다.")

        upstream = _pairdrop_upstream()
        query = str(request.url.query)
        clean_path = path.lstrip("/")
        url = f"{upstream}/{clean_path}" + (f"?{query}" if query else "")
        client_ip = request.client.host if request.client else "127.0.0.1"
        headers = {
            "X-ToolBox-Assertion": create_pairdrop_assertion(user),
            "X-Forwarded-For": client_ip,
            "User-Agent": request.headers.get("user-agent", "ToolBox-Client"),
        }
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(10.0), follow_redirects=False) as client:
                resp = await client.request(request.method, url, headers=headers)
        except httpx.RequestError:
            raise HTTPException(status_code=502, detail="PairDrop 시그널링 서비스에 연결할 수 없습니다.")

        out_headers = {"Cache-Control": "private, no-store", "X-Frame-Options": "SAMEORIGIN"}
        for h in ("content-type",):
            if h in resp.headers:
                out_headers[h] = resp.headers[h]
        return Response(content=resp.content, status_code=resp.status_code, headers=out_headers)

    @app.websocket("/pairdrop/server")
    async def proxy_pairdrop_ws(websocket: WebSocket):
        # Enforce SSO authentication + Origin check BEFORE accepting WebSocket upgrade!
        auth_header = websocket.headers.get("authorization")
        cookie_token = websocket.cookies.get(SESSION_COOKIE_NAME)
        user = extract_user_from_raw(auth_header, cookie_token)
        if not user:
            await websocket.close(code=4401, reason="SSO authentication required")
            return
        if not _is_tool_enabled("floating-drop"):
            await websocket.close(code=4503, reason="Floating Drop is disabled")
            return

        origin = websocket.headers.get("origin")
        host = websocket.headers.get("host")
        if origin and host:
            origin_host = origin.split("://")[-1].split("/")[0]
            if origin_host != host:
                await websocket.close(code=4403, reason="Cross-origin WebSocket rejected")
                return

        await websocket.accept()
        upstream_http = _pairdrop_upstream()
        upstream_ws_base = "wss://" + upstream_http[8:] if upstream_http.startswith("https://") else "ws://" + upstream_http[7:]
        query = str(websocket.url.query)
        upstream_url = f"{upstream_ws_base}/server" + (f"?{query}" if query else "")
        client_ip = websocket.client.host if websocket.client else "127.0.0.1"
        extra_headers = {
            "X-ToolBox-Assertion": create_pairdrop_assertion(user),
            "X-Forwarded-For": client_ip,
            "User-Agent": websocket.headers.get("user-agent", "ToolBox-Client"),
        }

        try:
            async with websockets.connect(
                upstream_url,
                additional_headers=extra_headers,
                max_size=4 * 1024 * 1024,
            ) as upstream_ws:
                async def client_to_upstream():
                    try:
                        while True:
                            msg = await websocket.receive()
                            if msg["type"] == "websocket.disconnect":
                                break
                            if msg.get("text") is not None:
                                await upstream_ws.send(msg["text"])
                            elif msg.get("bytes") is not None:
                                await upstream_ws.send(msg["bytes"])
                    except WebSocketDisconnect:
                        pass

                async def upstream_to_client():
                    try:
                        async for data in upstream_ws:
                            if isinstance(data, bytes):
                                await websocket.send_bytes(data)
                            else:
                                await websocket.send_text(data)
                    except Exception:
                        pass

                done, pending = await asyncio.wait(
                    [asyncio.create_task(client_to_upstream()), asyncio.create_task(upstream_to_client())],
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in pending:
                    task.cancel()
        except Exception:
            try:
                await websocket.close(code=1011, reason="Upstream signaling unavailable")
            except Exception:
                pass

    # ---- Built React SPA Fallback (`tool-box/dist`) ----
    @app.get("/{full_path:path}")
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
                "hint": "Build `tool-box` (`npm run build`) or access via Vite dev server.",
            },
        )

    return app


app = create_app()
