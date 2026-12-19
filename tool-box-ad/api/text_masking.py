"""AI Text Masking Router (`/api/text-masking`).

Executes directly inside ToolBox Backend (does NOT call LiteIDP).
Security invariants:
- SSO authentication (`Depends(get_current_user)`) and `is_tool_active("text-masking")` feature flag guard
- Never logs or persists user input text, detections, or masked output
- `Cache-Control: no-store` on every response
- `requires_review=True` always; `partial` or HTTP errors block automated release
"""
from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from core.auth_dev import get_current_user
from core.rate_limit import rate_limit
from core.stats import record_api_run
from models.text_masking import TabularApplyRequest, TabularInspectRequest, TextMaskRequest
from models.toolbox import CommonResponse
from services import large_file_runtime, masking_policy_service, text_masking_service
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


async def _execute_text_masking(
    request: Request,
    response: Response,
    payload: TextMaskRequest,
    user: Dict[str, str],
    *,
    include_masked_text: bool,
) -> CommonResponse:
    response.headers["Cache-Control"] = "no-store"
    masking_policy_service.ensure_masking_policy_schema()
    if not is_tool_active("text-masking"):
        raise HTTPException(status_code=503, detail="현재 관리자에 의해 비활성화된 도구입니다.")

    resolved = masking_policy_service.resolve_effective_policy(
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

    record_api_run(user, "text-masking")
    return CommonResponse(success=True, data=result, message=None)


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
        neutralize_formulas=payload.neutralize_formulas,
    )
    record_api_run(user, "text-masking")
    return CommonResponse(success=True, data=res, message=None)
