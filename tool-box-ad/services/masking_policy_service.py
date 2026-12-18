"""Shared Security Policy Service: Validation, Versioned Synthetic Presets, Per-User CRUD & Additive Composition.

Used jointly by:
- AI Text Masking (`/api/text-masking`, directly in ToolBox Backend)
- AI Image Masking (`/api/image-masking`, producing frozen `contracts/policy.schema.json` v1.0 JSON for LiteIDP)

Security invariants:
1. Frozen wire contract (`Policy` v1.0, `extra='forbid'`, max 50 custom rules, `<= 64 KB`).
2. Strictly synthetic semiconductor taxonomy presets only — zero real corporate secrets or internal rules.
3. Strict per-user tenant isolation: users can ONLY list, read, update, or delete their own saved policies.
4. Zero raw user input text, OCR text, or masked outputs accepted or stored.
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from fastapi import HTTPException
from pydantic import ValidationError

from core.db import execute_insert, execute_query, execute_update, utc_now_iso
from core.config import get_sqlite_path
from core.stats import record_complete
from models.masking_policy import Policy, Rule
from services.masking_rules import BUILTINS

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

_schema_lock = threading.Lock()
_initialized_db_paths: set[str] = set()


def reset_dev_schema_cache() -> None:
    """Clear per-DB schema cache (useful in isolated pytest fixtures)."""
    with _schema_lock:
        _initialized_db_paths.clear()


def ensure_masking_policy_schema() -> None:
    """Idempotently initialize SQLite tables & `text-masking` registry entry in local DEV HARNESS mode.

    In production (`TOOLBOX_ENV=production`), schema creation is governed exclusively by
    MySQL migrations (`20261219_add_text_masking_tool.sql`, `20261219_add_masking_policies.sql`).
    """
    if os.environ.get("TOOLBOX_ENV", "development").lower() == "production":
        return
    db_key = str(get_sqlite_path())
    if db_key in _initialized_db_paths:
        return
    with _schema_lock:
        if db_key in _initialized_db_paths:
            return
        execute_update(
            """
            CREATE TABLE IF NOT EXISTS toolbox_masking_policies (
              id TEXT PRIMARY KEY,
              owner_id TEXT NOT NULL,
              owner_name TEXT NOT NULL,
              owner_dept TEXT NOT NULL DEFAULT '',
              title TEXT NOT NULL,
              description TEXT NULL,
              preset_ids_json TEXT NOT NULL DEFAULT '[]',
              policy_json TEXT NOT NULL,
              is_default INTEGER NOT NULL DEFAULT 0,
              version INTEGER NOT NULL DEFAULT 1,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            )
            """
        )
        execute_update(
            "CREATE INDEX IF NOT EXISTS idx_masking_policies_owner ON toolbox_masking_policies(owner_id)"
        )
        now = utc_now_iso()
        execute_update(
            """
            INSERT OR IGNORE INTO tool_registry (
              tool_id, name, description, category, icon, route_path,
              status, sort_order, has_run_action, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'active', 190, 1, ?, ?)
            """,
            (
                "text-masking",
                "AI Text Masking",
                "Regex·Keyword·Context·Semantic 하이브리드 보안 정책 기반 개인정보 및 기술정보 텍스트 마스킹·검토 도구",
                "security",
                "🔏",
                "/tools/text-masking",
                now,
                now,
            ),
        )
        _initialized_db_paths.add(db_key)


# ---- Versioned Synthetic Semiconductor Taxonomy Presets (Public-Safe Examples Only) ----

SYNTHETIC_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "preset.semi-project-equip",
        "preset_version": "1.0.0",
        "domain": "project_equipment",
        "title": "반도체 가상 프로젝트·장비 식별자 (Synthetic)",
        "description": "가상의 프로젝트 코드명, LOT/Wafer/장비 식별 번호 및 라인 태그를 탐지하는 예시 프리셋입니다.",
        "synthetic_notice": "공개 저장소용 가상 예시 규칙입니다. 사내 이식 시 보안 승인된 실제 분류 사전으로 교체하세요.",
        "rules": [
            Rule(
                id="semi.project.code",
                type="keyword",
                category="project_id",
                values=["PROJECT-ALPHA", "PROJECT-TITAN", "PRJ-N2X-DEMO", "CODENAME-AURORA"],
            ),
            Rule(
                id="semi.project.lot_equip_id",
                type="regex",
                category="equipment_id",
                pattern=r"\b(?:PRJ|LOT|WFR|EQP|CHM)-[A-Z0-9]{2,8}(?:-[A-Z0-9]{1,8})+\b",
            ),
            Rule(
                id="semi.equipment.context",
                type="context",
                category="equipment_id",
                values=["Tool-ID:", "Chamber-ID:", "장비식별자:", "설비코드:"],
            ),
        ],
    },
    {
        "id": "preset.semi-process-recipe",
        "preset_version": "1.0.0",
        "domain": "process_parameter",
        "title": "반도체 가상 공정 조건·레시피 (Synthetic)",
        "description": "가상의 챔버 온도·압력·가스 유량·이온주입 조건 및 레시피 라인을 탐지하는 예시 프리셋입니다.",
        "synthetic_notice": "공개 저장소용 가상 예시 규칙입니다.",
        "rules": [
            Rule(
                id="semi.process.recipe_line",
                type="context",
                category="process_parameter",
                values=["Recipe:", "공정조건:", "Chamber Temp:", "RF Power:", "Dose/Energy:", "Gas Flow:"],
            ),
            Rule(
                id="semi.process.recipe_code",
                type="regex",
                category="process_parameter",
                pattern=r"\bRCP-[A-Z0-9]{2,8}-[0-9]{2,4}[A-Z]?\b",
            ),
            Rule(
                id="semi.process.semantic",
                type="semantic",
                category="process_parameter",
                instruction=(
                    "Select nonpublic semiconductor fabrication process conditions such as specific recipe setpoints, "
                    "chamber temperatures, pressures, gas flow rates (sccm), RF power, or implant dose/energy values; "
                    "do not select generic textbook definitions of fabrication concepts."
                ),
                positive_examples=[
                    "Anneal step setpoint: 940C, N2 1200 sccm, 35 Torr for 45 sec.",
                    "EUV etch chamber bias 420W with CF4/O2 85/15 sccm.",
                ],
                negative_examples=[
                    "Rapid thermal annealing is widely used in semiconductor manufacturing.",
                    "Gas flow is typically measured in sccm units.",
                ],
            ),
        ],
    },
    {
        "id": "preset.semi-yield-defect",
        "preset_version": "1.0.0",
        "domain": "yield_defect",
        "title": "반도체 가상 수율·불량 분석 (Synthetic)",
        "description": "가상의 수율(Yield), 불량 밀도(D0), 불량률 및 FA 케이스 식별자를 탐지하는 예시 프리셋입니다.",
        "synthetic_notice": "공개 저장소용 가상 예시 규칙입니다.",
        "rules": [
            Rule(
                id="semi.yield.context",
                type="context",
                category="yield_metric",
                values=["Prime Yield:", "Sort Yield:", "수율:", "불량률:", "Defect Density:", "D0:", "Kill Ratio:"],
            ),
            Rule(
                id="semi.defect.case_code",
                type="keyword",
                category="defect_analysis",
                values=["DEF-BRIDGE-04", "DEF-VOID-EUV-99", "FA-CASE-2026-DEMO"],
            ),
            Rule(
                id="semi.defect.case_regex",
                type="regex",
                category="defect_analysis",
                pattern=r"\b(?:FA-CASE|DEF-SIG)-[A-Z0-9-]{4,20}\b",
            ),
            Rule(
                id="semi.yield.semantic",
                type="semantic",
                category="yield_metric",
                instruction=(
                    "Select nonpublic manufacturing performance figures including wafer/lot yield percentages, "
                    "scrap rates, excursion rates, defect density values, and root-cause failure metrics tied to "
                    "a product or lot; do not select general definitions of yield."
                ),
                positive_examples=[
                    "Sample product yield: 87.4% (edge particle excursion +3.1%).",
                    "Lot B42 wafer sort yield recovered from 78.2% to 91.0% after chamber clean.",
                ],
                negative_examples=[
                    "Yield is a manufacturing metric measuring good dies per wafer.",
                    "Defect analysis helps improve overall factory productivity.",
                ],
            ),
        ],
    },
    {
        "id": "preset.semi-roadmap-customer",
        "preset_version": "1.0.0",
        "domain": "roadmap_customer",
        "title": "반도체 가상 제품 로드맵·고객사 정보 (Synthetic)",
        "description": "가상의 미공개 테이프아웃/양산 일정 및 고객사 코드·커스텀 SKU 정보를 탐지하는 예시 프리셋입니다.",
        "synthetic_notice": "공개 저장소용 가상 예시 규칙입니다.",
        "rules": [
            Rule(
                id="semi.roadmap.context",
                type="context",
                category="product_roadmap",
                values=["Tape-out:", "Risk Production:", "MP Schedule:", "양산일정:", "로드맵:"],
            ),
            Rule(
                id="semi.customer.keyword",
                type="keyword",
                category="customer_data",
                values=["CUST-ACME-SEMI", "CUST-ORION-LABS", "NDA-PARTNER-01"],
            ),
            Rule(
                id="semi.customer.sku_regex",
                type="regex",
                category="customer_data",
                pattern=r"\b(?:CUST|NDA|SKU)-[A-Z0-9]{2,10}-[A-Z0-9]{2,10}\b",
            ),
            Rule(
                id="semi.roadmap.semantic",
                type="semantic",
                category="product_roadmap",
                instruction=(
                    "Select unreleased product roadmap milestones, tape-out schedules, risk/mass production target "
                    "quarters, and customer-specific qualification schedules or custom SKU specifications; "
                    "do not select general historical semiconductor industry statements."
                ),
                positive_examples=[
                    "Next-gen synthetic node N14X-DEMO targets risk production in 2027-Q4 for custom AI accelerator.",
                    "Customer qualification sample delivery scheduled for 2027-05-15.",
                ],
                negative_examples=[
                    "Moore's law has guided semiconductor scaling for decades.",
                    "Semiconductor development includes design, tape-out, and mass production phases.",
                ],
            ),
        ],
    },
]

PRESET_MAP: Dict[str, Dict[str, Any]] = {p["id"]: p for p in SYNTHETIC_PRESETS}


def get_policy_catalog() -> Dict[str, Any]:
    """Return built-in rules (always active) and versioned synthetic presets."""
    return {
        "schema_version": "1.0",
        "max_rules": 50,
        "builtins": [r.model_dump() for r in BUILTINS],
        "presets": [
            {
                "id": p["id"],
                "preset_version": p["preset_version"],
                "domain": p["domain"],
                "title": p["title"],
                "description": p["description"],
                "synthetic_notice": p["synthetic_notice"],
                "rule_count": len(p["rules"]),
                "rules": [r.model_dump() for r in p["rules"]],
            }
            for p in SYNTHETIC_PRESETS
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
    """Validate a policy object or JSON string strictly against frozen `contracts/policy.schema.json`."""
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


# ---- Per-User Saved Policy CRUD (Strict Ownership Checks) ----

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
    return {
        "id": row["id"],
        "owner_id": row["owner_id"],
        "owner_name": row["owner_name"],
        "owner_dept": row["owner_dept"],
        "title": row["title"],
        "description": row["description"] or "",
        "preset_ids": preset_ids,
        "policy": policy_dict,
        "rule_count": len(policy_dict.get("rules", [])),
        "is_default": bool(row["is_default"]),
        "version": int(row["version"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_user_policies(user: Dict[str, str]) -> List[Dict[str, Any]]:
    ensure_masking_policy_schema()
    rows = execute_query(
        """
        SELECT * FROM toolbox_masking_policies
        WHERE owner_id = ?
        ORDER BY is_default DESC, updated_at DESC
        """,
        (user["id"],),
    )
    return [_row_to_saved_policy(r) for r in rows]


def get_user_policy(policy_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    ensure_masking_policy_schema()
    rows = execute_query("SELECT * FROM toolbox_masking_policies WHERE id = ?", (policy_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="요청한 보안 정책을 찾을 수 없습니다.")
    row = rows[0]
    if row["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="본인이 소유한 보안 정책만 조회할 수 있습니다.")
    return _row_to_saved_policy(row)


def create_user_policy(raw_body: Dict[str, Any], user: Dict[str, str]) -> Dict[str, Any]:
    ensure_masking_policy_schema()
    _reject_forbidden_content_keys(raw_body)

    title = str(raw_body.get("title") or "").strip()
    if not title or len(title) > 150:
        raise HTTPException(status_code=400, detail="정책 제목은 1~150자 이내로 입력해 주세요.")
    description = str(raw_body.get("description") or "").strip()[:2000]
    preset_ids = validate_preset_ids(raw_body.get("preset_ids") or [])
    validated_policy = parse_and_validate_policy(raw_body.get("policy") or {})
    is_default = 1 if bool(raw_body.get("is_default", False)) else 0

    # Verify that combining selected presets + custom rules stays within the 50-rule schema budget
    _verify_composed_budget(preset_ids, validated_policy)

    existing = execute_query(
        "SELECT COUNT(*) AS cnt FROM toolbox_masking_policies WHERE owner_id = ?",
        (user["id"],),
    )
    if existing and int(existing[0]["cnt"]) >= MAX_POLICIES_PER_USER:
        raise HTTPException(status_code=400, detail=f"개인 보안 정책은 최대 {MAX_POLICIES_PER_USER}개까지 저장할 수 있습니다.")

    policy_id = f"pol-{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    policy_json_str = json.dumps(validated_policy.model_dump(), ensure_ascii=False)
    preset_ids_str = json.dumps(preset_ids, ensure_ascii=False)

    execute_insert(
        """
        INSERT INTO toolbox_masking_policies (
          id, owner_id, owner_name, owner_dept, title, description,
          preset_ids_json, policy_json, is_default, version, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            policy_id,
            user["id"],
            user.get("name", user["id"]),
            user.get("dept", ""),
            title,
            description,
            preset_ids_str,
            policy_json_str,
            is_default,
            now,
            now,
        ),
    )
    record_complete(user, "text-masking")
    return get_user_policy(policy_id, user)


