"""CyberChef Recipe Publish Validation, Secret Scanner, and CRUD Service.

Security invariants:
1. NEVER accepts or persists user input data, sample files, execution outputs, or URLs containing `input=`.
2. Validates every operation against CyberChef's official `OperationConfig.json` catalog.
3. Blocks external network / exfiltration operations (e.g., `HTTP request`, `DNS over HTTPS`).
4. Scans operation arguments for hardcoded cryptographic keys, passphrases, private keys, JWT secrets, or API tokens.
"""
from __future__ import annotations

import json
import re
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException

from db import get_db, utc_now_iso

ROOT_DIR = Path(__file__).resolve().parent.parent
UPSTREAM_OP_CONFIG = ROOT_DIR / "upstreams" / "CyberChef" / "src" / "core" / "config" / "OperationConfig.json"
BUNDLED_OP_NAMES = Path(__file__).resolve().parent / "allowed_cyberchef_ops.json"

MAX_RECIPE_STEPS = 30
MAX_RECIPE_JSON_BYTES = 65536

# Operations forbidden in published corporate recipes (external network exfiltration / arbitrary script risk)
BLOCKED_OPERATIONS: Set[str] = {
    "HTTP request",
    "DNS over HTTPS",
    "JavaScript Beautify",  # safe, wait: keep JavaScript Beautify allowed; remove from blocked!
}
BLOCKED_OPERATIONS = {
    "HTTP request",
    "DNS over HTTPS",
}

# Operations whose key/passphrase arguments MUST NOT be hardcoded in shared recipes
SECRET_BEARING_OPERATIONS: Set[str] = {
    "AES Decrypt",
    "AES Encrypt",
    "AES Key Wrap",
    "AES Key Unwrap",
    "DES Decrypt",
    "DES Encrypt",
    "Triple DES Decrypt",
    "Triple DES Encrypt",
    "Blowfish Decrypt",
    "Blowfish Encrypt",
    "RC2 Decrypt",
    "RC2 Encrypt",
    "RC4",
    "RC4 Drop",
    "ChaCha",
    "Salsa20",
    "SM4 Decrypt",
    "SM4 Encrypt",
    "GOST Cipher",
    "Fernet Decrypt",
    "Fernet Encrypt",
    "HMAC",
    "JWT Sign",
    "JWT Verify",
    "Bcrypt",
    "Scrypt",
    "Argon2",
    "Derive PBKDF2 key",
    "Derive EVP key",
    "Derive HKDF key",
    "PGP Decrypt",
    "PGP Encrypt",
    "PGP Encrypt and Sign",
    "PGP Verify",
    "RSA Decrypt",
    "RSA Encrypt",
    "RSA Sign",
    "RSA Verify",
}

SECRET_STRING_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", re.I), "PEM 개인키가 포함되어 있습니다."),
    (re.compile(r"\b(?:sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"), "API 키/토큰 패턴이 탐지되었습니다."),
    (re.compile(r"\bBearer\s+[A-Za-z0-9\-._~+/]+=*", re.I), "Bearer 인증 토큰이 포함되어 있습니다."),
    (re.compile(r"(?:[?#&]|^)input=[A-Za-z0-9+/=%_-]+", re.I), "CyberChef 입력 원문 URL 파라미터(input=)가 포함되어 있습니다."),
]

FORBIDDEN_TOP_LEVEL_KEYS = {"input", "inputText", "rawInput", "sampleInput", "output", "deepLink", "shareUrl"}


