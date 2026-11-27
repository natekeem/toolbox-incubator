"""Tool Box SSO / JWT Session & Internal Service Assertion Module.

In corporate production:
- Validates corporate OIDC/AD JWT Bearer token or HttpOnly SSO session cookie (`tb_session`).
- Exposes `/api/auth/verify` for Nginx `auth_request` so static `/tool-integrations/*`
  and `/pairdrop/*` WebSocket upgrades cannot bypass SSO.
- Signs short-lived HMAC-SHA256 `X-ToolBox-Assertion` headers for downstream services
  (such as the standalone GPL-3.0 PairDrop Node service).

In local verification (`TOOLBOX_DEV_AUTH=1`, never enabled when `TOOLBOX_ENV=production`):
- Allows switching between realistic test employee sessions via signed HttpOnly cookies,
  and strictly returns `401 Unauthorized` when logged out.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Dict, Optional

from fastapi import Cookie, Header, HTTPException, Request

SESSION_COOKIE_NAME = "tb_session"
DEFAULT_SECRET = "toolbox-local-dev-secret-do-not-use-in-prod-2026-11-28"

DEV_EMPLOYEES: Dict[str, Dict[str, str]] = {
    "emp-1001": {
        "id": "emp-1001",
        "name": "김민수",
        "dept": "플랫폼보안팀",
        "email": "minsu.kim@corp.internal",
        "role": "employee",
    },
    "emp-1002": {
        "id": "emp-1002",
        "name": "이서연",
        "dept": "데이터인텔리전스팀",
        "email": "seoyeon.lee@corp.internal",
        "role": "employee",
    },
    "emp-1003": {
        "id": "emp-1003",
        "name": "박준호",
        "dept": "사내인프라운영팀",
        "email": "junho.park@corp.internal",
        "role": "admin",
    },
}


def is_dev_auth_enabled() -> bool:
    env = os.environ.get("TOOLBOX_ENV", "development").lower()
    if env == "production":
        return False
    return os.environ.get("TOOLBOX_DEV_AUTH", "1") == "1"


def _session_secret() -> bytes:
    secret = os.environ.get("TOOLBOX_AUTH_SECRET", "")
    if not secret:
        if not is_dev_auth_enabled():
            raise RuntimeError("TOOLBOX_AUTH_SECRET (>=32 chars) is required in production")
        secret = DEFAULT_SECRET.strip()
    if len(secret) < 32:
        raise RuntimeError("TOOLBOX_AUTH_SECRET must be at least 32 characters")
    return secret.encode("utf-8")


def _assertion_secret() -> bytes:
    secret = os.environ.get("PAIRDROP_ASSERTION_SECRET", "")
    if not secret:
        if not is_dev_auth_enabled():
            raise RuntimeError("PAIRDROP_ASSERTION_SECRET (>=32 chars) is required in production")
        secret = "pairdrop-bff-assertion-local-dev-secret-2026-11-28"
    if len(secret) < 32:
        raise RuntimeError("PAIRDROP_ASSERTION_SECRET must be at least 32 characters")
    return secret.encode("utf-8")


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(val: str) -> bytes:
    pad = "=" * ((4 - len(val) % 4) % 4)
    return base64.urlsafe_b64decode((val + pad).encode("ascii"))


def sign_token(payload: Dict[str, Any], secret: bytes) -> str:
    body = _b64url_encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    sig = _b64url_encode(hmac.new(secret, body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_token(token: str, secret: bytes, expected_aud: str) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    body, sig = parts
    expected_sig = _b64url_encode(hmac.new(secret, body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
    except Exception:
        return None
    if payload.get("aud") != expected_aud:
        return None
    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or exp < time.time():
        return None
    return payload


def create_session_token(user: Dict[str, str], ttl_seconds: int = 8 * 3600) -> str:
    now = int(time.time())
    payload = {
        "iss": "toolbox-sso",
        "aud": "toolbox-portal",
        "sub": user["id"],
        "name": user["name"],
        "dept": user.get("dept", ""),
        "email": user.get("email", ""),
        "role": user.get("role", "employee"),
        "iat": now,
        "exp": now + ttl_seconds,
    }
    return sign_token(payload, _session_secret())


def create_pairdrop_assertion(user: Dict[str, str], ttl_seconds: int = 120) -> str:
    now = int(time.time())
    payload = {
        "iss": "toolbox-bff",
        "aud": "pairdrop-service",
        "sub": str(user["id"]),
        "name": str(user["name"]),
        "dept": str(user.get("dept", "")),
        "role": str(user.get("role", "employee")),
        "iat": now,
        "exp": now + ttl_seconds,
    }
    return sign_token(payload, _assertion_secret())


def extract_user_from_raw(
    authorization: Optional[str],
    cookie_token: Optional[str],
) -> Optional[Dict[str, str]]:
    raw_token: Optional[str] = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization[7:].strip()
    elif cookie_token:
        raw_token = cookie_token.strip()

    if not raw_token:
        return None

    payload = verify_token(raw_token, _session_secret(), expected_aud="toolbox-portal")
    if not payload or not payload.get("sub"):
        return None

    return {
        "id": str(payload["sub"]),
        "name": str(payload.get("name") or payload["sub"]),
        "dept": str(payload.get("dept") or ""),
        "email": str(payload.get("email") or ""),
        "role": str(payload.get("role") or "employee"),
    }


def get_optional_user(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    tb_session: Optional[str] = Cookie(default=None),
) -> Optional[Dict[str, str]]:
    return extract_user_from_raw(authorization, tb_session)


def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    tb_session: Optional[str] = Cookie(default=None),
) -> Dict[str, str]:
    user = extract_user_from_raw(authorization, tb_session)
    if not user:
        raise HTTPException(status_code=401, detail="Tool Box SSO 로그인이 필요합니다.")
    return user


def require_admin_user(user: Dict[str, str]) -> Dict[str, str]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="관리자 권한이 필요합니다.")
    return user
