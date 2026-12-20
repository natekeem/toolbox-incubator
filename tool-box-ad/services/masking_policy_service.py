"""Shared Security Policy Service (Phase 3):
- Frozen `contracts/policy.schema.json` v1.0 wire compatibility (`PolicyResolver`, `PRESET_MAP`, `options`)
- Extended v2.0 `PolicySpecV2` & `RuleSpecV2` (`label_value`, `schema`, `fuzzy`, `mandatory`, multi-line `context`)
- Atomic Shared Rules + 20 Semiconductor & Business Presets (zero duplicate rule implementations)
- Per-user Policy CRUD, Clone, Enable/Disable, Full Version History, Diff, and Version Restore / Rollback
- Admin-governed Corporate Mandatory Policies (`scope='corporate_mandatory'`, non-weakenable by personal policies)
- Credential-free integrity-verified `MaskingPolicyBundleV1` export for Local Agent Runtime
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from fastapi import HTTPException
from pydantic import ValidationError

from core.config import get_sqlite_path
from core.db import _get_connection, execute_insert, execute_query, execute_update, utc_now_iso
from core.stats import record_complete
from models.masking_policy import Policy, Rule
from services.masking_core.compiler import (
    build_policy_bundle,
    compile_policy_v2_to_v1_dict,
    detect_policy_conflicts,
    diff_policies,
)
from services.masking_core.recognizers.pii_recognizers import (
    DEFAULT_PII_CATALOG,
    MANDATORY_PII_RULE_IDS,
)
from services.masking_core.types import OperatorSettings, PolicySpecV2, RuleSpecV2
from services.masking_rules import BUILTINS
from services.preset_catalog import ATOMIC_SHARED_RULES, HYDRATED_PRESET_MAP, HYDRATED_PRESETS

MAX_POLICY_JSON_BYTES = 65_536
MAX_POLICIES_PER_USER = 50

FORBIDDEN_RAW_CONTENT_KEYS = {
    "text",
    "input",
    "inputText",
    "rawInput",
    "raw_text",
    "sample_text",
    "masked_text",
    "output",
    "file",
    "image",
    "ocr_text",
}

# Backward-compatible exports used by `api/image_masking.py` and Phase 1~2 tests
SYNTHETIC_PRESETS: List[Dict[str, Any]] = HYDRATED_PRESETS
PRESET_MAP: Dict[str, Dict[str, Any]] = HYDRATED_PRESET_MAP

_schema_lock = threading.Lock()
_initialized_db_paths: set[str] = set()


def reset_dev_schema_cache() -> None:
    with _schema_lock:
        _initialized_db_paths.clear()


def ensure_masking_policy_schema() -> None:
    """Idempotently initialize/upgrade SQLite tables in DEV HARNESS mode."""
    if os.environ.get("TOOLBOX_ENV", "development").lower() == "production":
        return
    db_key = str(get_sqlite_path())
    if db_key in _initialized_db_paths:
        return
    with _schema_lock:
        if db_key in _initialized_db_paths:
            return
        conn = sqlite3.connect(db_key)
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS toolbox_masking_share_requests (
                  id TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  source_id TEXT NOT NULL,
                  source_version INTEGER NOT NULL,
                  title TEXT NOT NULL,
                  status TEXT NOT NULL DEFAULT 'pending',
                  published_id TEXT,
                  reviewer_id TEXT,
                  created_at TEXT NOT NULL,
                  reviewed_at TEXT,
                  UNIQUE(source_id, source_version)
                );
                CREATE TABLE IF NOT EXISTS toolbox_masking_policies (
                  id TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  owner_name TEXT NOT NULL,
                  owner_dept TEXT NOT NULL DEFAULT '',
                  scope TEXT NOT NULL DEFAULT 'personal',
                  enabled INTEGER NOT NULL DEFAULT 1,
                  title TEXT NOT NULL,
                  description TEXT NULL,
                  preset_ids_json TEXT NOT NULL DEFAULT '[]',
                  policy_json TEXT NOT NULL,
                  policy_v2_json TEXT NULL,
                  is_default INTEGER NOT NULL DEFAULT 0,
                  version INTEGER NOT NULL DEFAULT 1,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_masking_policies_owner ON toolbox_masking_policies(owner_id);

                CREATE TABLE IF NOT EXISTS toolbox_masking_policy_versions (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  policy_id TEXT NOT NULL,
                  version INTEGER NOT NULL,
                  owner_id TEXT NOT NULL,
                  editor_id TEXT NOT NULL,
                  editor_name TEXT NOT NULL,
                  scope TEXT NOT NULL DEFAULT 'personal',
                  title TEXT NOT NULL,
                  description TEXT NULL,
                  preset_ids_json TEXT NOT NULL DEFAULT '[]',
                  policy_json TEXT NOT NULL,
                  policy_v2_json TEXT NULL,
                  change_note TEXT NOT NULL DEFAULT '',
                  created_at TEXT NOT NULL,
                  UNIQUE(policy_id, version)
                );
                CREATE INDEX IF NOT EXISTS idx_masking_policy_ver_pid ON toolbox_masking_policy_versions(policy_id);

                CREATE TABLE IF NOT EXISTS toolbox_masking_feedback (
                  id TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  owner_name TEXT NOT NULL,
                  owner_dept TEXT NOT NULL DEFAULT '',
                  scope TEXT NOT NULL DEFAULT 'personal',
                  feedback_type TEXT NOT NULL,
                  category TEXT NOT NULL,
                  related_rule_id TEXT NOT NULL DEFAULT '',
                  policy_id TEXT NOT NULL DEFAULT '',
                  policy_version TEXT NOT NULL DEFAULT '2.0.0',
                  detector_engine TEXT NOT NULL DEFAULT 'balanced',
                  generalized_shape TEXT NOT NULL DEFAULT '',
                  minimized_context_json TEXT NOT NULL DEFAULT '{}',
                  encrypted_example_blob TEXT NULL,
                  status TEXT NOT NULL DEFAULT 'recorded',
                  candidate_id TEXT NOT NULL DEFAULT '',
                  created_at TEXT NOT NULL,
                  expires_at TEXT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_masking_feedback_owner ON toolbox_masking_feedback(owner_id);

                CREATE TABLE IF NOT EXISTS toolbox_masking_rule_candidates (
                  id TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  owner_name TEXT NOT NULL,
                  target_scope TEXT NOT NULL DEFAULT 'personal',
                  target_policy_id TEXT NOT NULL DEFAULT '',
                  feedback_id TEXT NOT NULL DEFAULT '',
                  origin TEXT NOT NULL DEFAULT 'pattern_inference',
                  rule_v2_json TEXT NOT NULL,
                  rule_v1_json TEXT NULL,
                  test_report_json TEXT NOT NULL,
                  status TEXT NOT NULL DEFAULT 'pending',
                  applied_policy_version INTEGER NULL,
                  pre_apply_policy_version INTEGER NULL,
                  reviewer_id TEXT NOT NULL DEFAULT '',
                  review_note TEXT NOT NULL DEFAULT '',
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_masking_candidates_owner ON toolbox_masking_rule_candidates(owner_id, status);

                CREATE TABLE IF NOT EXISTS toolbox_masking_recipes (
                  id TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  owner_name TEXT NOT NULL,
                  owner_dept TEXT NOT NULL DEFAULT '',
                  visibility TEXT NOT NULL DEFAULT 'owner',
                  title TEXT NOT NULL,
                  description TEXT NULL,
                  policy_id TEXT NOT NULL DEFAULT '',
                  policy_version TEXT NOT NULL DEFAULT '2.0.0',
                  preset_ids_json TEXT NOT NULL DEFAULT '[]',
                  input_format TEXT NOT NULL DEFAULT 'auto',
                  output_format TEXT NOT NULL DEFAULT 'same',
                  processing_mode TEXT NOT NULL DEFAULT 'balanced',
                  sensitivity INTEGER NOT NULL DEFAULT 65,
                  default_operator TEXT NOT NULL DEFAULT 'category_label',
                  category_operators_json TEXT NOT NULL DEFAULT '{}',
                  column_mapping_json TEXT NOT NULL DEFAULT '{}',
                  column_operators_json TEXT NOT NULL DEFAULT '{}',
                  drop_columns_json TEXT NOT NULL DEFAULT '[]',
                  pseudonym_scope TEXT NOT NULL DEFAULT 'document',
                  verify_conditions_json TEXT NOT NULL DEFAULT '{}',
                  version INTEGER NOT NULL DEFAULT 1,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_masking_recipes_owner ON toolbox_masking_recipes(owner_id);
                """
            )
            # Additive column migration for pre-existing Phase 1~2 SQLite files
            existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(toolbox_masking_policies)").fetchall()}
            if "scope" not in existing_cols:
                conn.execute("ALTER TABLE toolbox_masking_policies ADD COLUMN scope TEXT NOT NULL DEFAULT 'personal'")
            if "enabled" not in existing_cols:
                conn.execute("ALTER TABLE toolbox_masking_policies ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1")
            if "policy_v2_json" not in existing_cols:
                conn.execute("ALTER TABLE toolbox_masking_policies ADD COLUMN policy_v2_json TEXT NULL")

            now = utc_now_iso()
            reg_cols = {r[1] for r in conn.execute("PRAGMA table_info(tool_registry)").fetchall()}
            if "tool_id" in reg_cols:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO tool_registry (
                      tool_id, name, description, category, icon, route_path,
                      status, sort_order, has_run_action, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'active', 190, 1, ?, ?)
                    """,
                    (
                        "text-masking",
                        "AI Text Masking",
                        "공통 보안 정책·Rule Builder·적응형 학습 기반 개인정보 및 기업 기밀 비식별화 도구",
                        "security",
                        "🔏",
                        "/tools/text-masking",
                        now,
                        now,
                    ),
                )
            conn.commit()
            _initialized_db_paths.add(db_key)
        finally:
            conn.close()


def get_policy_catalog() -> Dict[str, Any]:
    """Return built-in PII catalog, legacy v1 builtins, atomic rule count, and 20 versioned presets."""
    return {
        "schema_version": "1.0",
        "extended_schema_version": "2.0",
        "max_rules": 50,
        "max_rules_v2": 200,
        "atomic_shared_rule_count": len(ATOMIC_SHARED_RULES),
        "builtins": [r.model_dump() for r in BUILTINS],
        "default_pii_catalog": DEFAULT_PII_CATALOG,
        "presets": [
            {
                "id": p["id"],
                "preset_version": p["preset_version"],
                "group": p["group"],
                "domain": p["domain"],
                "title": p["title"],
                "description": p["description"],
                "synthetic_notice": p["synthetic_notice"],
                "rule_ids": p["rule_ids"],
                "rule_count": len(p["rules"]),
                "rules": [r.model_dump() for r in p["rules"]],
                "rules_v2": [r.to_v2_dict() for r in p["rules_v2"]],
            }
            for p in HYDRATED_PRESETS
        ],
    }


# ---- Validation Helpers ----

def _reject_forbidden_content_keys(raw_body: Dict[str, Any]) -> None:
    present = FORBIDDEN_RAW_CONTENT_KEYS.intersection(raw_body.keys())
    if present:
        raise HTTPException(
            status_code=400,
            detail=f"보안 정책 위반: 정책 API에는 원문 텍스트나 파일 필드({', '.join(sorted(present))})를 전송할 수 없습니다.",
        )


def validate_preset_ids(preset_ids: Sequence[str]) -> List[str]:
    cleaned: List[str] = []
    seen: set[str] = set()
    for pid in preset_ids:
        val = str(pid or "").strip()
        if not val:
            continue
        if val not in PRESET_MAP:
            raise HTTPException(status_code=400, detail=f"알 수 없는 정책 프리셋 ID입니다: '{val}'")
        if val not in seen:
            cleaned.append(val)
            seen.add(val)
    return cleaned


def parse_and_validate_policy(raw_policy: Union[str, Dict[str, Any], Policy, None]) -> Policy:
    """Validate a policy object or JSON string strictly against frozen `contracts/policy.schema.json` (v1.0)."""
    if raw_policy is None:
        return Policy()
    if isinstance(raw_policy, Policy):
        encoded = raw_policy.model_dump_json().encode("utf-8")
        if len(encoded) > MAX_POLICY_JSON_BYTES:
            raise HTTPException(status_code=413, detail="정책 크기가 허용 한도(64KB)를 초과했습니다.")
        return raw_policy
    if isinstance(raw_policy, str):
        if len(raw_policy.encode("utf-8")) > MAX_POLICY_JSON_BYTES:
            raise HTTPException(status_code=413, detail="정책 크기가 허용 한도(64KB)를 초과했습니다.")
        raw_str = raw_policy.strip()
        if not raw_str:
            return Policy()
        try:
            return Policy.model_validate_json(raw_str)
        except ValidationError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"정책 스키마 검증 실패: {exc.errors()[0].get('msg', 'invalid policy')}",
            ) from None
    if isinstance(raw_policy, dict):
        _reject_forbidden_content_keys(raw_policy)
        encoded = json.dumps(raw_policy, ensure_ascii=False).encode("utf-8")
        if len(encoded) > MAX_POLICY_JSON_BYTES:
            raise HTTPException(status_code=413, detail="정책 크기가 허용 한도(64KB)를 초과했습니다.")
        try:
            return Policy.model_validate(raw_policy)
        except ValidationError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"정책 스키마 검증 실패: {exc.errors()[0].get('msg', 'invalid policy')}",
            ) from None
    raise HTTPException(status_code=422, detail="유효하지 않은 정책 형식입니다.")


def parse_and_validate_rules_v2(raw_rules_v2: Optional[Sequence[Dict[str, Any]]]) -> List[RuleSpecV2]:
    if not raw_rules_v2:
        return []
    out: List[RuleSpecV2] = []
    seen: set[str] = set()
    for item in raw_rules_v2:
        if not isinstance(item, dict):
            raise HTTPException(status_code=422, detail="유효하지 않은 v2 규칙 객체입니다.")
        _reject_forbidden_content_keys(item)
        rid = str(item.get("id") or "").strip()
        if not rid or rid.startswith("builtin.") or rid in MANDATORY_PII_RULE_IDS:
            raise HTTPException(status_code=422, detail=f"예약되었거나 유효하지 않은 규칙 ID입니다: '{rid}'")
        if rid in seen:
            raise HTTPException(status_code=422, detail=f"중복된 규칙 ID입니다: '{rid}'")
        seen.add(rid)
        r_spec = RuleSpecV2.from_dict(item)
        if r_spec.type == "regex":
            if not r_spec.pattern or len(r_spec.pattern) > 512:
                raise HTTPException(status_code=422, detail=f"규칙 '{rid}'의 정규식 패턴이 누락되었거나 512자를 초과했습니다.")
            import regex as _rx
            try:
                _rx.compile(r_spec.pattern, flags=_rx.IGNORECASE)
            except _rx.error as exc:
                raise HTTPException(status_code=422, detail=f"잘못된 정규식 구문('{rid}'): {exc}") from None
        elif r_spec.type in ("keyword", "context", "label_value", "fuzzy") and not r_spec.values:
            raise HTTPException(status_code=422, detail=f"규칙 '{rid}'에는 최소 1개의 값(values)이 필요합니다.")
        elif r_spec.type == "schema" and not (r_spec.column_names or r_spec.values):
            raise HTTPException(status_code=422, detail=f"스키마 규칙 '{rid}'에는 컬럼명이 필요합니다.")
        elif r_spec.type == "semantic" and not r_spec.instruction.strip():
            raise HTTPException(status_code=422, detail=f"시맨틱 규칙 '{rid}'에는 지침(instruction)이 필요합니다.")
        out.append(r_spec)
    return out


# ---- Saved Policy Row Serialization & Version History ----

def _row_to_saved_policy(row: Dict[str, Any]) -> Dict[str, Any]:
    preset_ids = (
        json.loads(row["preset_ids_json"])
        if isinstance(row["preset_ids_json"], str)
        else (row["preset_ids_json"] or [])
    )
    policy_dict = (
        json.loads(row["policy_json"])
        if isinstance(row["policy_json"], str)
        else row["policy_json"]
    )
    raw_v2 = row.get("policy_v2_json")
    v2_rules = (
        json.loads(raw_v2)
        if isinstance(raw_v2, str) and raw_v2
        else (raw_v2 if isinstance(raw_v2, list) else policy_dict.get("rules", []))
    )
    return {
        "id": row["id"],
        "owner_id": row["owner_id"],
        "owner_name": row["owner_name"],
        "owner_dept": row["owner_dept"],
        "scope": row.get("scope") or "personal",
        "enabled": bool(row.get("enabled", 1)),
        "title": row["title"],
        "description": row["description"] or "",
        "preset_ids": preset_ids,
        "policy": policy_dict,
        "rules_v2": v2_rules,
        "rule_count": len(v2_rules),
        "wire_rule_count": len(policy_dict.get("rules", [])),
        "is_default": bool(row["is_default"]),
        "version": int(row["version"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _record_policy_version_snapshot(
    *,
    policy_id: str,
    version: int,
    owner_id: str,
    editor: Dict[str, str],
    scope: str,
    title: str,
    description: str,
    preset_ids: Sequence[str],
    policy_v1_dict: Dict[str, Any],
    rules_v2_dicts: Sequence[Dict[str, Any]],
    change_note: str,
    created_at: str,
    connection: Optional[sqlite3.Connection] = None,
) -> None:
    insert = connection.execute if connection is not None else execute_insert
    insert(
        """
        INSERT INTO toolbox_masking_policy_versions (
          policy_id, version, owner_id, editor_id, editor_name, scope, title, description,
          preset_ids_json, policy_json, policy_v2_json, change_note, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            policy_id,
            version,
            owner_id,
            editor["id"],
            editor.get("name", editor["id"]),
            scope,
            title,
            description,
            json.dumps(list(preset_ids), ensure_ascii=False),
            json.dumps(policy_v1_dict, ensure_ascii=False),
            json.dumps(list(rules_v2_dicts), ensure_ascii=False),
            change_note[:500],
            created_at,
        ),
    )