def update_user_policy(policy_id: str, raw_body: Dict[str, Any], user: Dict[str, str]) -> Dict[str, Any]:
    ensure_masking_policy_schema()
    _reject_forbidden_content_keys(raw_body)

    rows = execute_query("SELECT * FROM toolbox_masking_policies WHERE id = ?", (policy_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="보안 정책을 찾을 수 없습니다.")
    row = rows[0]
    if row["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="본인이 소유한 보안 정책만 수정할 수 있습니다.")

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
    validated_policy = (
        parse_and_validate_policy(raw_body["policy"])
        if "policy" in raw_body and raw_body["policy"] is not None
        else parse_and_validate_policy(current["policy"])
    )
    is_default = (
        (1 if bool(raw_body["is_default"]) else 0)
        if "is_default" in raw_body and raw_body["is_default"] is not None
        else (1 if current["is_default"] else 0)
    )

    _verify_composed_budget(preset_ids, validated_policy)

    next_version = int(row["version"]) + 1
    now = utc_now_iso()
    execute_update(
        """
        UPDATE toolbox_masking_policies
           SET title = ?, description = ?, preset_ids_json = ?, policy_json = ?,
               is_default = ?, version = ?, updated_at = ?
         WHERE id = ? AND owner_id = ?
        """,
        (
            title,
            description,
            json.dumps(preset_ids, ensure_ascii=False),
            json.dumps(validated_policy.model_dump(), ensure_ascii=False),
            is_default,
            next_version,
            now,
            policy_id,
            user["id"],
        ),
    )
    return get_user_policy(policy_id, user)


def delete_user_policy(policy_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    ensure_masking_policy_schema()
    rows = execute_query("SELECT owner_id FROM toolbox_masking_policies WHERE id = ?", (policy_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="보안 정책을 찾을 수 없습니다.")
    if rows[0]["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="본인이 소유한 보안 정책만 삭제할 수 있습니다.")
    execute_update(
        "DELETE FROM toolbox_masking_policies WHERE id = ? AND owner_id = ?",
        (policy_id, user["id"]),
    )
    return {"deleted": True, "id": policy_id}


# ---- Additive Composition & Shared PolicyResolver (Text Masking + Image Masking) ----

def _merge_rule_list(layers: Sequence[Sequence[Rule]]) -> List[Rule]:
    """Additively merge rules across ordered policy layers while preserving deterministic order."""
    merged_by_id: Dict[str, Rule] = {}
    order: List[str] = []
    for rules in layers:
        for rule in rules:
            if rule.id not in merged_by_id:
                merged_by_id[rule.id] = rule
                order.append(rule.id)
            else:
                prev = merged_by_id[rule.id]
                if prev.type == rule.type and prev.type in ("keyword", "context") and prev.category == rule.category:
                    combined_vals: List[str] = list(prev.values)
                    seen_vals = set(combined_vals)
                    for v in rule.values:
                        if v not in seen_vals and len(combined_vals) < 100:
                            combined_vals.append(v)
                            seen_vals.add(v)
                    merged_by_id[rule.id] = Rule(
                        id=rule.id,
                        type=rule.type,
                        category=rule.category,
                        values=combined_vals,
                    )
                else:
                    merged_by_id[rule.id] = rule
    return [merged_by_id[rid] for rid in order]


def _verify_composed_budget(preset_ids: Sequence[str], custom_policy: Policy) -> Policy:
    layers: List[Sequence[Rule]] = [PRESET_MAP[pid]["rules"] for pid in preset_ids]
    layers.append(custom_policy.rules)
    merged_rules = _merge_rule_list(layers)
    if len(merged_rules) > 50:
        raise HTTPException(
            status_code=422,
            detail=f"조합된 사용자 규칙 수({len(merged_rules)}개)가 스키마 상한(50개)을 초과했습니다.",
        )
    return Policy(
        version="1.0",
        rules=merged_rules,
        enable_text_llm=custom_policy.enable_text_llm,
        enable_vision_llm=custom_policy.enable_vision_llm,
        padding_px=custom_policy.padding_px,
    )


def resolve_effective_policy(
    user: Optional[Dict[str, str]],
    *,
    include_user_defaults: bool = True,
    preset_ids: Optional[Sequence[str]] = None,
    policy_ids: Optional[Sequence[str]] = None,
    inline_policy: Union[str, Dict[str, Any], Policy, None] = None,
) -> Dict[str, Any]:
    """Compose `default` + `presets` + `personal saved policies` + `inline request policy` additively.

    Returns a dictionary containing:
    - `policy`: validated `Policy` model instance (v1.0 frozen contract)
    - `policy_dict`: plain dict conforming to `contracts/policy.schema.json`
    - `policy_json`: compact JSON string (`<= 64 KB`) ready for LiteIDP Image Masking `Form(policy=...)`
    - `sources`: ordered list of contributing layers (`builtin`, `user_default:*`, `preset:*`, `saved:*`, `inline`)
    """
    ensure_masking_policy_schema()

    rule_layers: List[Sequence[Rule]] = []
    sources: List[str] = ["builtin"]

    enable_text_llm: bool = True
    enable_vision_llm: bool = False
    padding_px: int = 4

    applied_presets: List[str] = []

    def _collect_presets(pids: Sequence[str]) -> None:
        for pid in validate_preset_ids(pids):
            if pid not in applied_presets:
                applied_presets.append(pid)
                rule_layers.append(PRESET_MAP[pid]["rules"])
                sources.append(f"preset:{pid}@{PRESET_MAP[pid]['preset_version']}")

    # 1) User personal default policies (additive)
    loaded_policy_ids: set[str] = set()
    if include_user_defaults and user and user.get("id"):
        default_rows = execute_query(
            """
            SELECT * FROM toolbox_masking_policies
            WHERE owner_id = ? AND is_default = 1
            ORDER BY updated_at ASC
            """,
            (user["id"],),
        )
        for row in default_rows:
            saved = _row_to_saved_policy(row)
            loaded_policy_ids.add(saved["id"])
            _collect_presets(saved["preset_ids"])
            p_obj = parse_and_validate_policy(saved["policy"])
            if p_obj.rules:
                rule_layers.append(p_obj.rules)
            enable_text_llm = p_obj.enable_text_llm
            enable_vision_llm = p_obj.enable_vision_llm
            padding_px = p_obj.padding_px
            sources.append(f"user_default:{saved['id']}@v{saved['version']}")

    # 2) Explicitly requested presets
    if preset_ids:
        _collect_presets(preset_ids)

    # 3) Explicitly requested saved personal policies (strict ownership verification)
    if policy_ids:
        if not user or not user.get("id"):
            raise HTTPException(status_code=401, detail="저장된 개인 정책을 불러오려면 로그인이 필요합니다.")
        for raw_pid in policy_ids:
            pid = str(raw_pid or "").strip()
            if not pid or pid in loaded_policy_ids:
                continue
            saved = get_user_policy(pid, user)
            loaded_policy_ids.add(pid)
            _collect_presets(saved["preset_ids"])
            p_obj = parse_and_validate_policy(saved["policy"])
            if p_obj.rules:
                rule_layers.append(p_obj.rules)
            enable_text_llm = p_obj.enable_text_llm
            enable_vision_llm = p_obj.enable_vision_llm
            padding_px = p_obj.padding_px
            sources.append(f"saved:{saved['id']}@v{saved['version']}")

    # 4) Request-scoped inline policy override (additive rules + explicit scalar settings)
    if inline_policy is not None:
        raw_inline_dict: Optional[Dict[str, Any]] = inline_policy if isinstance(inline_policy, dict) else None
        inline_obj = parse_and_validate_policy(inline_policy)
        if inline_obj.rules:
            rule_layers.append(inline_obj.rules)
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

    merged_rules = _merge_rule_list(rule_layers)
    if len(merged_rules) > 50:
        raise HTTPException(
            status_code=422,
            detail=f"조합된 정책 규칙 수({len(merged_rules)}개)가 스키마 상한(50개)을 초과했습니다.",
        )

    effective = parse_and_validate_policy(
        Policy(
            version="1.0",
            rules=merged_rules,
            enable_text_llm=enable_text_llm,
            enable_vision_llm=enable_vision_llm,
            padding_px=padding_px,
        )
    )
    policy_dict = effective.model_dump()
    policy_json = json.dumps(policy_dict, ensure_ascii=False, separators=(",", ":"))
    if len(policy_json.encode("utf-8")) > MAX_POLICY_JSON_BYTES:
        raise HTTPException(status_code=413, detail="조합된 정책 JSON이 허용 한도(64KB)를 초과했습니다.")

    return {
        "policy": effective,
        "policy_dict": policy_dict,
        "policy_json": policy_json,
        "sources": sources,
        "builtin_rule_count": len(BUILTINS),
        "custom_rule_count": len(effective.rules),
    }


def list_resolved_policy_options(user: Dict[str, str]) -> List[Dict[str, Any]]:
    """Return `{id, name, value, source, rule_count}` options for shared UI consumers (e.g., ImageMasking & TextMasking).

    Every entry's `value` is a fully composed, schema-validated `Policy` dict (`contracts/policy.schema.json` v1.0).
    """
    ensure_masking_policy_schema()
    options: List[Dict[str, Any]] = []

    # 1) Base default option (builtins + user's is_default saved policies if any)
    base_resolved = resolve_effective_policy(user, include_user_defaults=True)
    options.append(
        {
            "id": "policy.default",
            "name": "기본 보안 정책 (내장 PII/자격증명 + 내 기본 정책)",
            "source": "default",
            "rule_count": base_resolved["custom_rule_count"],
            "value": base_resolved["policy_dict"],
        }
    )

    # 2) User's saved personal policies (each resolved with its linked presets)
    for saved in list_user_policies(user):
        resolved = resolve_effective_policy(
            user,
            include_user_defaults=False,
            policy_ids=[saved["id"]],
        )
        default_tag = " [기본]" if saved["is_default"] else ""
        options.append(
            {
                "id": saved["id"],
                "name": f"[내 정책] {saved['title']} (v{saved['version']}){default_tag}",
                "source": "personal",
                "rule_count": resolved["custom_rule_count"],
                "value": resolved["policy_dict"],
            }
        )

    # 3) Versioned synthetic semiconductor presets
    for preset in SYNTHETIC_PRESETS:
        resolved = resolve_effective_policy(
            user,
            include_user_defaults=False,
            preset_ids=[preset["id"]],
        )
        options.append(
            {
                "id": preset["id"],
                "name": f"[프리셋] {preset['title']}",
                "source": "preset",
                "rule_count": resolved["custom_rule_count"],
                "value": resolved["policy_dict"],
            }
        )

    # 4) Combined synthetic semiconductor suite option
    all_preset_ids = [p["id"] for p in SYNTHETIC_PRESETS]
    combined = resolve_effective_policy(
        user,
        include_user_defaults=True,
        preset_ids=all_preset_ids,
    )
    options.append(
        {
            "id": "preset.semi-all-bundle",
            "name": "[통합 프리셋] 반도체 가상 보안 정책 전체 + 내 기본 정책",
            "source": "bundle",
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
    """Adapter for Image Masking (`api/image_masking.py`) to resolve & validate frozen `Policy` JSON for LiteIDP."""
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
    return resolved["policy_json"]


class PolicyResolver:
    """Injectable policy resolver interface for Image Masking & Text Masking vertical slices."""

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
