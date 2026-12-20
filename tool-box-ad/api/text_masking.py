"""AI Text Masking Router (`/api/text-masking`).

Executes directly inside ToolBox Backend (does NOT call LiteIDP).
Security invariants:
- SSO authentication (`Depends(get_current_user)`) and `is_tool_active("text-masking")` feature flag guard
- Never logs or persists user input text, detections, or masked output
- `Cache-Control: no-store` on every response
- `requires_review=True` always; `partial` or HTTP errors block automated release
"""
from __future__ import annotations

import csv
import io
import os
from dataclasses import replace
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from core.auth_dev import get_current_user
from core.rate_limit import rate_limit
from core.stats import record_api_run
from models.text_masking import TabularApplyRequest, TabularInspectRequest, TextExportRequest, TextMaskRequest, TextTransformRequest
from models.toolbox import CommonResponse
from services import large_file_runtime, masking_policy_service, text_masking_service
from services.masking_core.verifier import verify_masked_output
from services.masking_core.operators import EphemeralPseudonymSession, compute_operator_replacement
from services.masking_core.types import OperatorSettings, build_utf16_offset_table
from services.text_masking_review import reviewed_text, text_policy_snapshot, text_review, validated_text_claims
from services.tool_registry_service import is_tool_active

router = APIRouter(prefix="/api/text-masking", tags=["Text Masking"])


@router.get("/capabilities", response_model=CommonResponse)
def get_capabilities(
    request: Request,
    response: Response,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    injected_provider = getattr(request.app.state, "text_semantic_provider", None)
    caps = text_masking_service.get_text_masking_capabilities(injected_provider)
    return CommonResponse(success=True, data=caps, message=None)


def _resolve_text_policy(payload, user):
    masking_policy_service.ensure_masking_policy_schema()
    if not is_tool_active("text-masking"):
        raise HTTPException(status_code=503, detail="현재 관리자에 의해 비활성화된 도구입니다.")

    return masking_policy_service.resolve_effective_policy(
        user,
        include_user_defaults=payload.include_user_defaults,
        preset_ids=payload.preset_ids,
        policy_ids=payload.policy_ids,
        inline_policy=payload.policy,
        inline_rules_v2=payload.rules_v2,
        enable_default_pii=payload.enable_default_pii,
        disabled_optional_pii_ids=payload.disabled_optional_pii_ids,
        sensitivity=payload.sensitivity,
    )


async def _execute_text_masking(
    request: Request,
    response: Response,
    payload: TextMaskRequest,
    user: Dict[str, str],
    *,
    include_masked_text: bool,
) -> CommonResponse:
    response.headers["Cache-Control"] = "no-store"
    resolved = _resolve_text_policy(payload, user)
    injected_provider = getattr(request.app.state, "text_semantic_provider", None)

    try:
        result = await text_masking_service.run_text_masking(
            payload.text,
            resolved["policy_v2"],
            include_masked_text=include_masked_text,
            mask_style=payload.mask_style,
            operator=payload.operator,
            custom_char=payload.custom_char,
            custom_label=payload.custom_label,
            date_granularity=payload.date_granularity,
            category_operators=payload.category_operators,
            detection_mode=payload.detection_mode,
            sensitivity=payload.sensitivity,
            policy_sources=resolved["sources"],
            llm_provider=injected_provider,
        )
    except TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="정규식 규칙 평가 시간이 제한(50ms)을 초과했습니다. 패턴을 단순화해 주세요.",
        ) from None
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="입력 텍스트 길이 또는 탐지 한도를 초과했거나 유효하지 않은 요청입니다.",
        ) from None
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="텍스트 마스킹 처리 중 오류가 발생했습니다.",
        ) from None

    if include_masked_text:
        result["review_receipt"] = text_review(user["id"], payload, resolved, result)
    record_api_run(user, "text-masking")
    return CommonResponse(success=True, data=result, message=None)


