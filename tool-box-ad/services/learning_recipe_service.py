"""Adaptive Learning (Feedback -> Candidate -> Test -> Approval -> Policy Version / Rollback) & Masking Recipes.

Security & Privacy Guarantees (Sections 13 & 14):
1. Unmasking an item in the UI NEVER triggers automatic background learning — explicit feedback action required.
2. Clearly separates deterministic/rule-based policy improvement from model fine-tuning (no silent LLM retraining).
3. Zero raw documents, raw images, or raw PII persisted by default: stores only generalized token shapes
   (`[UPPER:3]-[DIGIT:4]`) and minimized structural context features.
4. Optional example storage requires explicit consent and an independent AES-GCM key.
   The example is removed when its retention period expires.
5. Strict tenant & governance isolation:
   - Personal feedback NEVER auto-modifies global/corporate policies.
   - `corporate_mandatory` approval requires `role == 'admin'`.
   - Any candidate attempting to weaken mandatory PII rules is rejected.
6. Supports full version history & 1-click rollback of applied candidates.
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from fastapi import HTTPException

from core.db import execute_insert, execute_query, execute_update, utc_now_iso
from services.masking_core.compiler import _compile_rule_v2_to_v1_dict, detect_policy_conflicts
from services.masking_core.operators import KOREAN_CATEGORY_LABELS
from services.masking_core.recognizers.pii_recognizers import DEFAULT_PII_CATALOG, MANDATORY_PII_RULE_IDS
from services.masking_core.types import RuleSpecV2
from services.preset_catalog import ATOMIC_SHARED_RULES
from services.rule_builder_service import (
    generalize_token_shape,
    induce_deterministic_regex,
    test_rule_candidate,
)

VALID_FEEDBACK_TYPES = {
    "false_negative",
    "false_positive",
    "wrong_category",
    "span_boundary_error",
    "repeated_miss",
    "user_rule_proposal",
    "llm_rule_proposal",
}
FEEDBACK_CATEGORIES = (
    {"custom_sensitive", "qr_code", "barcode"} | set(KOREAN_CATEGORY_LABELS)
    | {item["category"] for item in DEFAULT_PII_CATALOG}
    | {rule.category for rule in ATOMIC_SHARED_RULES.values()}
)
FEEDBACK_RULE_IDS = set(ATOMIC_SHARED_RULES) | {item["id"] for item in DEFAULT_PII_CATALOG}
FEEDBACK_ENGINES = {"fast", "balanced", "ai_precision", "image-layout"}


def _encrypt_minimized_example(plaintext: str) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from services.masking_core.bundle_keys import decode_key

    key = decode_key(os.getenv("MASKING_FEEDBACK_KEY", ""))
    nonce = secrets.token_bytes(12)
    blob = AESGCM(key).encrypt(nonce, plaintext.strip()[:160].encode("utf-8"), b"toolbox-feedback-v1")
    return "aesgcm1:" + base64.urlsafe_b64encode(nonce + blob).decode("ascii")


def purge_expired_examples(now=None):
    execute_update(
        "UPDATE toolbox_masking_feedback SET encrypted_example_blob = NULL "
        "WHERE encrypted_example_blob IS NOT NULL AND expires_at IS NOT NULL AND expires_at <= ?",
        (now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),),
    )


def delete_owned_feedback(feedback_id, user):
    from services import masking_policy_service

    masking_policy_service.ensure_masking_policy_schema()
    removed = execute_update(
        "DELETE FROM toolbox_masking_feedback WHERE id = ? AND owner_id = ?", (feedback_id, user["id"]),
    )
    if not removed:
        raise HTTPException(404, "삭제할 피드백을 찾을 수 없습니다.")


def _sanitize_minimized_context(raw_ctx: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Keep ONLY non-raw structural metadata keys in `minimized_context_json`."""
    if not isinstance(raw_ctx, dict):
        return {}
    allowed: Dict[str, Any] = {}
    label = raw_ctx.get("prefix_label")
    if isinstance(label, str) and label in {"사번", "고객명", "성명", "예금주", "계좌번호", "주소", "전화번호", "공정코드", "설비번호", "Employee ID", "Account Number"}:
        allowed["prefix_label"] = label
    grid = raw_ctx.get("grid_cell")
    if isinstance(grid, (list, tuple)) and len(grid) == 2 and all(type(value) is int and 0 <= value <= 4 for value in grid):
        allowed["grid_cell"] = list(grid)
    for bool_key in ("has_digits", "has_hyphen", "has_korean", "is_multiline", "in_table_column"):
        if bool_key in raw_ctx:
            allowed[bool_key] = bool(raw_ctx[bool_key])
    for int_key in ("char_length", "token_count"):
        if int_key in raw_ctx and isinstance(raw_ctx[int_key], int):
            allowed[int_key] = max(0, min(10_000, raw_ctx[int_key]))
    if "column_header" in raw_ctx and isinstance(raw_ctx["column_header"], str):
        allowed["column_header"] = raw_ctx["column_header"].strip()[:40]
    if "expected_category" in raw_ctx and isinstance(raw_ctx["expected_category"], str):
        allowed["expected_category"] = raw_ctx["expected_category"].strip()[:60]
    return allowed