def list_user_policies(user: Dict[str, str]) -> List[Dict[str, Any]]:
    """Return strictly the caller's own personal/team policies (strict tenant isolation)."""
    ensure_masking_policy_schema()
    rows = execute_query(
        """
        SELECT * FROM toolbox_masking_policies
         WHERE owner_id = ? AND (scope IS NULL OR scope NOT IN ('corporate_shared', 'corporate_mandatory'))
         ORDER BY is_default DESC, updated_at DESC
        """,
        (user["id"],),
    )
    return [_row_to_saved_policy(r) for r in rows]


def list_corporate_policies() -> List[Dict[str, Any]]:
    """Return admin-governed corporate mandatory policies visible across the organization."""
    ensure_masking_policy_schema()
    rows = execute_query(
        """
        SELECT * FROM toolbox_masking_policies
         WHERE scope = 'corporate_mandatory'
         ORDER BY updated_at DESC
        """
    )
    return [_row_to_saved_policy(r) for r in rows]


def list_shared_policies(user: Dict[str, str]) -> List[Dict[str, Any]]:
    ensure_masking_policy_schema()
    return [_row_to_saved_policy(row) for row in execute_query(
        """SELECT * FROM toolbox_masking_policies
           WHERE scope = 'corporate_shared' AND (enabled = 1 OR ? = 1)
           ORDER BY updated_at DESC, id ASC""",
        (int(user.get("role") == "admin"),),
    )]


