"""Floating Drop (PairDrop) Authenticated HTTP & WebSocket Reverse Proxy Router.

PORTING NOTE:
- 이식 시 이식 대상 `app.py`에 `app.include_router(floating_drop_proxy.router)`로 등록합니다.
- `core.auth_dev` import는 이식 대상 ToolBox의 실제 인증 모듈로 교체합니다.
- PairDrop(GPL-3.0)은 독립 컨테이너/프로세스로 실행되며, 본 라우터는 SSO 검증 +
  서명된 `X-ToolBox-Assertion` 주입 게이트 역할만 수행합니다.
"""
from __future__ import annotations

import asyncio
from typing import Dict

import httpx
import websockets
from fastapi import APIRouter, Depends, HTTPException, Request, Response, WebSocket, WebSocketDisconnect

from core.auth_dev import (
    SESSION_COOKIE_NAME,
    create_pairdrop_assertion,
    extract_user_from_raw,
    get_current_user,
)
from core.config import get_pairdrop_upstream_url
from services.tool_registry_service import is_tool_active

router = APIRouter(tags=["Floating Drop Proxy"])


@router.api_route("/pairdrop/{path:path}", methods=["GET", "POST", "HEAD"])
async def proxy_pairdrop_http(
    path: str,
    request: Request,
    user: Dict[str, str] = Depends(get_current_user),
):
    if not is_tool_active("floating-drop"):
        raise HTTPException(status_code=503, detail="현재 Floating Drop 도구가 비활성화되어 있습니다.")
    if ".." in path.split("/"):
        raise HTTPException(status_code=400, detail="잘못된 경로입니다.")

    upstream = get_pairdrop_upstream_url()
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


@router.websocket("/pairdrop/server")
async def proxy_pairdrop_ws(websocket: WebSocket):
    auth_header = websocket.headers.get("authorization")
    cookie_token = websocket.cookies.get(SESSION_COOKIE_NAME)
    user = extract_user_from_raw(auth_header, cookie_token)
    if not user:
        await websocket.close(code=4401, reason="SSO authentication required")
        return
    if not is_tool_active("floating-drop"):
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
    upstream_http = get_pairdrop_upstream_url()
    upstream_ws_base = (
        "wss://" + upstream_http[8:]
        if upstream_http.startswith("https://")
        else "ws://" + upstream_http[7:]
    )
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

            _done, pending = await asyncio.wait(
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
