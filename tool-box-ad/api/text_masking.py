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
from models.text_masking import TextMaskRequest
from models.toolbox import CommonResponse
from services import masking_policy_service, text_masking_service
from services.tool_registry_service import is_tool_active

router = APIRouter(prefix="/api/text-masking", tags=["Text Masking"])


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
    )

    injected_provider = getattr(request.app.state, "text_semantic_provider", None)

    try:
        result = await text_masking_service.run_text_masking(
            payload.text,
            resolved["policy"],
            include_masked_text=include_masked_text,
            mask_style=payload.mask_style,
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