@router.post("/transform", response_model=CommonResponse)
@rate_limit("30/minute")
def transform_text_preview(payload: TextTransformRequest, response: Response, user: Dict[str, str] = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    claims = validated_text_claims(user["id"], payload, _resolve_text_policy(payload.analysis, user))
    if claims["table_output"] is not None:
        raise HTTPException(422, "표 변환은 표 편집에서 적용해 주세요.")
    settings = OperatorSettings.from_legacy_mask_style(
        operator=payload.operator, custom_char=payload.custom_char, custom_label=payload.custom_label,
        date_granularity=payload.date_granularity, category_operators=payload.category_operators,
    )
    text = payload.analysis.text
    offsets = {offset: index for index, offset in enumerate(build_utf16_offset_table(text))}
    originals = []
    total_chars = 0
    for span in payload.spans:
        start, end = offsets.get(span.utf16_start), offsets.get(span.utf16_end)
        if start is None or end is None or start >= end or any(
            span.utf16_start < right and span.utf16_end > left for left, right, _ in claims["required"]
        ):
            raise HTTPException(422, "필수 영역을 제외한 유효한 편집 범위가 필요합니다.")
        total_chars += end - start
        if total_chars > 2_000_000:
            raise HTTPException(422, "편집 범위 한도를 초과했습니다.")
        originals.append(text[start:end])
    session = EphemeralPseudonymSession(set(originals))
    replacements = {}
    for span, original in zip(payload.spans, originals):
        value, _ = compute_operator_replacement(
            original, span.category, forbid_partial_or_reversible=False, settings=settings, pseudo_session=session,
        )
        replacements[span.id] = value
    return CommonResponse(success=True, data=replacements, message=None)


@router.post("/export", response_model=CommonResponse)
@rate_limit("30/minute")
async def export_reviewed_text(
    response: Response,
    payload: TextExportRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    resolved = _resolve_text_policy(payload.analysis, user)
    content = reviewed_text(user["id"], payload, resolved, os.getenv("MASKING_ALLOW_PARTIAL_MANUAL_EXPORT") == "1")
    if payload.table_format:
        claims = validated_text_claims(user["id"], payload, resolved)
        if not claims.get("table_output") or claims.get("table_delimiter") not in {",", "\t"}:
            raise HTTPException(422, "표 출력 형식을 사용하려면 표를 다시 검토해 주세요.")
        source = csv.reader(io.StringIO(content, newline=""), delimiter=claims["table_delimiter"], strict=True)
        output = io.StringIO(newline="")
        writer = csv.writer(output, delimiter="," if payload.table_format == "csv" else "\t", lineterminator="\r\n")
        try:
            writer.writerows(
                [large_file_runtime.sanitize_spreadsheet_formula(cell)[0] for cell in row] for row in source
            )
        except csv.Error:
            raise HTTPException(422, "저장할 표 구조를 확인할 수 없습니다.") from None
        content = output.getvalue()
    policy = resolved["policy_v2"]
    mandatory_policy = replace(policy, rules=[rule for rule in policy.rules if rule.mandatory])
    try:
        verification = await run_in_threadpool(
            verify_masked_output, content, mandatory_policy, applied_operator=payload.analysis.operator or "category_label",
        )
    except (ValueError, TimeoutError):
        raise HTTPException(422, "저장할 결과를 검증할 수 없습니다.") from None
    if not verification["verified_clean"]:
        raise HTTPException(422, "저장할 결과에 필수 마스킹 대상이 남아 있습니다.")
    latest = await run_in_threadpool(_resolve_text_policy, payload.analysis, user)
    if text_policy_snapshot(latest) != text_policy_snapshot(resolved):
        raise HTTPException(409, "정책이 변경되었습니다. 다시 탐지하고 검토해 주세요.")
    return CommonResponse(success=True, data={"masked_text": content}, message=None)


@router.post("/mask", response_model=CommonResponse)
@rate_limit("60/minute")
async def mask_text(
    request: Request,
    response: Response,
    payload: TextMaskRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    return await _execute_text_masking(
        request,
        response,
        payload,
        user,
        include_masked_text=True,
    )


@router.post("/detect", response_model=CommonResponse)
@rate_limit("60/minute")
async def detect_text(
    request: Request,
    response: Response,
    payload: TextMaskRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    return await _execute_text_masking(
        request,
        response,
        payload,
        user,
        include_masked_text=False,
    )


@router.post("/inspect-table", response_model=CommonResponse)
@rate_limit("60/minute")
def inspect_table(
    response: Response,
    payload: TabularInspectRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    masking_policy_service.ensure_masking_policy_schema()
    if not is_tool_active("text-masking"):
        raise HTTPException(status_code=503, detail="현재 관리자에 의해 비활성화된 도구입니다.")
    resolved = masking_policy_service.resolve_effective_policy(
        user,
        include_user_defaults=payload.include_user_defaults,
        preset_ids=payload.preset_ids,
        policy_ids=payload.policy_ids,
    )
    info = large_file_runtime.inspect_tabular_text(
        payload.text,
        resolved["policy_v2"],
        delimiter=payload.delimiter,
        max_preview_rows=payload.max_preview_rows,
    )
    return CommonResponse(success=True, data=info, message=None)


@router.post("/apply-table", response_model=CommonResponse)
@rate_limit("60/minute")
def apply_table(
    response: Response,
    payload: TabularApplyRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    masking_policy_service.ensure_masking_policy_schema()
    if not is_tool_active("text-masking"):
        raise HTTPException(status_code=503, detail="현재 관리자에 의해 비활성화된 도구입니다.")
    resolved = masking_policy_service.resolve_effective_policy(
        user,
        include_user_defaults=payload.include_user_defaults,
        preset_ids=payload.preset_ids,
        policy_ids=payload.policy_ids,
        sensitivity=payload.sensitivity,
    )
    try:
        res = large_file_runtime.apply_tabular_masking_plan(
            payload.text,
            resolved["policy_v2"],
            delimiter=payload.delimiter,
            drop_columns=payload.drop_columns,
            column_operators=payload.column_operators,
            mask_all_in_columns=payload.mask_all_in_columns,
            selected_cells=payload.selected_cells,
            default_operator=payload.default_operator,
            sensitivity=payload.sensitivity,
            neutralize_formulas=True,
            column_plans=[column.model_dump() for column in payload.columns],
        )
    except (csv.Error, ValueError, TimeoutError):
        raise HTTPException(422, "표 구조 또는 마스킹 규칙을 확인해 주세요.") from None
    analysis = TextMaskRequest(
        text=payload.text, preset_ids=payload.preset_ids, policy_ids=payload.policy_ids,
        include_user_defaults=payload.include_user_defaults, sensitivity=payload.sensitivity,
        operator=payload.default_operator,
    )
    res["review_receipt"] = text_review(user["id"], analysis, resolved, res, table=True)
    record_api_run(user, "text-masking")
    return CommonResponse(success=True, data=res, message=None)
