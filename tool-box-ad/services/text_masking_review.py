"""Authorize a Text Masking save with the original policy and server-owned spans."""

import hashlib
import json
import time

from fastapi import HTTPException

from core.auth_dev import sign_token, verify_token
from services.image_masking_review import KEY
from services.masking_core.types import build_utf16_offset_table

AUDIENCE = "toolbox-text-masking-review"


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def text_policy_snapshot(resolved):
    return _digest(json.dumps(
        [resolved["sources"], resolved["policy_v2_dict"]],
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    ))


def text_review(user_id, analysis, resolved, result, *, table=False):
    # Partial results are manually releasable only when all mandatory checks ran.
    mandatory_semantic = any(r.mandatory and r.type == "semantic" for r in resolved["policy_v2"].rules)
    if (result.get("status") == "partial" and mandatory_semantic
            or table and (mandatory_semantic or not result["verification"]["verified_clean"])):
        return None
    required = [
        (hit["utf16_start"], hit["utf16_end"], _digest(hit["replacement"]))
        for hit in result.get("detections", ()) if hit["mandatory"]
    ]
    return sign_token({
        "aud": AUDIENCE,
        "sub": user_id,
        "exp": int(time.time()) + 7200,
        "analysis": _digest(analysis.model_dump_json()),
        "policy": text_policy_snapshot(resolved),
        "required": required,
        "partial": result.get("status") == "partial",
        "table_output": _digest(result["masked_text"]) if table else None,
        "table_delimiter": result.get("delimiter") if table else None,
    }, KEY)


def validated_text_claims(user_id, payload, resolved):
    claims = verify_token(payload.review_receipt, KEY, AUDIENCE)
    if claims is None or claims["sub"] != user_id:
        raise HTTPException(422, "유효한 검토 기록이 필요합니다.")
    if (claims["analysis"] != _digest(payload.analysis.model_dump_json())
            or claims["policy"] != text_policy_snapshot(resolved)):
        raise HTTPException(409, "원본 또는 정책이 변경되었습니다. 다시 탐지하고 검토해 주세요.")
    return claims


def reviewed_text(user_id, payload, resolved, allow_partial):
    claims = validated_text_claims(user_id, payload, resolved)
    if claims["partial"] and not allow_partial:
        raise HTTPException(409, "부분 탐지 결과의 저장이 비활성화되어 있습니다.")
    if (payload.edits is None) == (payload.edited_text is None):
        raise HTTPException(422, "검토한 결과 한 가지를 제출해 주세요.")

    table_hash = claims["table_output"]
    if table_hash is not None:
        if payload.edited_text is None or _digest(payload.edited_text) != table_hash:
            raise HTTPException(422, "표 편집을 적용한 뒤 결과를 다시 검토해 주세요.")
        return payload.edited_text

    required = {(start, end): digest for start, end, digest in claims["required"]}
    if payload.edited_text is not None:
        if required:
            raise HTTPException(422, "필수 영역이 있는 결과는 하이라이트에서 편집해 주세요.")
        return payload.edited_text

    original = payload.analysis.text
    offsets = {offset: index for index, offset in enumerate(build_utf16_offset_table(original))}
    parts, end, size = [], 0, 0
    for edit in payload.edits:
        start_cp = offsets.get(edit.utf16_start)
        end_cp = offsets.get(edit.utf16_end)
        if start_cp is None or end_cp is None or not end <= start_cp < end_cp:
            raise HTTPException(422, "편집 범위가 유효하지 않습니다.")
        size += start_cp - end + len(edit.replacement)
        if size > 2_000_000:
            raise HTTPException(422, "출력 한도를 초과했습니다.")
        parts.extend((original[end:start_cp], edit.replacement))
        end = end_cp
        span = (edit.utf16_start, edit.utf16_end)
        if required.get(span) == _digest(edit.replacement):
            del required[span]
    if required:
        raise HTTPException(422, "필수 마스킹 영역을 유지해야 합니다.")
    if size + len(original) - end > 2_000_000:
        raise HTTPException(422, "출력 한도를 초과했습니다.")
    return "".join((*parts, original[end:]))