def _shape_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    set_a = set(a.split("-"))
    set_b = set(b.split("-"))
    union = len(set_a | set_b)
    return round(len(set_a & set_b) / union, 3) if union else 0.0


# ============================================================================
# 1. Adaptive Learning: Feedback, Candidate Generation, Approval & Rollback
# ============================================================================

def submit_feedback(raw_body: Dict[str, Any], user: Dict[str, str], *, policy_digest: str = "") -> Dict[str, Any]:
    from services import masking_policy_service

    masking_policy_service.ensure_masking_policy_schema()

    fb_type = str(raw_body.get("feedback_type") or "").strip()
    if fb_type not in VALID_FEEDBACK_TYPES:
        raise HTTPException(status_code=400, detail="유효하지 않은 피드백 유형입니다.")
    if raw_body.get("proposed_rule"):
        raise HTTPException(422, "직접 작성한 규칙은 정책 관리의 규칙 만들기를 사용해 주세요.")

    category = str(raw_body.get("category") or "").strip()
    if category not in FEEDBACK_CATEGORIES:
        category = "custom_sensitive"
    related_rule_id = str(raw_body.get("related_rule_id") or "").strip()
    if related_rule_id not in FEEDBACK_RULE_IDS:
        related_rule_id = ""
    policy_id = str(raw_body.get("policy_id") or "").strip()[:64]
    builtin_id = policy_id if policy_id == "policy.default" or policy_id in masking_policy_service.PRESET_MAP else ""
    target = masking_policy_service.get_user_policy(policy_id, user) if policy_id and not builtin_id else None
    policy_version = policy_digest[:40] or (str(target["version"]) if target else "2.0.0")
    detector_engine = str(raw_body.get("detector_engine") or "").strip()
    if detector_engine not in FEEDBACK_ENGINES:
        detector_engine = "balanced"
    scope = str(raw_body.get("scope") or "personal").strip()
    if scope not in ("personal", "global_proposal"):
        scope = "personal"

    is_org_proposal = scope == "global_proposal"
    if (builtin_id or (target and target["scope"].startswith("corporate_"))) and not is_org_proposal:
        raise HTTPException(403, "회사 정책 또는 기본 제공 정책은 개선 요청으로 제출해 주세요.")
    if is_org_proposal and target and not target["scope"].startswith("corporate_"):
        raise HTTPException(400, "개인 정책을 공유하려면 정책 관리에서 공유를 요청해 주세요.")
    target_scope = target["scope"] if is_org_proposal and target else (
        "organization_proposal" if is_org_proposal else "personal"
    )

    # Extract generalized shape in memory, then discard raw token immediately unless explicit_consent=True
    ephemeral_sample = str(raw_body.get("ephemeral_token") or "").strip()
    supplied = str(raw_body.get("generalized_shape") or "").strip()[:240]
    provided_shape = supplied if re.fullmatch(r"(?:\[(?:UPPER|LOWER|DIGIT|KO|SYM):[0-9]{1,3}\]|[-_. :])+", supplied) else ""
    generalized_shape = provided_shape or (generalize_token_shape(ephemeral_sample)[:240] if ephemeral_sample else "")

    min_ctx = _sanitize_minimized_context(raw_body.get("minimized_context"))
    if ephemeral_sample and "char_length" not in min_ctx:
        min_ctx["char_length"] = len(ephemeral_sample)
        min_ctx["has_digits"] = any(c.isdigit() for c in ephemeral_sample)
        min_ctx["has_hyphen"] = "-" in ephemeral_sample

    explicit_consent = bool(raw_body.get("explicit_consent", False))
    retention_days = max(1, min(30, int(raw_body.get("retention_days") or 7)))
    encrypted_blob: Optional[str] = None
    expires_at: Optional[str] = None
    if explicit_consent and ephemeral_sample:
        try:
            encrypted_blob = _encrypt_minimized_example(ephemeral_sample)
        except (ValueError, ImportError):
            raise HTTPException(503, "동의한 예제를 안전하게 보관할 설정이 준비되지 않았습니다.") from None
        expires_at = (datetime.now(timezone.utc) + timedelta(days=retention_days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    fb_id = f"fb-{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()

    # Check DB for similar prior feedback shapes by this user (lightweight structural similarity retrieval)
    similar_rows = execute_query(
        """
        SELECT id, feedback_type, category, generalized_shape, created_at
          FROM toolbox_masking_feedback
         WHERE owner_id = ? AND category = ?
         ORDER BY created_at DESC LIMIT 25
        """,
        (user["id"], category),
    )
    similar_matches = [
        {"id": r["id"], "shape": r["generalized_shape"], "similarity": _shape_similarity(generalized_shape, r["generalized_shape"])}
        for r in similar_rows
        if generalized_shape and _shape_similarity(generalized_shape, r["generalized_shape"]) >= 0.5
    ]

    candidate_obj: Optional[Dict[str, Any]] = None
    cand_id = ""
    if bool(raw_body.get("auto_generate_candidate", True)):
        candidate_obj = _create_candidate_from_feedback(
            user=user,
            fb_id=fb_id,
            fb_type=fb_type,
            category=category,
            related_rule_id=related_rule_id,
            target_policy_id=policy_id if target else "",
            target_scope=target_scope,
            generalized_shape=generalized_shape,
            min_ctx=min_ctx,
            positive_examples=raw_body.get("positive_examples") or ([ephemeral_sample] if (ephemeral_sample and fb_type != "false_positive") else []),
            negative_examples=raw_body.get("negative_examples") or ([ephemeral_sample] if (ephemeral_sample and fb_type == "false_positive") else []),
        )
        if candidate_obj:
            cand_id = candidate_obj["id"]

    execute_insert(
        """
        INSERT INTO toolbox_masking_feedback (
          id, owner_id, owner_name, owner_dept, scope, feedback_type, category,
          related_rule_id, policy_id, policy_version, detector_engine,
          generalized_shape, minimized_context_json, encrypted_example_blob,
          status, candidate_id, created_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            fb_id,
            user["id"],
            user["id"],
            "",
            scope,
            fb_type,
            category,
            related_rule_id,
            policy_id,
            policy_version,
            detector_engine,
            generalized_shape,
            json.dumps({key: val for key, val in min_ctx.items() if not isinstance(val, str)}, ensure_ascii=False),
            encrypted_blob,
            "candidate_generated" if cand_id else "recorded",
            cand_id,
            now,
            expires_at,
        ),
    )

    return {
        "id": fb_id,
        "feedback_type": fb_type,
        "category": category,
        "scope": scope,
        "generalized_shape": generalized_shape,
        "minimized_context": min_ctx,
        "raw_text_stored": False,
        "encrypted_example_stored": encrypted_blob is not None,
        "expires_at": expires_at,
        "similar_case_count": len(similar_matches),
        "similar_cases": similar_matches[:5],
        "candidate": candidate_obj,
        "created_at": now,
    }


def _shape_to_regex(shape: str) -> str:
    """Convert an abstract generalized shape `[UPPER:3]-[DIGIT:4]` into a safe bounded regex."""
    if not shape or shape == "[EMPTY]":
        return ""
    pat = shape
    pat = pat.replace("-", r"[-_]")
    import re as _re

    def _repl(m: Any) -> str:
        kind, n_str = m.group(1), m.group(2)
        n = max(1, min(64, int(n_str)))
        lo = max(1, n - 1) if n >= 3 else n
        hi = min(64, n + 2)
        if kind == "UPPER":
            return rf"[A-Z]{{{lo},{hi}}}"
        if kind == "LOWER":
            return rf"[a-z]{{{lo},{hi}}}"
        if kind == "DIGIT":
            return rf"\d{{{n}}}" if n <= 4 else rf"\d{{{lo},{hi}}}"
        if kind == "KO":
            return rf"[가-힣]{{{lo},{hi}}}"
        return rf"[^\s,;]{{{lo},{hi}}}"

    out = _re.sub(r"\[(UPPER|LOWER|DIGIT|KO|SYM):(\d+)\]", _repl, pat)
    return rf"(?<![A-Za-z0-9가-힣]){out}(?![A-Za-z0-9가-힣])"[:512]


def _create_candidate_from_feedback(
    *,
    user: Dict[str, str],
    fb_id: str,
    fb_type: str,
    category: str,
    related_rule_id: str,
    target_policy_id: str,
    target_scope: str,
    generalized_shape: str,
    min_ctx: Dict[str, Any],
    positive_examples: Sequence[str],
    negative_examples: Sequence[str],
) -> Optional[Dict[str, Any]]:
    short_id = uuid.uuid4().hex[:6]
    origin = "feedback_generalization"

    if fb_type == "false_positive":
        # Block any attempt to weaken mandatory PII rules
        if related_rule_id in MANDATORY_PII_RULE_IDS:
            return None
        prefix_lbl = min_ctx.get("prefix_label") or "정상표준문구"
        rule_v2 = RuleSpecV2(
            id=f"learn.{category}.refined.{short_id}",
            type="label_value",
            category=category,
            values=[prefix_lbl],
            pattern=r"[A-Za-z0-9가-힣_-]{3,40}",
            negative_context_terms=["EXAMPLE", "SAMPLE", "교과서", "일반정의"],
        )
    else:
        prefix_lbl = str(min_ctx.get("prefix_label") or "").strip()
        rx = _shape_to_regex(generalized_shape)
        if prefix_lbl:
            clean_rx = (rx or r"[^\r\n,;|]{2,60}").replace("(?<![A-Za-z0-9가-힣])", "").replace("(?![A-Za-z0-9가-힣])", "")
            rule_v2 = RuleSpecV2(
                id=f"learn.{category}.lbl.{short_id}",
                type="label_value",
                category=category,
                values=[prefix_lbl],
                pattern=clean_rx[:256],
                mask_value_only=True,
            )
        elif rx:
            rule_v2 = RuleSpecV2(
                id=f"learn.{category}.rx.{short_id}",
                type="regex",
                category=category,
                pattern=rx,
            )
        else:
            return None

    # The rule comes from structural feedback. Sample values stay in candidate testing.
    persisted_rule = RuleSpecV2(
        **{
            **rule_v2.to_v2_dict(),
            "positive_examples": [],
            "negative_examples": [],
        }
    )

    test_rep = test_rule_candidate(
        persisted_rule,
        positive_examples=[p for p in positive_examples if p],
        negative_examples=[n for n in negative_examples if n],
    )
    # Strip raw per-index text if any (test_rep already has only index + boolean)
    rule_v1 = _compile_rule_v2_to_v1_dict(persisted_rule)

    cand_id = f"cand-{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    execute_insert(
        """
        INSERT INTO toolbox_masking_rule_candidates (
          id, owner_id, owner_name, target_scope, target_policy_id, feedback_id,
          origin, rule_v2_json, rule_v1_json, test_report_json, status,
          applied_policy_version, pre_apply_policy_version, reviewer_id, review_note,
          created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', NULL, NULL, '', '', ?, ?)
        """,
        (
            cand_id,
            user["id"],
            user.get("name", user["id"]),
            target_scope,
            target_policy_id,
            fb_id,
            origin,
            json.dumps(persisted_rule.to_v2_dict(), ensure_ascii=False),
            json.dumps(rule_v1, ensure_ascii=False) if rule_v1 else None,
            json.dumps(test_rep, ensure_ascii=False),
            now,
            now,
        ),
    )
    return get_candidate(cand_id, user)


def _row_to_candidate(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "owner_id": row["owner_id"],
        "owner_name": row["owner_name"],
        "target_scope": row["target_scope"],
        "target_policy_id": row["target_policy_id"] or "",
        "feedback_id": row["feedback_id"] or "",
        "origin": row["origin"],
        "rule_v2": json.loads(row["rule_v2_json"]) if isinstance(row["rule_v2_json"], str) else row["rule_v2_json"],
        "rule_v1": (
            json.loads(row["rule_v1_json"])
            if isinstance(row["rule_v1_json"], str) and row["rule_v1_json"]
            else row["rule_v1_json"]
        ),
        "test_report": json.loads(row["test_report_json"]) if isinstance(row["test_report_json"], str) else row["test_report_json"],
        "status": row["status"],
        "applied_policy_version": row["applied_policy_version"],
        "pre_apply_policy_version": row["pre_apply_policy_version"],
        "reviewer_id": row["reviewer_id"] or "",
        "review_note": row["review_note"] or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def get_candidate(cand_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    rows = execute_query("SELECT * FROM toolbox_masking_rule_candidates WHERE id = ?", (cand_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="규칙 개선 후보를 찾을 수 없습니다.")
    row = rows[0]
    if row["owner_id"] != user["id"] and not (user.get("role") == "admin"):
        raise HTTPException(status_code=403, detail="본인의 규칙 개선 후보만 조회할 수 있습니다.")
    return _row_to_candidate(row)


def complete_recorded_feedback(feedback_id: str, user: Dict[str, str]) -> None:
    if user.get("role") != "admin":
        raise HTTPException(403, "관리자만 검토를 완료할 수 있습니다.")
    changed = execute_update(
        """UPDATE toolbox_masking_feedback SET status = 'reviewed'
           WHERE id = ? AND status = 'recorded' AND COALESCE(candidate_id, '') = ''""",
        (feedback_id,),
    )
    if not changed:
        raise HTTPException(409, "규칙 후보가 없는 접수 상태의 요청만 완료할 수 있습니다.")


def list_learning_dashboard(user: Dict[str, str], *, admin_view: bool = False, request_offset: Optional[int] = None) -> Dict[str, Any]:
    from services import masking_policy_service

    masking_policy_service.ensure_masking_policy_schema()
    purge_expired_examples()
    if admin_view and user.get("role") != "admin":
        raise HTTPException(403, "관리자만 전체 개선 요청을 볼 수 있습니다.")

    fb_rows = execute_query(
        """
        SELECT f.*, v.title AS policy_title FROM toolbox_masking_feedback f
          LEFT JOIN toolbox_masking_policy_versions v ON v.policy_id = f.policy_id
           AND CAST(v.version AS TEXT) = f.policy_version
           AND (v.owner_id = f.owner_id OR v.scope IN ('corporate_shared', 'corporate_mandatory'))
         WHERE f.owner_id = ? OR ? = 1
         ORDER BY f.created_at DESC, f.id DESC LIMIT 100 OFFSET ?
        """,
        (user["id"], int(admin_view), request_offset or 0),
    )
    feedbacks = [
        {
            "id": r["id"],
            "feedback_type": r["feedback_type"],
            "scope": r["scope"],
            "policy_title": r["policy_title"] or "",
            "can_delete": r["owner_id"] == user["id"],
            "category": r["category"],
            "related_rule_id": r["related_rule_id"],
            "policy_id": r["policy_id"],
            "policy_version": r["policy_version"],
            "detector_engine": r["detector_engine"],
            "generalized_shape": r["generalized_shape"],
            "minimized_context": json.loads(r["minimized_context_json"]) if isinstance(r["minimized_context_json"], str) else r["minimized_context_json"],
            "encrypted_example_stored": bool(r["encrypted_example_blob"]),
            "status": r["status"],
            "candidate_id": r["candidate_id"],
            "created_at": r["created_at"],
            "expires_at": r["expires_at"],
        }
        for r in fb_rows
    ]

    if request_offset is None:
        cand_rows = execute_query(
            "SELECT * FROM toolbox_masking_rule_candidates WHERE owner_id = ? OR ? = 1 ORDER BY updated_at DESC LIMIT 100",
            (user["id"], int(admin_view)),
        )
    else:
        ids = [fb["candidate_id"] for fb in feedbacks if fb["candidate_id"]]
        placeholders = ", ".join("?" for _ in ids)
        cand_rows = execute_query(
            f"SELECT * FROM toolbox_masking_rule_candidates WHERE (owner_id = ? OR ? = 1) AND id IN ({placeholders})",
            (user["id"], int(admin_view), *ids),
        ) if ids else []
    candidates = [_row_to_candidate(r) for r in cand_rows]

    ver_rows = execute_query(
        """
        SELECT policy_id, version, title, scope, editor_name, change_note, created_at
          FROM toolbox_masking_policy_versions
         WHERE owner_id = ? OR (? = 1 AND scope IN ('corporate_shared', 'corporate_mandatory'))
         ORDER BY id DESC LIMIT 60
        """,
        (user["id"], int(admin_view)),
    )

    approved_cnt = sum(1 for c in candidates if c["status"] == "approved")
    pending_cnt = sum(1 for c in candidates if c["status"] in {"pending", "in_review", "tested"})
    rolled_back_cnt = sum(1 for c in candidates if c["status"] == "rolled_back")
    fn_resolved = sum(1 for f in feedbacks if f["feedback_type"] in ("false_negative", "repeated_miss") and f["status"] == "approved")

    return {
        "learning_mode_notice": "규칙 기반 적응형 개선(Deterministic & Rule Evolution) — 원문 무저장 및 승인 게이트 기반으로 동작하며 LLM 가중치를 임의 자동 재학습(Fine-tuning)하지 않습니다.",
        "feedbacks": feedbacks,
        "candidates": candidates,
        "policy_versions": ver_rows,
        "metrics": {
            "total_feedback": len(feedbacks),
            "pending_candidates": pending_cnt,
            "approved_rules": approved_cnt,
            "rolled_back_rules": rolled_back_cnt,
            "resolved_miss_cases": fn_resolved,
        },
    }


def _candidate_policy_owner(candidate: Dict[str, Any], reviewer: Dict[str, str]) -> Dict[str, str]:
    if candidate["target_scope"] != "personal":
        return reviewer
    return {"id": candidate["owner_id"], "name": candidate["owner_name"], "role": "employee", "dept": ""}


def review_candidate(
    cand_id: str,
    *,
    action: str,
    target_policy_id: Optional[str],
    review_note: str,
    user: Dict[str, str],
    positive_examples: Sequence[str] = (),
    negative_examples: Sequence[str] = (),
) -> Dict[str, Any]:
    """Approve or reject a rule candidate. Approval applies the rule to a saved policy and records a new version."""
    from services import masking_policy_service

    masking_policy_service.ensure_masking_policy_schema()
    if user.get("role") != "admin":
        raise HTTPException(403, "개선 요청 검토는 관리자만 할 수 있습니다.")
    cand = get_candidate(cand_id, user)

    is_org = cand["target_scope"] != "personal"
    owner = _candidate_policy_owner(cand, user)
    if cand["status"] not in {"pending", "in_review", "tested"}:
        raise HTTPException(status_code=400, detail=f"현재 상태('{cand['status']}')의 후보는 승인/거절할 수 없습니다.")

    now = utc_now_iso()
    if action in {"start_review", "test"}:
        status = "in_review"
        report = cand["test_report"]
        if action == "test":
            if not positive_examples or not negative_examples or any(
                not sample.strip() or len(sample) > 256 for sample in (*positive_examples, *negative_examples)
            ):
                raise HTTPException(422, "256자 이내의 합성 긍정·부정 예시를 각각 입력해 주세요.")
            report = test_rule_candidate(
                RuleSpecV2.from_dict(cand["rule_v2"]),
                positive_examples=positive_examples,
                negative_examples=negative_examples,
            )
            status = "tested"
        updated = execute_update(
            """UPDATE toolbox_masking_rule_candidates
               SET status = ?, test_report_json = ?, reviewer_id = ?, updated_at = ?
               WHERE id = ? AND status IN ('pending', 'in_review', 'tested')""",
            (status, json.dumps(report, ensure_ascii=False), user["id"], now, cand_id),
        )
        if not updated:
            raise HTTPException(409, "후보 상태가 변경되었습니다.")
        if cand["feedback_id"]:
            execute_update("UPDATE toolbox_masking_feedback SET status = ? WHERE id = ?", (status, cand["feedback_id"]))
        return get_candidate(cand_id, user)
    if action == "reject":
        execute_update(
            "UPDATE toolbox_masking_rule_candidates SET status = 'rejected', reviewer_id = ?, review_note = ?, updated_at = ? WHERE id = ?",
            (user["id"], review_note[:500], now, cand_id),
        )
        if cand["feedback_id"]:
            execute_update("UPDATE toolbox_masking_feedback SET status = 'rejected' WHERE id = ?", (cand["feedback_id"],))
        return get_candidate(cand_id, user)

    if action != "approve":
        raise HTTPException(status_code=400, detail="지원하지 않는 검토 작업입니다.")

    if is_org:
        report = cand["test_report"]
        if not report.get("positive_total") or not report.get("negative_total") or (
            report.get("positive_total") != report.get("positive_matched") or report.get("false_positive_count")
        ):
            raise HTTPException(422, "전사 반영 전에 합성 긍정·부정 예시가 모두 통과해야 합니다.")

    rule_v2 = RuleSpecV2.from_dict(cand["rule_v2"])
    if rule_v2.id in MANDATORY_PII_RULE_IDS or rule_v2.id.startswith("builtin."):
        raise HTTPException(status_code=422, detail="시스템 내장 필수 규칙 ID는 덮어쓰거나 약화할 수 없습니다.")

    # Re-verify ReDoS & conflicts right before approval
    recheck = test_rule_candidate(rule_v2)
    if not recheck["redos_safe"]:
        raise HTTPException(status_code=422, detail=f"ReDoS 또는 정규식 검증 실패로 승인할 수 없습니다: {recheck['redos_status']}")

    if cand["target_policy_id"] and target_policy_id and target_policy_id != cand["target_policy_id"]:
        raise HTTPException(409, "제출할 때 선택한 정책을 검토해 주세요.")
    eff_policy_id = (cand["target_policy_id"] or target_policy_id or "").strip()
    if eff_policy_id:
        saved = masking_policy_service.get_user_policy(eff_policy_id, owner)
        if is_org != saved["scope"].startswith("corporate_"):
            raise HTTPException(403, "후보의 공유 범위와 정책의 공유 범위가 일치해야 합니다.")
        if not is_org and saved["owner_id"] != owner["id"]:
            raise HTTPException(403, "본인의 개인 정책에만 반영할 수 있습니다.")
        pre_ver = int(saved["version"])
        if cand["target_policy_id"] and cand["feedback_id"]:
            recorded = execute_query("SELECT policy_version FROM toolbox_masking_feedback WHERE id = ?", (cand["feedback_id"],))
            if recorded and recorded[0]["policy_version"].isdigit() and pre_ver != int(recorded[0]["policy_version"]):
                raise HTTPException(409, "제출한 정책 버전이 변경되었습니다. 현재 버전으로 다시 제출해 주세요.")
        existing_v2_rules = [RuleSpecV2.from_dict(r) for r in (saved.get("rules_v2") or saved["policy"].get("rules", []))]
        if any(r.id == rule_v2.id and r.mandatory for r in existing_v2_rules):
            raise HTTPException(422, "필수 규칙은 개선 후보로 교체할 수 없습니다.")
        existing_v2_rules = [r for r in existing_v2_rules if r.id != rule_v2.id] + [rule_v2]
        conflicts = detect_policy_conflicts(existing_v2_rules)
        if any(c["severity"] == "error" for c in conflicts):
            raise HTTPException(status_code=422, detail=conflicts[0]["message"])

        updated_pol = masking_policy_service.update_user_policy(
            eff_policy_id,
            {
                "rules_v2": [r.to_v2_dict() for r in existing_v2_rules],
                "change_note": review_note or f"적응형 학습 규칙 후보 승인 반영 ({rule_v2.id})",
            },
            owner,
            version_editor=user,
            expected_version=pre_ver,
        )
        applied_ver = int(updated_pol["version"])
    else:
        # Create a new personal learning policy for this user so personal feedback remains strictly isolated!
        created_pol = masking_policy_service.create_user_policy(
            {
                "title": "전사 탐지 보완 정책" if is_org else "내 적응형 학습 개선 정책",
                "description": "명시적 피드백에서 승인된 탐지 보완 규칙",
                "is_default": not is_org,
                "scope": "corporate_mandatory" if is_org else "personal",
                "rules_v2": [rule_v2.to_v2_dict()],
                "change_note": review_note or f"초기 적응형 학습 규칙 승인 ({rule_v2.id})",
            },
            owner,
            version_editor=user,
        )
        eff_policy_id = created_pol["id"]
        pre_ver = 0
        applied_ver = int(created_pol["version"])

    execute_update(
        """
        UPDATE toolbox_masking_rule_candidates
           SET status = 'approved', target_policy_id = ?, pre_apply_policy_version = ?,
               applied_policy_version = ?, reviewer_id = ?, review_note = ?, updated_at = ?
         WHERE id = ?
        """,
        (eff_policy_id, pre_ver, applied_ver, user["id"], review_note[:500], now, cand_id),
    )
    if cand["feedback_id"]:
        execute_update("UPDATE toolbox_masking_feedback SET status = 'approved' WHERE id = ?", (cand["feedback_id"],))
    return get_candidate(cand_id, user)


def rollback_candidate(cand_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    """Roll back an approved rule candidate, restoring the target policy or removing the rule cleanly."""
    from services import masking_policy_service

    if user.get("role") != "admin":
        raise HTTPException(403, "개선 요청 롤백은 관리자만 할 수 있습니다.")
    cand = get_candidate(cand_id, user)
    owner = _candidate_policy_owner(cand, user)
    if cand["status"] != "approved":
        raise HTTPException(status_code=400, detail="승인 반영된 규칙 후보만 롤백할 수 있습니다.")

    pid = cand["target_policy_id"]
    pre_ver = cand["pre_apply_policy_version"]
    rule_id = cand["rule_v2"]["id"]

    if pid:
        saved = masking_policy_service.get_user_policy(pid, owner)
        if saved["version"] != cand["applied_policy_version"]:
            raise HTTPException(409, "후속 정책 버전이 있습니다. 정책 관리에서 변경을 비교해 주세요.")
        if pre_ver and int(pre_ver) >= 1:
            masking_policy_service.restore_policy_version(
                pid,
                int(pre_ver),
                owner,
                version_editor=user,
                expected_version=saved["version"],
                change_note=f"규칙 후보 {cand_id} ({rule_id}) 롤백 복원 (-> v{pre_ver})",
            )
        else:
            rem_rules = [r for r in (saved.get("rules_v2") or saved["policy"].get("rules", [])) if r.get("id") != rule_id]
            masking_policy_service.update_user_policy(
                pid,
                {"rules_v2": rem_rules, "change_note": f"규칙 후보 {cand_id} ({rule_id}) 롤백 제거"},
                owner,
                version_editor=user,
                expected_version=saved["version"],
            )

    now = utc_now_iso()
    execute_update(
        "UPDATE toolbox_masking_rule_candidates SET status = 'rolled_back', updated_at = ? WHERE id = ?",
        (now, cand_id),
    )
    if cand["feedback_id"]:
        execute_update("UPDATE toolbox_masking_feedback SET status = 'rolled_back' WHERE id = ?", (cand["feedback_id"],))
    return get_candidate(cand_id, user)


# ============================================================================
# 2. Masking Recipes (Reusable Detection Policy + Transformation & Column Plan)
# ============================================================================

def _row_to_recipe(row: Dict[str, Any]) -> Dict[str, Any]:
    def _j(val: Any, fallback: Any) -> Any:
        if isinstance(val, str) and val:
            return json.loads(val)
        return val if val is not None else fallback

    return {
        "id": row["id"],
        "owner_id": row["owner_id"],
        "owner_name": row["owner_name"],
        "owner_dept": row["owner_dept"],
        "visibility": row["visibility"],
        "title": row["title"],
        "description": row["description"] or "",
        "policy_id": row["policy_id"] or "",
        "policy_version": row["policy_version"] or "2.0.0",
        "preset_ids": _j(row["preset_ids_json"], []),
        "input_format": row["input_format"],
        "output_format": row["output_format"],
        "processing_mode": row["processing_mode"],
        "sensitivity": int(row["sensitivity"]),
        "default_operator": row["default_operator"],
        "category_operators": _j(row["category_operators_json"], {}),
        "column_mapping": _j(row["column_mapping_json"], {}),
        "column_operators": _j(row["column_operators_json"], {}),
        "drop_columns": _j(row["drop_columns_json"], []),
        "pseudonym_scope": row["pseudonym_scope"],
        "verify_conditions": _j(row["verify_conditions_json"], {"block_on_residual": True}),
        "version": int(row["version"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_recipes(user: Dict[str, str]) -> List[Dict[str, Any]]:
    from services import masking_policy_service

    masking_policy_service.ensure_masking_policy_schema()
    rows = execute_query(
        """
        SELECT * FROM toolbox_masking_recipes
         WHERE owner_id = ? OR visibility = 'shared'
         ORDER BY updated_at DESC
        """,
        (user["id"],),
    )
    return [_row_to_recipe(r) for r in rows]


def get_recipe(recipe_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    from services import masking_policy_service

    masking_policy_service.ensure_masking_policy_schema()
    rows = execute_query("SELECT * FROM toolbox_masking_recipes WHERE id = ?", (recipe_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="Masking Recipe를 찾을 수 없습니다.")
    row = rows[0]
    if row["owner_id"] != user["id"] and row["visibility"] != "shared":
        raise HTTPException(status_code=403, detail="본인 소유 또는 공유된 Recipe만 조회할 수 있습니다.")
    return _row_to_recipe(row)


def create_recipe(raw_body: Dict[str, Any], user: Dict[str, str]) -> Dict[str, Any]:
    from services import masking_policy_service

    masking_policy_service.ensure_masking_policy_schema()
    masking_policy_service._reject_forbidden_content_keys(raw_body)

    title = str(raw_body.get("title") or "").strip()
    if not title or len(title) > 150:
        raise HTTPException(status_code=400, detail="Recipe 제목은 1~150자 이내여야 합니다.")

    preset_ids = masking_policy_service.validate_preset_ids(raw_body.get("preset_ids") or [])
    policy_id = str(raw_body.get("policy_id") or "").strip()
    policy_ver = str(raw_body.get("policy_version") or "2.0.0").strip()[:40]
    if policy_id:
        pol = masking_policy_service.get_user_policy(policy_id, user)
        policy_ver = f"v{pol['version']}"

    visibility = str(raw_body.get("visibility") or "owner").strip()
    if visibility == "shared" and user.get("role") != "admin":
        visibility = "owner"

    rec_id = f"mrec-{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()

    execute_insert(
        """
        INSERT INTO toolbox_masking_recipes (
          id, owner_id, owner_name, owner_dept, visibility, title, description,
          policy_id, policy_version, preset_ids_json, input_format, output_format,
          processing_mode, sensitivity, default_operator, category_operators_json,
          column_mapping_json, column_operators_json, drop_columns_json,
          pseudonym_scope, verify_conditions_json, version, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            rec_id,
            user["id"],
            user.get("name", user["id"]),
            user.get("dept", ""),
            visibility,
            title,
            str(raw_body.get("description") or "").strip()[:2000],
            policy_id,
            policy_ver,
            json.dumps(preset_ids, ensure_ascii=False),
            str(raw_body.get("input_format") or "auto")[:32],
            str(raw_body.get("output_format") or "same")[:32],
            str(raw_body.get("processing_mode") or "balanced")[:32],
            max(0, min(100, int(raw_body.get("sensitivity", 65)))),
            str(raw_body.get("default_operator") or "category_label")[:32],
            json.dumps(raw_body.get("category_operators") or {}, ensure_ascii=False),
            json.dumps(raw_body.get("column_mapping") or {}, ensure_ascii=False),
            json.dumps(raw_body.get("column_operators") or {}, ensure_ascii=False),
            json.dumps(raw_body.get("drop_columns") or [], ensure_ascii=False),
            str(raw_body.get("pseudonym_scope") or "document")[:32],
            json.dumps(raw_body.get("verify_conditions") or {"block_on_residual": True}, ensure_ascii=False),
            now,
            now,
        ),
    )
    return get_recipe(rec_id, user)


def update_recipe(recipe_id: str, raw_body: Dict[str, Any], user: Dict[str, str]) -> Dict[str, Any]:
    from services import masking_policy_service

    masking_policy_service.ensure_masking_policy_schema()
    masking_policy_service._reject_forbidden_content_keys(raw_body)

    rows = execute_query("SELECT * FROM toolbox_masking_recipes WHERE id = ?", (recipe_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="Masking Recipe를 찾을 수 없습니다.")
    row = rows[0]
    if row["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="본인이 생성한 Recipe만 수정할 수 있습니다.")

    cur = _row_to_recipe(row)
    title = str(raw_body.get("title") if raw_body.get("title") is not None else cur["title"]).strip()
    preset_ids = (
        masking_policy_service.validate_preset_ids(raw_body["preset_ids"])
        if "preset_ids" in raw_body and raw_body["preset_ids"] is not None
        else cur["preset_ids"]
    )
    next_ver = int(cur["version"]) + 1
    now = utc_now_iso()

    execute_update(
        """
        UPDATE toolbox_masking_recipes
           SET title = ?, description = ?, policy_id = ?, preset_ids_json = ?,
               input_format = ?, output_format = ?, processing_mode = ?, sensitivity = ?,
               default_operator = ?, category_operators_json = ?, column_mapping_json = ?,
               column_operators_json = ?, drop_columns_json = ?, pseudonym_scope = ?,
               verify_conditions_json = ?, version = ?, updated_at = ?
         WHERE id = ? AND owner_id = ?
        """,
        (
            title,
            str(raw_body.get("description") if raw_body.get("description") is not None else cur["description"])[:2000],
            str(raw_body.get("policy_id") if raw_body.get("policy_id") is not None else cur["policy_id"]),
            json.dumps(preset_ids, ensure_ascii=False),
            str(raw_body.get("input_format") or cur["input_format"])[:32],
            str(raw_body.get("output_format") or cur["output_format"])[:32],
            str(raw_body.get("processing_mode") or cur["processing_mode"])[:32],
            max(0, min(100, int(raw_body.get("sensitivity", cur["sensitivity"])))),
            str(raw_body.get("default_operator") or cur["default_operator"])[:32],
            json.dumps(raw_body.get("category_operators") if raw_body.get("category_operators") is not None else cur["category_operators"], ensure_ascii=False),
            json.dumps(raw_body.get("column_mapping") if raw_body.get("column_mapping") is not None else cur["column_mapping"], ensure_ascii=False),
            json.dumps(raw_body.get("column_operators") if raw_body.get("column_operators") is not None else cur["column_operators"], ensure_ascii=False),
            json.dumps(raw_body.get("drop_columns") if raw_body.get("drop_columns") is not None else cur["drop_columns"], ensure_ascii=False),
            str(raw_body.get("pseudonym_scope") or cur["pseudonym_scope"])[:32],
            json.dumps(raw_body.get("verify_conditions") if raw_body.get("verify_conditions") is not None else cur["verify_conditions"], ensure_ascii=False),
            next_ver,
            now,
            recipe_id,
            user["id"],
        ),
    )
    return get_recipe(recipe_id, user)


def delete_recipe(recipe_id: str, user: Dict[str, str]) -> Dict[str, Any]:
    from services import masking_policy_service

    masking_policy_service.ensure_masking_policy_schema()
    rows = execute_query("SELECT owner_id FROM toolbox_masking_recipes WHERE id = ?", (recipe_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="Masking Recipe를 찾을 수 없습니다.")
    if rows[0]["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="본인이 생성한 Recipe만 삭제할 수 있습니다.")
    execute_update("DELETE FROM toolbox_masking_recipes WHERE id = ? AND owner_id = ?", (recipe_id, user["id"]))
    return {"deleted": True, "id": recipe_id}