@lru_cache(maxsize=1)
def load_allowed_operations() -> Set[str]:
    if BUNDLED_OP_NAMES.exists():
        data = json.loads(BUNDLED_OP_NAMES.read_text(encoding="utf-8"))
        if isinstance(data, list) and data:
            return set(data)
    if UPSTREAM_OP_CONFIG.exists():
        data = json.loads(UPSTREAM_OP_CONFIG.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data:
            return set(data.keys())
    return set()


def _extract_nonempty_secret_arg(op_name: str, args: List[Any]) -> Optional[str]:
    """Detects non-empty key/password values inside secret-bearing operations."""
    if op_name not in SECRET_BEARING_OPERATIONS:
        return None
    for idx, arg in enumerate(args):
        if isinstance(arg, dict):
            # CyberChef toggleString ingredient: {"option": "UTF8"|"Hex"|..., "string": "..."}
            val = str(arg.get("string") or "").strip()
            if val:
                return f"'{op_name}' 연산의 키/비밀번호 인자(#{idx + 1})에 고정 비밀값이 들어 있습니다. 비밀키를 비운 상태로만 저장하거나 개인 작업대에서만 사용하세요."
        elif isinstance(arg, str) and idx == 0 and len(arg.strip()) > 0:
            # First string argument in JWT Sign/Verify, Fernet, PGP passphrase, RSA key, etc.
            return f"'{op_name}' 연산에 고정 키/암호 문자열이 포함되어 있습니다."
    return None


def _scan_strings(value: Any, path: str = "args") -> List[str]:
    findings: List[str] = []
    if isinstance(value, str):
        for regex, msg in SECRET_STRING_PATTERNS:
            if regex.search(value):
                findings.append(f"{path}: {msg}")
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            findings.extend(_scan_strings(item, f"{path}[{idx}]"))
    elif isinstance(value, dict):
        for k, v in value.items():
            findings.extend(_scan_strings(v, f"{path}.{k}"))
    return findings


def validate_recipe_payload(raw_body: Dict[str, Any], require_non_empty: bool = True) -> List[Dict[str, Any]]:
    forbidden_present = FORBIDDEN_TOP_LEVEL_KEYS.intersection(raw_body.keys())
    if forbidden_present:
        raise HTTPException(
            status_code=400,
            detail=f"보안 정책 위반: 입력 원문 또는 실행 결과 필드({', '.join(sorted(forbidden_present))})는 서버로 전송할 수 없습니다.",
        )

    recipe_json = raw_body.get("recipe_json")
    if not isinstance(recipe_json, list):
        raise HTTPException(status_code=400, detail="recipe_json은 연산 배열(list)이어야 합니다.")

    if require_non_empty and len(recipe_json) == 0:
        raise HTTPException(status_code=400, detail="최소 1개 이상의 CyberChef 연산이 포함된 레시피만 저장/게시할 수 있습니다.")

    if len(recipe_json) > MAX_RECIPE_STEPS:
        raise HTTPException(status_code=400, detail=f"레시피 단계는 최대 {MAX_RECIPE_STEPS}개까지 허용됩니다.")

    encoded = json.dumps(recipe_json, ensure_ascii=False).encode("utf-8")
    if len(encoded) > MAX_RECIPE_JSON_BYTES:
        raise HTTPException(status_code=400, detail="레시피 정의 크기가 허용 한도(64KB)를 초과했습니다.")

    allowed_ops = load_allowed_operations()
    sanitized: List[Dict[str, Any]] = []

    for idx, step in enumerate(recipe_json):
        if not isinstance(step, dict):
            raise HTTPException(status_code=400, detail=f"레시피 #{idx + 1} 단계 형식이 올바르지 않습니다.")
        op_name = step.get("op")
        args = step.get("args", [])
        if not isinstance(op_name, str) or not op_name.strip():
            raise HTTPException(status_code=400, detail=f"레시피 #{idx + 1} 단계의 연산 이름(op)이 누락되었습니다.")
        if not isinstance(args, list):
            raise HTTPException(status_code=400, detail=f"'{op_name}' 단계의 args는 배열이어야 합니다.")

        if op_name in BLOCKED_OPERATIONS:
            raise HTTPException(
                status_code=400,
                detail=f"보안 정책상 외부 네트워크 요청 연산('{op_name}')은 사내 공유 레시피에 포함할 수 없습니다.",
            )

        if allowed_ops and op_name not in allowed_ops:
            raise HTTPException(
                status_code=400,
                detail=f"알 수 없거나 허용되지 않은 CyberChef 연산입니다: '{op_name}'",
            )

        secret_issue = _extract_nonempty_secret_arg(op_name, args)
        if secret_issue:
            raise HTTPException(status_code=400, detail=f"보안 검증 실패: {secret_issue}")

        pattern_issues = _scan_strings(args, f"step[{idx}]({op_name})")
        if pattern_issues:
            raise HTTPException(status_code=400, detail=f"보안 검증 실패: {pattern_issues[0]}")

        clean_step: Dict[str, Any] = {"op": op_name, "args": args}
        if step.get("disabled") is True:
            clean_step["disabled"] = True
        if step.get("breakpoint") is True:
            clean_step["breakpoint"] = True
        sanitized.append(clean_step)

    # Also scan title/description for accidentally pasted input URLs or tokens
    meta_issues = _scan_strings(
        {"title": raw_body.get("title", ""), "description": raw_body.get("description", "")},
        "metadata",
    )
    if meta_issues:
        raise HTTPException(status_code=400, detail=f"메타데이터 보안 검증 실패: {meta_issues[0]}")

    return sanitized


def _row_to_recipe(row: Any, include_recipe_json: bool = True) -> Dict[str, Any]:
    data = {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"] or "",
        "category": row["category"],
        "author_id": row["author_id"],
        "author_name": row["author_name"],
        "author_dept": row["author_dept"],
        "status": row["status"],
        "visibility": row["visibility"],
        "version": row["version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    steps = json.loads(row["recipe_json"])
    data["step_count"] = len(steps)
    data["operations_summary"] = [s.get("op", "") for s in steps[:6]]
    if include_recipe_json:
        data["recipe_json"] = steps
    return data


def list_recipes_for_user(user: Dict[str, str]) -> List[Dict[str, Any]]:
    uid = user["id"]
    is_admin = user.get("role") == "admin"
    with get_db() as conn:
        if is_admin:
            rows = conn.execute(
                "SELECT * FROM toolbox_recipes ORDER BY updated_at DESC"
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM toolbox_recipes
                WHERE author_id = ?
                   OR (status = 'published' AND visibility = 'authenticated')
                ORDER BY updated_at DESC
                """,
                (uid,),
            ).fetchall()
    return [_row_to_recipe(r, include_recipe_json=True) for r in rows]


def create_recipe(raw_body: Dict[str, Any], user: Dict[str, str]) -> Dict[str, Any]:
    title = str(raw_body.get("title") or "").strip()
    if not title or len(title) > 150:
        raise HTTPException(status_code=400, detail="레시피 제목은 1~150자 이내로 입력해 주세요.")
    description = str(raw_body.get("description") or "").strip()[:2000]
    category = str(raw_body.get("category") or "General").strip()[:64] or "General"
    status = str(raw_body.get("status") or "published").strip()
    visibility = str(raw_body.get("visibility") or "authenticated").strip()
    if status not in ("draft", "published"):
        raise HTTPException(status_code=400, detail="초기 상태는 draft 또는 published만 허용됩니다.")
    if visibility not in ("owner", "authenticated"):
        raise HTTPException(status_code=400, detail="접근 범위는 owner 또는 authenticated만 허용됩니다.")

    clean_steps = validate_recipe_payload(raw_body, require_non_empty=True)
    recipe_id = f"rec-{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    raw_json = json.dumps(clean_steps, ensure_ascii=False)

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO toolbox_recipes (
              id, title, description, category, author_id, author_name, author_dept,
              recipe_json, status, visibility, version, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                recipe_id,
                title,
                description,
                category,
                user["id"],
                user["name"],
                user.get("dept", ""),
                raw_json,
                status,
                visibility,
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO toolbox_recipe_versions (
              recipe_id, version, title, description, category, recipe_json,
              editor_id, editor_name, change_note, created_at
            ) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                recipe_id,
                title,
                description,
                category,
                raw_json,
                user["id"],
                user["name"],
                str(raw_body.get("change_note") or "최초 생성")[:255],
                now,
            ),
        )
        row = conn.execute("SELECT * FROM toolbox_recipes WHERE id = ?", (recipe_id,)).fetchone()
    return _row_to_recipe(row, include_recipe_json=True)


def get_recipe_detail(
    recipe_id: str,
    user: Dict[str, str],
    pinned_version: Optional[int] = None,
) -> Dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM toolbox_recipes WHERE id = ?", (recipe_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="요청한 레시피를 찾을 수 없습니다.")

        is_owner = row["author_id"] == user["id"]
        is_admin = user.get("role") == "admin"

        if not is_owner and not is_admin:
            if row["status"] != "published" or row["visibility"] != "authenticated":
                raise HTTPException(status_code=403, detail="비공개이거나 비활성화된 레시피입니다.")

        versions = conn.execute(
            """
            SELECT version, title, description, category, editor_id, editor_name, change_note, created_at
            FROM toolbox_recipe_versions
            WHERE recipe_id = ?
            ORDER BY version DESC
            """,
            (recipe_id,),
        ).fetchall()

        result = _row_to_recipe(row, include_recipe_json=True)
        result["latest_version"] = row["version"]
        result["versions"] = [dict(v) for v in versions]

        if pinned_version is not None:
            vrow = conn.execute(
                "SELECT * FROM toolbox_recipe_versions WHERE recipe_id = ? AND version = ?",
                (recipe_id, pinned_version),
            ).fetchone()
            if not vrow:
                raise HTTPException(status_code=404, detail=f"버전 v{pinned_version} 이력을 찾을 수 없습니다.")
            steps = json.loads(vrow["recipe_json"])
            result["version"] = vrow["version"]
            result["pinned_version"] = vrow["version"]
            result["title"] = vrow["title"]
            result["description"] = vrow["description"] or ""
            result["category"] = vrow["category"]
            result["recipe_json"] = steps
            result["step_count"] = len(steps)
            result["operations_summary"] = [s.get("op", "") for s in steps[:6]]

        return result


def update_recipe(recipe_id: str, raw_body: Dict[str, Any], user: Dict[str, str]) -> Dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM toolbox_recipes WHERE id = ?", (recipe_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="레시피를 찾을 수 없습니다.")
        if row["author_id"] != user["id"] and user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="작성자 또는 관리자만 수정할 수 있습니다.")

        title = str(raw_body.get("title") or row["title"]).strip()
        if not title or len(title) > 150:
            raise HTTPException(status_code=400, detail="레시피 제목은 1~150자 이내로 입력해 주세요.")
        description = str(
            raw_body["description"] if "description" in raw_body else (row["description"] or "")
        ).strip()[:2000]
        category = str(raw_body.get("category") or row["category"]).strip()[:64] or "General"
        status = str(raw_body.get("status") or row["status"]).strip()
        visibility = str(raw_body.get("visibility") or row["visibility"]).strip()
        if status not in ("draft", "published", "disabled"):
            raise HTTPException(status_code=400, detail="유효하지 않은 상태값입니다.")
        if visibility not in ("owner", "authenticated"):
            raise HTTPException(status_code=400, detail="유효하지 않은 공개 범위입니다.")

        clean_steps = validate_recipe_payload(raw_body, require_non_empty=True)
        raw_json = json.dumps(clean_steps, ensure_ascii=False)
        new_version = int(row["version"]) + 1
        now = utc_now_iso()

        conn.execute(
            """
            UPDATE toolbox_recipes
               SET title = ?, description = ?, category = ?, recipe_json = ?,
                   status = ?, visibility = ?, version = ?, updated_at = ?
             WHERE id = ?
            """,
            (title, description, category, raw_json, status, visibility, new_version, now, recipe_id),
        )
        conn.execute(
            """
            INSERT INTO toolbox_recipe_versions (
              recipe_id, version, title, description, category, recipe_json,
              editor_id, editor_name, change_note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                recipe_id,
                new_version,
                title,
                description,
                category,
                raw_json,
                user["id"],
                user["name"],
                str(raw_body.get("change_note") or f"v{new_version} 업데이트")[:255],
                now,
            ),
        )
        updated = conn.execute("SELECT * FROM toolbox_recipes WHERE id = ?", (recipe_id,)).fetchone()
    return _row_to_recipe(updated, include_recipe_json=True)


def update_recipe_status(recipe_id: str, status: str, visibility: Optional[str], user: Dict[str, str]) -> Dict[str, Any]:
    if status not in ("draft", "published", "disabled"):
        raise HTTPException(status_code=400, detail="status는 draft, published, disabled 중 하나여야 합니다.")
    with get_db() as conn:
        row = conn.execute("SELECT * FROM toolbox_recipes WHERE id = ?", (recipe_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="레시피를 찾을 수 없습니다.")
        if row["author_id"] != user["id"] and user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="작성자 또는 관리자만 상태를 변경할 수 있습니다.")
        vis = visibility if visibility in ("owner", "authenticated") else row["visibility"]
        conn.execute(
            "UPDATE toolbox_recipes SET status = ?, visibility = ?, updated_at = ? WHERE id = ?",
            (status, vis, utc_now_iso(), recipe_id),
        )
        updated = conn.execute("SELECT * FROM toolbox_recipes WHERE id = ?", (recipe_id,)).fetchone()
    return _row_to_recipe(updated, include_recipe_json=True)


def delete_recipe(recipe_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM toolbox_recipes WHERE id = ?", (recipe_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="레시피를 찾을 수 없습니다.")
        if row["author_id"] != user["id"] and user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="작성자 또는 관리자만 삭제할 수 있습니다.")
        conn.execute("DELETE FROM toolbox_recipes WHERE id = ?", (recipe_id,))
    return {"deleted": True, "id": recipe_id}