def list_share_requests(user: Dict[str, str]) -> List[Dict[str, Any]]:
    ensure_masking_policy_schema()
    return execute_query(
        """SELECT * FROM toolbox_masking_share_requests
           WHERE owner_id = ? OR ? = 1 ORDER BY created_at DESC LIMIT 100""",
        (user["id"], int(user.get("role") == "admin")),
    )


def submit_share_request(policy_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    policy = get_user_policy(policy_id, user)
    if policy["scope"] != "personal" or policy["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="내 개인 정책만 공유를 요청할 수 있습니다.")
    request_id = f"share-{uuid.uuid4().hex}"
    try:
        execute_insert(
            """INSERT INTO toolbox_masking_share_requests
               (id, owner_id, source_id, source_version, title, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (request_id, user["id"], policy_id, policy["version"], policy["title"], utc_now_iso()),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="이미 이 버전의 공유 요청이 있습니다.") from exc
    return {"id": request_id, "status": "pending"}


def review_share_request(request_id: str, approved: bool, user: Dict[str, str]) -> Dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="전사 공유 승인은 관리자만 할 수 있습니다.")
    ensure_masking_policy_schema()
    now = utc_now_iso()
    published_id = f"pol-{uuid.uuid4().hex[:12]}" if approved else None
    status = "approved" if approved else "rejected"
    with _get_connection() as conn:
        updated = conn.execute(
            """UPDATE toolbox_masking_share_requests
               SET status = ?, reviewer_id = ?, reviewed_at = ?, published_id = ?
               WHERE id = ? AND status = 'pending'""",
            (status, user["id"], now, published_id, request_id),
        )
        if updated.rowcount != 1:
            raise HTTPException(status_code=409, detail="검토 가능한 공유 요청이 없습니다.")
        if approved:
            # Publish exactly the submitted version, and reject a changed source.
            inserted = conn.execute(
                """INSERT INTO toolbox_masking_policies
                   (id, owner_id, owner_name, owner_dept, scope, enabled, title, description,
                    preset_ids_json, policy_json, policy_v2_json, is_default, version, created_at, updated_at)
                   SELECT ?, p.owner_id, p.owner_name, p.owner_dept, 'corporate_shared', 1,
                          p.title, p.description, p.preset_ids_json, p.policy_json, p.policy_v2_json, 0, 1, ?, ?
                   FROM toolbox_masking_policies p JOIN toolbox_masking_share_requests r ON r.source_id = p.id
                   WHERE r.id = ? AND p.owner_id = r.owner_id AND p.scope = 'personal' AND p.version = r.source_version""",
                (published_id, now, now, request_id),
            )
            if inserted.rowcount != 1:
                raise HTTPException(status_code=409, detail="정책이 변경되었습니다. 최신 버전으로 다시 요청해 주세요.")
            conn.execute(
                """INSERT INTO toolbox_masking_policy_versions
                   (policy_id, version, owner_id, editor_id, editor_name, scope, title, description,
                    preset_ids_json, policy_json, policy_v2_json, change_note, created_at)
                   SELECT id, version, owner_id, ?, ?, scope, title, description,
                          preset_ids_json, policy_json, policy_v2_json, ?, ?
                   FROM toolbox_masking_policies WHERE id = ?""",
                (user["id"], user.get("name", user["id"]), f"전사 공유 승인 {request_id}", now, published_id),
            )
    return {"id": request_id, "status": status, "published_id": published_id}


def get_user_policy(policy_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    ensure_masking_policy_schema()
    rows = execute_query("SELECT * FROM toolbox_masking_policies WHERE id = ?", (policy_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="요청한 보안 정책을 찾을 수 없습니다.")
    row = rows[0]
    scope = row.get("scope") or "personal"
    if scope in ("corporate_shared", "corporate_mandatory"):
        if scope == "corporate_shared" and not row["enabled"] and user.get("role") != "admin":
            raise HTTPException(status_code=404, detail="공유 정책이 비활성화되었습니다.")
        return _row_to_saved_policy(row)
    if row["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="본인이 소유한 보안 정책만 조회할 수 있습니다.")
    return _row_to_saved_policy(row)


def _prepare_policy_storage_payloads(
    raw_body: Dict[str, Any],
    fallback_policy_dict: Optional[Dict[str, Any]] = None,
    fallback_rules_v2: Optional[List[Dict[str, Any]]] = None,
    *,
    force_mandatory: bool = False,
) -> Tuple[Policy, List[Dict[str, Any]]]:
    base_pol_raw = raw_body.get("policy") if raw_body.get("policy") is not None else (fallback_policy_dict or {})
    validated_v1_base = parse_and_validate_policy(base_pol_raw)

    if raw_body.get("rules_v2") is not None:
        v2_specs = parse_and_validate_rules_v2(raw_body.get("rules_v2"))
    elif "policy" in raw_body and raw_body["policy"] is not None:
        v2_specs = [RuleSpecV2.from_dict(r.model_dump()) for r in validated_v1_base.rules]
    elif fallback_rules_v2 is not None:
        v2_specs = parse_and_validate_rules_v2(fallback_rules_v2)
    else:
        v2_specs = [RuleSpecV2.from_dict(r.model_dump()) for r in validated_v1_base.rules]

    if force_mandatory:
        for r in v2_specs:
            r.mandatory = True

    try:
        compiled_v1_dict = compile_policy_v2_to_v1_dict(
            PolicySpecV2(
                enable_text_llm=validated_v1_base.enable_text_llm,
                enable_vision_llm=validated_v1_base.enable_vision_llm,
                padding_px=validated_v1_base.padding_px,
                rules=v2_specs,
            ),
            allow_compaction=True,
        )
    except ValueError:
        raise HTTPException(422, "정책을 v1 규칙 한도 안에서 안전하게 변환할 수 없습니다.") from None
    compiled_v1_obj = parse_and_validate_policy(compiled_v1_dict)
    return compiled_v1_obj, [r.to_v2_dict() for r in v2_specs]


def create_user_policy(
    raw_body: Dict[str, Any], user: Dict[str, str], *, version_editor: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    ensure_masking_policy_schema()
    _reject_forbidden_content_keys(raw_body)

    title = str(raw_body.get("title") or "").strip()
    if not title or len(title) > 150:
        raise HTTPException(status_code=400, detail="정책 제목은 1~150자 이내로 입력해 주세요.")
    description = str(raw_body.get("description") or "").strip()[:2000]
    scope = str(raw_body.get("scope") or "personal").strip()
    if scope == "corporate_mandatory" and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="전사 공통 필수 정책은 관리자(admin) 권한으로만 생성할 수 있습니다.")
    if scope == "corporate_shared":
        raise HTTPException(status_code=403, detail="전사 공유는 승인 절차를 이용해 주세요.")
    if scope not in ("personal", "team", "corporate_mandatory"):
        scope = "personal"

    preset_ids = validate_preset_ids(raw_body.get("preset_ids") or [])
    compiled_v1, v2_dicts = _prepare_policy_storage_payloads(
        raw_body,
        force_mandatory=(scope == "corporate_mandatory"),
    )
    is_default = 1 if bool(raw_body.get("is_default", False)) else 0
    enabled = 1 if bool(raw_body.get("enabled", True)) else 0

    existing = execute_query(
        "SELECT COUNT(*) AS cnt FROM toolbox_masking_policies WHERE owner_id = ?",
        (user["id"],),
    )
    if existing and int(existing[0]["cnt"]) >= MAX_POLICIES_PER_USER:
        raise HTTPException(status_code=400, detail=f"개인 보안 정책은 최대 {MAX_POLICIES_PER_USER}개까지 저장할 수 있습니다.")

    policy_id = f"pol-{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    v1_dict = compiled_v1.model_dump()

    execute_insert(
        """
        INSERT INTO toolbox_masking_policies (
          id, owner_id, owner_name, owner_dept, scope, enabled, title, description,
          preset_ids_json, policy_json, policy_v2_json, is_default, version, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            policy_id,
            user["id"],
            user.get("name", user["id"]),
            user.get("dept", ""),
            scope,
            enabled,
            title,
            description,
            json.dumps(preset_ids, ensure_ascii=False),
            json.dumps(v1_dict, ensure_ascii=False),
            json.dumps(v2_dicts, ensure_ascii=False),
            is_default,
            now,
            now,
        ),
    )
    _record_policy_version_snapshot(
        policy_id=policy_id,
        version=1,
        owner_id=user["id"],
        editor=version_editor or user,
        scope=scope,
        title=title,
        description=description,
        preset_ids=preset_ids,
        policy_v1_dict=v1_dict,
        rules_v2_dicts=v2_dicts,
        change_note=str(raw_body.get("change_note") or "초기 정책 생성"),
        created_at=now,
    )
    record_complete(user, "text-masking")
    return get_user_policy(policy_id, user)


def update_user_policy(
    policy_id: str,
    raw_body: Dict[str, Any],
    user: Dict[str, str],
    *,
    expected_version: Optional[int] = None,
    version_editor: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    ensure_masking_policy_schema()
    _reject_forbidden_content_keys(raw_body)

    rows = execute_query("SELECT * FROM toolbox_masking_policies WHERE id = ?", (policy_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="보안 정책을 찾을 수 없습니다.")
    row = rows[0]
    cur_scope = row.get("scope") or "personal"
    if cur_scope in ("corporate_shared", "corporate_mandatory"):
        if user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="전사 공통 필수 정책은 관리자만 수정할 수 있습니다.")
    elif row["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="본인이 소유한 보안 정책만 수정할 수 있습니다.")

    if expected_version is not None and int(row["version"]) != expected_version:
        raise HTTPException(409, "정책 버전이 변경되었습니다. 다시 검토해 주세요.")

    current = _row_to_saved_policy(row)
    title = str(raw_body["title"] if "title" in raw_body and raw_body["title"] is not None else current["title"]).strip()
    if not title or len(title) > 150:
        raise HTTPException(status_code=400, detail="정책 제목은 1~150자 이내로 입력해 주세요.")

    description = str(
        raw_body["description"] if "description" in raw_body and raw_body["description"] is not None else current["description"]
    ).strip()[:2000]

    preset_ids = (
        validate_preset_ids(raw_body["preset_ids"])
        if "preset_ids" in raw_body and raw_body["preset_ids"] is not None
        else current["preset_ids"]
    )

    next_scope = str(raw_body.get("scope") or cur_scope)
    if "corporate_shared" in (cur_scope, next_scope) and cur_scope != next_scope:
        raise HTTPException(status_code=403, detail="전사 공유는 승인 절차를 이용해 주세요.")
    if next_scope == "corporate_mandatory" and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="관리자만 전사 공통 필수 정책으로 전환할 수 있습니다.")

    compiled_v1, v2_dicts = _prepare_policy_storage_payloads(
        raw_body,
        fallback_policy_dict=current["policy"],
        fallback_rules_v2=current["rules_v2"],
        force_mandatory=(next_scope == "corporate_mandatory"),
    )

    is_default = (
        (1 if bool(raw_body["is_default"]) else 0)
        if "is_default" in raw_body and raw_body["is_default"] is not None
        else (1 if current["is_default"] else 0)
    )
    enabled = (
        (1 if bool(raw_body["enabled"]) else 0)
        if "enabled" in raw_body and raw_body["enabled"] is not None
        else (1 if current["enabled"] else 0)
    )
    # Corporate mandatory policies cannot be disabled by non-admins
    if next_scope == "corporate_mandatory" and user.get("role") != "admin":
        enabled = 1

    next_version = int(row["version"]) + 1
    now = utc_now_iso()
    v1_dict = compiled_v1.model_dump()

    with _get_connection() as conn:
        updated = conn.execute(
            """
            UPDATE toolbox_masking_policies
               SET scope = ?, enabled = ?, title = ?, description = ?, preset_ids_json = ?,
                   policy_json = ?, policy_v2_json = ?, is_default = ?, version = ?, updated_at = ?
             WHERE id = ? AND version = ?
            """,
            (
                next_scope,
                enabled,
                title,
                description,
                json.dumps(preset_ids, ensure_ascii=False),
                json.dumps(v1_dict, ensure_ascii=False),
                json.dumps(v2_dicts, ensure_ascii=False),
                is_default,
                next_version,
                now,
                policy_id,
                next_version - 1,
            ),
        )
        if updated.rowcount != 1:
            raise HTTPException(409, "정책 버전이 변경되었습니다. 다시 검토해 주세요.")
        _record_policy_version_snapshot(
            policy_id=policy_id,
            version=next_version,
            owner_id=row["owner_id"],
            editor=version_editor or user,
            scope=next_scope,
            title=title,
            description=description,
            preset_ids=preset_ids,
            policy_v1_dict=v1_dict,
            rules_v2_dicts=v2_dicts,
            change_note=str(raw_body.get("change_note") or f"v{next_version} 정책 수정"),
            created_at=now,
            connection=conn,
        )
    return get_user_policy(policy_id, user)


def clone_user_policy(policy_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    """Duplicate an existing personal or corporate policy into a new personal draft policy."""
    source = get_user_policy(policy_id, user)
    return create_user_policy(
        {
            "title": f"{source['title']} (복제본)"[:150],
            "description": source["description"],
            "preset_ids": source["preset_ids"],
            "policy": source["policy"],
            "rules_v2": source["rules_v2"],
            "scope": "personal",
            "is_default": False,
            "enabled": True,
            "change_note": f"정책 '{source['title']}'(v{source['version']}) 복제",
        },
        user,
    )


def list_policy_versions(policy_id: str, user: Dict[str, str]) -> List[Dict[str, Any]]:
    pol = get_user_policy(policy_id, user)
    rows = execute_query(
        """
        SELECT version, editor_id, editor_name, scope, title, description,
               preset_ids_json, policy_json, policy_v2_json, change_note, created_at
          FROM toolbox_masking_policy_versions
         WHERE policy_id = ?
         ORDER BY version DESC
        """,
        (pol["id"],),
    )
    out: List[Dict[str, Any]] = []
    for r in rows:
        v2_list = json.loads(r["policy_v2_json"]) if isinstance(r["policy_v2_json"], str) and r["policy_v2_json"] else []
        out.append(
            {
                "version": int(r["version"]),
                "editor_id": r["editor_id"],
                "editor_name": r["editor_name"],
                "scope": r["scope"],
                "title": r["title"],
                "description": r["description"] or "",
                "preset_ids": json.loads(r["preset_ids_json"]) if isinstance(r["preset_ids_json"], str) else [],
                "policy": json.loads(r["policy_json"]) if isinstance(r["policy_json"], str) else r["policy_json"],
                "rules_v2": v2_list,
                "rule_count": len(v2_list),
                "change_note": r["change_note"] or "",
                "created_at": r["created_at"],
            }
        )
    return out


def compare_policy_versions(policy_id: str, from_ver: int, to_ver: int, user: Dict[str, str]) -> Dict[str, Any]:
    versions = {v["version"]: v for v in list_policy_versions(policy_id, user)}
    if from_ver not in versions or to_ver not in versions:
        raise HTTPException(status_code=404, detail="비교할 정책 버전을 찾을 수 없습니다.")
    v_from = versions[from_ver]
    v_to = versions[to_ver]
    r_from = [RuleSpecV2.from_dict(x) for x in v_from["rules_v2"]]
    r_to = [RuleSpecV2.from_dict(x) for x in v_to["rules_v2"]]
    preset_added = [p for p in v_to["preset_ids"] if p not in v_from["preset_ids"]]
    preset_removed = [p for p in v_from["preset_ids"] if p not in v_to["preset_ids"]]
    return {
        "policy_id": policy_id,
        "from_version": from_ver,
        "to_version": to_ver,
        "preset_added": preset_added,
        "preset_removed": preset_removed,
        "rule_diff": diff_policies(r_from, r_to),
    }


def restore_policy_version(
    policy_id: str,
    target_version: int,
    user: Dict[str, str],
    *,
    change_note: str = "",
    version_editor: Optional[Dict[str, str]] = None,
    expected_version: Optional[int] = None,
) -> Dict[str, Any]:
    versions = {v["version"]: v for v in list_policy_versions(policy_id, user)}
    if target_version not in versions:
        raise HTTPException(status_code=404, detail=f"복원할 버전(v{target_version})을 찾을 수 없습니다.")
    snap = versions[target_version]
    return update_user_policy(
        policy_id,
        {
            "title": snap["title"],
            "description": snap["description"],
            "preset_ids": snap["preset_ids"],
            "policy": snap["policy"],
            "rules_v2": snap["rules_v2"],
            "change_note": change_note or f"이전 버전 v{target_version} 복원",
        },
        user,
        version_editor=version_editor,
        expected_version=expected_version,
    )


def delete_user_policy(policy_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    ensure_masking_policy_schema()
    rows = execute_query("SELECT owner_id, scope FROM toolbox_masking_policies WHERE id = ?", (policy_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="보안 정책을 찾을 수 없습니다.")
    scope = rows[0].get("scope") or "personal"
    if scope in ("corporate_shared", "corporate_mandatory"):
        if user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="전사 공통 필수 정책은 관리자만 삭제할 수 있습니다.")
        execute_update("DELETE FROM toolbox_masking_policies WHERE id = ?", (policy_id,))
    else:
        if rows[0]["owner_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="본인이 소유한 보안 정책만 삭제할 수 있습니다.")
        execute_update(
            "DELETE FROM toolbox_masking_policies WHERE id = ? AND owner_id = ?",
            (policy_id, user["id"]),
        )
    execute_update("DELETE FROM toolbox_masking_policy_versions WHERE policy_id = ?", (policy_id,))
    return {"deleted": True, "id": policy_id}


# ---- Additive Composition & Shared PolicyResolver (Text Masking + Image Masking + Agent Bundle) ----

def _merge_v2_rule_layers(layers: Sequence[Sequence[RuleSpecV2]]) -> List[RuleSpecV2]:
    """Additively merge `RuleSpecV2` layers while protecting `mandatory=True` rules from being weakened."""
    merged_by_id: Dict[str, RuleSpecV2] = {}
    order: List[str] = []

    for rules in layers:
        for rule in rules:
            if rule.id not in merged_by_id:
                merged_by_id[rule.id] = RuleSpecV2.from_dict(rule.to_v2_dict())
                order.append(rule.id)
            else:
                prev = merged_by_id[rule.id]
                # A subsequent personal layer can NEVER overwrite or weaken a mandatory rule!
                if prev.mandatory:
                    continue
                if prev.type == rule.type and prev.type in ("keyword", "context", "label_value") and prev.category == rule.category:
                    combined = list(prev.values)
                    seen = set(combined)
                    for v in rule.values:
                        if v not in seen and len(combined) < 150:
                            combined.append(v)
                            seen.add(v)
                    updated = RuleSpecV2.from_dict(prev.to_v2_dict())
                    updated.values = combined
                    updated.mandatory = prev.mandatory or rule.mandatory
                    merged_by_id[rule.id] = updated
                else:
                    nxt = RuleSpecV2.from_dict(rule.to_v2_dict())
                    nxt.mandatory = prev.mandatory or rule.mandatory
                    merged_by_id[rule.id] = nxt

    return [merged_by_id[rid] for rid in order]


def resolve_effective_policy(
    user: Optional[Dict[str, str]],
    *,
    include_user_defaults: bool = True,
    preset_ids: Optional[Sequence[str]] = None,
    policy_ids: Optional[Sequence[str]] = None,
    inline_policy: Union[str, Dict[str, Any], Policy, None] = None,
    inline_rules_v2: Optional[Sequence[Dict[str, Any]]] = None,
    enable_default_pii: bool = True,
    disabled_optional_pii_ids: Optional[Sequence[str]] = None,
    sensitivity: int = 65,
) -> Dict[str, Any]:
    """Compose `corporate_mandatory` + `user_defaults` + `presets` + `saved_policies` + `inline` additively.

    Produces BOTH:
    - `policy` / `policy_dict` / `policy_json`: strictly valid frozen `contracts/policy.schema.json` v1.0 (`<= 50 rules`, `<= 64 KB`)
    - `policy_v2`: rich `PolicySpecV2` (`<= 200 rules`) for Shared Masking Core
    """
    ensure_masking_policy_schema()

    v2_layers: List[Sequence[RuleSpecV2]] = []
    sources: List[str] = ["builtin"]

    enable_text_llm = True
    enable_vision_llm = False
    padding_px = 4

    applied_presets: List[str] = []
    loaded_policy_ids: set[str] = set()

    def _collect_presets(pids: Sequence[str], *, force_mandatory: bool = False) -> None:
        for pid in validate_preset_ids(pids):
            if pid not in applied_presets:
                applied_presets.append(pid)
                p_rules = [RuleSpecV2.from_dict(r.to_v2_dict()) for r in PRESET_MAP[pid]["rules_v2"]]
                if force_mandatory:
                    for pr in p_rules:
                        pr.mandatory = True
                v2_layers.append(p_rules)
                sources.append(f"preset:{pid}@{PRESET_MAP[pid]['preset_version']}")

    # Layer 0) Corporate Mandatory Policies (always active when enabled=1; cannot be disabled by users)
    corp_rows = execute_query(
        "SELECT * FROM toolbox_masking_policies WHERE scope = 'corporate_mandatory' AND enabled = 1 ORDER BY updated_at ASC, id ASC"
    )
    for crow in corp_rows:
        csaved = _row_to_saved_policy(crow)
        loaded_policy_ids.add(csaved["id"])
        _collect_presets(csaved["preset_ids"], force_mandatory=True)
        c_rules = [RuleSpecV2.from_dict(r) for r in csaved["rules_v2"]]
        for cr in c_rules:
            cr.mandatory = True
        if c_rules:
            v2_layers.append(c_rules)
        sources.append(f"corporate_mandatory:{csaved['id']}@v{csaved['version']}")

    # Layer 1) User's enabled personal default policies
    if include_user_defaults and user and user.get("id"):
        default_rows = execute_query(
            """
            SELECT * FROM toolbox_masking_policies
             WHERE owner_id = ? AND is_default = 1 AND enabled = 1
               AND (scope IS NULL OR scope NOT IN ('corporate_shared', 'corporate_mandatory'))
             ORDER BY updated_at ASC
            """,
            (user["id"],),
        )
        for row in default_rows:
            saved = _row_to_saved_policy(row)
            loaded_policy_ids.add(saved["id"])
            _collect_presets(saved["preset_ids"])
            p_obj = parse_and_validate_policy(saved["policy"])
            s_v2 = [RuleSpecV2.from_dict(r) for r in saved["rules_v2"]]
            if s_v2:
                v2_layers.append(s_v2)
            enable_text_llm = p_obj.enable_text_llm
            enable_vision_llm = p_obj.enable_vision_llm
            padding_px = p_obj.padding_px
            sources.append(f"user_default:{saved['id']}@v{saved['version']}")

    # Layer 2) Explicitly requested presets
    if preset_ids:
        _collect_presets(preset_ids)

    # Layer 3) Explicitly requested saved personal policies (strict ownership verification)
    if policy_ids:
        if not user or not user.get("id"):
            raise HTTPException(status_code=401, detail="저장된 개인 정책을 불러오려면 로그인이 필요합니다.")
        for raw_pid in policy_ids:
            pid = str(raw_pid or "").strip()
            if not pid or pid in loaded_policy_ids:
                continue
            saved = get_user_policy(pid, user)
            if not saved["enabled"] and saved["scope"] != "corporate_mandatory":
                continue
            loaded_policy_ids.add(pid)
            _collect_presets(saved["preset_ids"])
            p_obj = parse_and_validate_policy(saved["policy"])
            s_v2 = [RuleSpecV2.from_dict(r) for r in saved["rules_v2"]]
            if s_v2:
                v2_layers.append(s_v2)
            enable_text_llm = p_obj.enable_text_llm
            enable_vision_llm = p_obj.enable_vision_llm
            padding_px = p_obj.padding_px
            sources.append(f"saved:{saved['id']}@v{saved['version']}")

    # Layer 4) Request-scoped inline policy override
    if inline_policy is not None:
        raw_inline_dict: Optional[Dict[str, Any]] = inline_policy if isinstance(inline_policy, dict) else None
        inline_obj = parse_and_validate_policy(inline_policy)
        if inline_obj.rules:
            v2_layers.append([RuleSpecV2.from_dict(r.model_dump()) for r in inline_obj.rules])
        if raw_inline_dict is not None:
            if "enable_text_llm" in raw_inline_dict:
                enable_text_llm = inline_obj.enable_text_llm
            if "enable_vision_llm" in raw_inline_dict:
                enable_vision_llm = inline_obj.enable_vision_llm
            if "padding_px" in raw_inline_dict:
                padding_px = inline_obj.padding_px
        else:
            enable_text_llm = inline_obj.enable_text_llm
            enable_vision_llm = inline_obj.enable_vision_llm
            padding_px = inline_obj.padding_px
        sources.append("inline")

    if inline_rules_v2:
        v2_layers.append(parse_and_validate_rules_v2(inline_rules_v2))
        if "inline" not in sources:
            sources.append("inline_v2")

    merged_v2_rules = _merge_v2_rule_layers(v2_layers)
    if len(merged_v2_rules) > 200:
        raise HTTPException(
            status_code=422,
            detail=f"조합된 정책 규칙 수({len(merged_v2_rules)}개)가 확장 스키마 상한(200개)을 초과했습니다.",
        )

    # Filter out any attempt to disable mandatory PII IDs
    safe_disabled_pii = sorted(set(disabled_optional_pii_ids or []) - MANDATORY_PII_RULE_IDS)
    source_versions = json.dumps(sources, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    policy_version_tag = "v2-" + hashlib.sha256(source_versions).hexdigest()[:32]

    policy_v2 = PolicySpecV2(
        version="2.0",
        policy_version=policy_version_tag,
        enable_default_pii=bool(enable_default_pii),
        disabled_optional_pii_ids=safe_disabled_pii,
        enable_text_llm=enable_text_llm,
        enable_vision_llm=enable_vision_llm,
        padding_px=padding_px,
        sensitivity=max(0, min(100, int(sensitivity))),
        rules=merged_v2_rules,
    )

    try:
        compiled_v1_dict = compile_policy_v2_to_v1_dict(policy_v2, allow_compaction=True)
    except ValueError:
        raise HTTPException(422, "정책을 v1 규칙 한도 안에서 안전하게 변환할 수 없습니다.") from None
    effective_v1 = parse_and_validate_policy(compiled_v1_dict)
    policy_dict = effective_v1.model_dump()
    policy_json = json.dumps(policy_dict, ensure_ascii=False, separators=(",", ":"))
    if len(policy_json.encode("utf-8")) > MAX_POLICY_JSON_BYTES:
        raise HTTPException(status_code=413, detail="조합된 정책 JSON이 허용 한도(64KB)를 초과했습니다.")

    conflicts = detect_policy_conflicts(merged_v2_rules)
    return {
        "policy": effective_v1,
        "policy_v2": policy_v2,
        "policy_dict": policy_dict,
        "policy_v2_dict": {
            "version": "2.0",
            "policy_version": policy_v2.policy_version,
            "enable_default_pii": policy_v2.enable_default_pii,
            "disabled_optional_pii_ids": policy_v2.disabled_optional_pii_ids,
            "enable_text_llm": policy_v2.enable_text_llm,
            "enable_vision_llm": policy_v2.enable_vision_llm,
            "padding_px": policy_v2.padding_px,
            "sensitivity": policy_v2.sensitivity,
            "rules": [r.to_v2_dict() for r in merged_v2_rules],
        },
        "policy_json": policy_json,
        "sources": sources,
        "conflicts": conflicts,
        "builtin_rule_count": len(BUILTINS),
        "default_pii_rule_count": len(DEFAULT_PII_CATALOG),
        "custom_rule_count": len(effective_v1.rules),
        "v2_rule_count": len(merged_v2_rules),
    }


def export_approved_policy_bundle(
    user: Dict[str, str],
    *,
    include_user_defaults: bool = True,
    preset_ids: Optional[Sequence[str]] = None,
    policy_ids: Optional[Sequence[str]] = None,
    default_operator: str = "category_label",
    category_operators: Optional[Dict[str, str]] = None,
    ttl_hours: int = 24,
) -> Dict[str, Any]:
    resolved = resolve_effective_policy(
        user,
        include_user_defaults=include_user_defaults,
        preset_ids=preset_ids,
        policy_ids=policy_ids,
    )
    op_cfg = OperatorSettings.from_legacy_mask_style(
        operator=default_operator,
        category_operators=category_operators,
    )
    from services.masking_core.bundle_keys import signing_key

    try:
        key = signing_key()
    except (ValueError, ImportError):
        raise HTTPException(503, "승인 정책 번들 서명 설정이 준비되지 않았습니다.") from None
    return build_policy_bundle(
        resolved["policy_v2"],
        private_key=key,
        issuer=os.getenv("MASKING_BUNDLE_ISSUER", "toolbox"),
        subject=user["id"],
        bundle_id=f"bnd-{uuid.uuid4().hex[:12]}",
        sources=resolved["sources"],
        operator_settings=op_cfg,
        ttl_hours=ttl_hours,
    )


def list_resolved_policy_options(user: Dict[str, str]) -> List[Dict[str, Any]]:
    """Return `{id, name, value, source, group, rule_count}` options conforming 100% to frozen `policy.schema.json` v1.0."""
    ensure_masking_policy_schema()
    options: List[Dict[str, Any]] = []

    base_resolved = resolve_effective_policy(user, include_user_defaults=True)
    options.append(
        {
            "id": "policy.default",
            "name": "기본 보안 정책 (6대 영역 PII/인증정보 + 내 기본 정책)",
            "source": "default",
            "group": "default",
            "rule_count": base_resolved["custom_rule_count"],
            "value": base_resolved["policy_dict"],
        }
    )

    for corp in list_corporate_policies():
        if not corp["enabled"]:
            continue
        resolved = resolve_effective_policy(user, include_user_defaults=False, policy_ids=[corp["id"]])
        options.append(
            {
                "id": corp["id"],
                "name": f"[전사 필수] {corp['title']} (v{corp['version']})",
                "source": "corporate_mandatory",
                "group": "corporate_mandatory",
                "rule_count": resolved["custom_rule_count"],
                "value": resolved["policy_dict"],
            }
        )

    for saved in list_user_policies(user) + list_shared_policies(user):
        if not saved["enabled"]:
            continue
        resolved = resolve_effective_policy(
            user,
            include_user_defaults=False,
            policy_ids=[saved["id"]],
        )
        default_tag = " [기본]" if saved["is_default"] else ""
        is_shared = saved["scope"] == "corporate_shared"
        scope_label = "전사 공유" if is_shared else "내 정책"
        option_scope = "corporate_shared" if is_shared else "personal"
        options.append(
            {
                "id": saved["id"],
                "name": f"[{scope_label}] {saved['title']} (v{saved['version']}){default_tag}",
                "source": option_scope,
                "group": option_scope,
                "rule_count": resolved["custom_rule_count"],
                "value": resolved["policy_dict"],
            }
        )

    for preset in HYDRATED_PRESETS:
        resolved = resolve_effective_policy(
            user,
            include_user_defaults=False,
            preset_ids=[preset["id"]],
        )
        prefix = "반도체" if preset["group"] == "semiconductor" else "업무"
        options.append(
            {
                "id": preset["id"],
                "name": f"[{prefix} 프리셋] {preset['title']}",
                "source": "preset",
                "group": preset["group"],
                "rule_count": resolved["custom_rule_count"],
                "value": resolved["policy_dict"],
            }
        )

    semi_ids = [p["id"] for p in HYDRATED_PRESETS if p["group"] == "semiconductor"]
    combined = resolve_effective_policy(
        user,
        include_user_defaults=True,
        preset_ids=semi_ids,
    )
    options.append(
        {
            "id": "preset.semi-all-bundle",
            "name": "[통합 프리셋] 반도체 가상 보안 정책 전체 + 내 기본 정책",
            "source": "bundle",
            "group": "semiconductor",
            "rule_count": combined["custom_rule_count"],
            "value": combined["policy_dict"],
        }
    )
    return options


def resolve_policy_json_for_upstream(
    user: Optional[Dict[str, str]],
    *,
    policy_json_str: Optional[str] = None,
    preset_ids: Optional[Sequence[str]] = None,
    policy_ids: Optional[Sequence[str]] = None,
    include_user_defaults: bool = False,
) -> str:
    """Adapter for Image Masking (`api/image_masking.py`) producing frozen v1.0 `Policy` JSON (`<= 50 rules`, `<= 64 KB`)."""
    inline_arg: Optional[Union[str, Dict[str, Any]]] = None
    if policy_json_str is not None and policy_json_str.strip():
        try:
            parsed_raw = json.loads(policy_json_str)
        except json.JSONDecodeError:
            raise HTTPException(status_code=422, detail="정책 JSON 구문이 올바르지 않습니다.") from None
        if not isinstance(parsed_raw, dict):
            raise HTTPException(status_code=422, detail="정책 JSON 최상위는 객체(object)여야 합니다.")
        inline_arg = parsed_raw

    resolved = resolve_effective_policy(
        user,
        include_user_defaults=include_user_defaults,
        preset_ids=preset_ids,
        policy_ids=policy_ids,
        inline_policy=inline_arg,
    )
    if any(rule.mandatory for rule in resolved["policy_v2"].rules):
        raise HTTPException(422, "필수 정책은 v2 파이프라인으로 전달해야 합니다.")
    return resolved["policy_json"]


class PolicyResolver:
    """Injectable policy resolver interface shared by Image Masking & Text Masking."""

    def resolve_full(self, user, **options):
        return resolve_effective_policy(user, **options)

    def resolve(
        self,
        user: Optional[Dict[str, str]],
        *,
        include_user_defaults: bool = True,
        preset_ids: Optional[Sequence[str]] = None,
        policy_ids: Optional[Sequence[str]] = None,
        inline_policy: Union[str, Dict[str, Any], Policy, None] = None,
    ) -> Policy:
        return resolve_effective_policy(
            user,
            include_user_defaults=include_user_defaults,
            preset_ids=preset_ids,
            policy_ids=policy_ids,
            inline_policy=inline_policy,
        )["policy"]

    def resolve_wire_json(
        self,
        user: Optional[Dict[str, str]],
        *,
        policy_json_str: Optional[str] = None,
        preset_ids: Optional[Sequence[str]] = None,
        policy_ids: Optional[Sequence[str]] = None,
        include_user_defaults: bool = False,
    ) -> str:
        return resolve_policy_json_for_upstream(
            user,
            policy_json_str=policy_json_str,
            preset_ids=preset_ids,
            policy_ids=policy_ids,
            include_user_defaults=include_user_defaults,
        )
