"""Authenticated Image Masking proxy. No image content is persisted or logged."""
from __future__ import annotations

import os
import hashlib
import json
from typing import Dict, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.requests import ClientDisconnect
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response

from core.auth_dev import get_current_user
from core.stats import record_api_run
from models.toolbox import CommonResponse
from services.tool_registry_service import is_tool_active
from services.masking_policy_service import (
    PolicyResolver, PRESET_MAP, get_user_policy, list_shared_policies, list_user_policies,
)
from services.image_learning_adapter import record_image_feedback
from services.image_masking_admission import ImageAdmission
from services.image_masking_review import ExportReview, review_claims, sign_review, validated_review

router = APIRouter(prefix="/api/image-masking", tags=["Image Masking"])
MAX_BYTES = int(os.getenv("MASKING_MAX_BYTES", str(20 * 1024 * 1024)))
MAX_PIXELS = int(os.getenv("MASKING_MAX_PIXELS", "12000000"))
MAX_BATCH_BYTES = int(os.getenv("MASKING_MAX_BATCH_BYTES", str(50 * 1024 * 1024)))
MAX_BATCH_FILES = max(1, min(5, int(os.getenv("MASKING_MAX_BATCH_FILES", "5"))))
GATEWAY_WORKERS = max(1, min(int(os.getenv("MASKING_GATEWAY_CONCURRENCY", "2")),
                             int(os.getenv("MASKING_UPSTREAM_CONCURRENCY", "2"))))
QUEUE_TIMEOUT = max(1, int(os.getenv("MASKING_QUEUE_TIMEOUT_SECONDS", "25")))
MAX_BODY = MAX_BYTES + 2 * 1024 * 1024


class UploadLimit(MultiPartException):
    pass


def admission(request):
    app = request.app
    if not hasattr(app.state, "image_admission"):
        app.state.image_admission = ImageAdmission(
            GATEWAY_WORKERS, max(0, int(os.getenv("MASKING_QUEUE_SIZE", "8"))),
            max(1, int(os.getenv("MASKING_USER_REQUEST_LIMIT", "5"))),
            max(1, int(os.getenv("MASKING_USER_ACTIVE_LIMIT", "1"))), QUEUE_TIMEOUT,
        )
    return app.state.image_admission


async def read_upload(request, export=False):
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        raise HTTPException(415, "Multipart form required")

    async def bounded_stream():
        size = 0
        try:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_BODY:
                    raise UploadLimit("Upload too large")
                yield chunk
        except ClientDisconnect:
            raise UploadLimit("Image request cancelled") from None

    parser = MultiPartParser(request.headers, bounded_stream(), max_files=1, max_fields=12, max_part_size=1024 * 1024)
    parser.spool_max_size = MAX_BODY
    try:
        form = await parser.parse()
    except UploadLimit as error:
        message = str(error)
        raise HTTPException(499 if message.endswith("cancelled") else 413, message) from None
    except (ValueError, MultiPartException):
        raise HTTPException(422, "Invalid multipart upload") from None
    try:
        file = form.get("file")
        if export:
            if not isinstance(file, UploadFile) or file.size > MAX_BYTES:
                raise HTTPException(413, "Image too large or missing")
            if file.content_type not in {"image/png", "image/jpeg", "image/webp"}:
                raise HTTPException(415, "Unsupported image type")
            return await file.read(), file.content_type, form.get("review")
        options = form.getlist("policy_id")
        if (not isinstance(file, UploadFile) or not 1 <= len(options) <= 8
                or any(not isinstance(o, str) or not 0 < len(o.strip()) <= 150 for o in options)):
            raise HTTPException(422, "Image and shared policy ID required")
        if file.size > MAX_BYTES:
            raise HTTPException(413, "Image too large")
        if file.content_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise HTTPException(415, "Unsupported image type")
        settings = form.get("settings", "{}")
        if not isinstance(settings, str) or len(settings) > 1000:
            raise HTTPException(422, "Invalid image settings")
        try:
            settings = ImageSettings.model_validate_json(settings).model_dump_json(exclude_defaults=True)
        except ValueError:
            raise HTTPException(422, "Invalid image settings") from None
        return await file.read(), file.content_type, [o.strip() for o in options], settings, form.get("policy_version")
    finally:
        await form.close()


class ImageSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["legacy", "fast", "balanced", "semantic"] = "legacy"
    sensitivity: Literal["low", "normal", "high"] = "normal"
    vision: bool = False
    medical_layout: bool = False
    codes: bool = False
    include_ocr_text: bool = False
    crop: list[int] | None = Field(default=None, min_length=4, max_length=4)


class ImageInfo(BaseModel):
    model_config = ConfigDict(strict=True)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    sha256: str
    coordinate_system: Literal["pixel_xyxy_exclusive"]


def resolve_option(user, option):
    options = list(dict.fromkeys([option] if isinstance(option, str) else option))
    bundle = "preset.semi-all-bundle" in options
    groups = {"group.business": "business", "group.semiconductor": "semiconductor"}
    chosen_groups = {groups[item] for item in options if item in groups}
    presets = [key for key, preset in PRESET_MAP.items()
               if bundle or key in options or preset["group"] in chosen_groups]
    saved_groups = {"group.personal": list_user_policies, "group.corporate_shared": list_shared_policies}
    reserved = {"policy.default", "policy.mandatory", "preset.semi-all-bundle", *PRESET_MAP, *groups, *saved_groups}
    selected_policies = [item for item in options if item not in reserved]
    for key, list_policies in saved_groups.items():
        if key in options:
            selected_policies.extend(policy["id"] for policy in list_policies(user) if policy["enabled"])
    enable_defaults = bundle or "policy.default" in options
    resolved = PolicyResolver().resolve_full(
        user, preset_ids=presets, policy_ids=list(dict.fromkeys(selected_policies)),
        include_user_defaults=enable_defaults,
        enable_default_pii=enable_defaults,
    )
    use_shared = os.getenv("LITEIDP_MASKING_SHARED_CORE", "1") == "1"
    if not use_shared and any(rule.mandatory for rule in resolved["policy_v2"].rules):
        raise HTTPException(422, "공통 필수 정책은 Shared Core 호환 LiteIDP에서만 처리할 수 있습니다.")
    if not use_shared and not enable_defaults:
        raise HTTPException(422, "기본 보안 정책을 해제하려면 Shared Core 호환 LiteIDP가 필요합니다.")
    v2 = resolved["policy_v2_dict"] if use_shared else None
    return resolved["policy_json"], v2


class Region(BaseModel):
    model_config = ConfigDict(strict=True)
    id: str
    category: str
    bbox: list[int] = Field(min_length=4, max_length=4)
    sources: list[str]
    rule_ids: list[str]
    block_group: int | None = None
    ocr_confidence: float | None = Field(default=None, ge=0, le=1)
    coverage: Literal["ocr_block", "vision_box", "code_box"] = "ocr_block"
    polygon: list[list[float]] | None = None
    mandatory: bool = False
    confidence_type: str | None = None
    confidence_score: float | None = Field(default=None, ge=0, le=1)


class OCRGeometry(BaseModel):
    model_config = ConfigDict(strict=True)
    id: int = Field(ge=0)
    bbox: list[int] = Field(min_length=4, max_length=4)
    confidence: float = Field(ge=0, le=1)
    kind: Literal["word", "block"] = "block"
    text: str | None = Field(default=None, max_length=512)


class Detection(BaseModel):
    status: Literal["completed", "partial"]
    requires_review: Literal[True]
    image: ImageInfo
    regions: list[Region]
    ocr_blocks: list[OCRGeometry] = Field(default_factory=list, max_length=2000)
    warnings: list[str]
    elapsed_ms: int | None = None
    ocr_ms: int | None = None
    decode_ms: int | None = None
    rules_ms: int | None = None
    render_ms: int | None = None
    base64_ms: int | None = None


def checked_result(payload, raw, include_png, digest=None, include_ocr_text=False):
    data = Detection.model_validate(payload)
    info = data.image
    if (payload.get("requires_review") is not True or info.sha256 != (digest or hashlib.sha256(raw).hexdigest())
            or info.width * info.height > MAX_PIXELS or len({r.id for r in data.regions}) != len(data.regions)
            or len({block.id for block in data.ocr_blocks}) != len(data.ocr_blocks)
            or (data.warnings and data.status != "partial")):
        raise ValueError("inconsistent detection")
    for box in [*data.regions, *data.ocr_blocks]:
        x, y, right, bottom = box.bbox
        if not (0 <= x < right <= info.width and 0 <= y < bottom <= info.height):
            raise ValueError("invalid coordinates")
    result = data.model_dump()
    for block in result["ocr_blocks"]:
        if not include_ocr_text or block["text"] is None:
            block.pop("text", None)
    if include_png:
        result["masked_image_base64"] = payload["masked_image_base64"]
    return result


@router.get("/capabilities")
async def capabilities(request: Request, user: Dict[str, str] = Depends(get_current_user)):
    llm = bool(os.getenv("MASKING_LLM_BASE_URL"))
    return {"max_file_bytes": MAX_BYTES, "max_batch_bytes": MAX_BATCH_BYTES, "max_files": MAX_BATCH_FILES,
            "max_pixels": MAX_PIXELS, "feedback": True,
            "text_llm": llm and bool(os.getenv("MASKING_TEXT_MODEL")),
            "vision_llm": llm and bool(os.getenv("MASKING_VISION_MODEL"))}


@router.get("/ready")
async def readiness(user: Dict[str, str] = Depends(get_current_user)):
    base, key = upstream()
    try:
        async with httpx.AsyncClient(timeout=3, trust_env=False, follow_redirects=False) as client:
            response = await client.get(f"{base}/ready", headers={"Authorization": f"Bearer {key}"})
        data = response.json()
        state = data["state"]
        if state not in {"ready", "lazy", "warming", "failed"}:
            raise ValueError("invalid OCR status")
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return JSONResponse({"state": "unavailable"}, 503, headers={"Retry-After": "2", "Cache-Control": "no-store"})
    payload = {key: data.get(key) for key in ("state", "init_ms", "warmup_ms")}
    return JSONResponse(payload, status_code=200 if state in {"ready", "lazy"} else 503,
                        headers={"Cache-Control": "no-store"})


@router.get("/status/{job_id}")
async def job_status(job_id: str, request: Request, user: Dict[str, str] = Depends(get_current_user)):
    status = admission(request).status(user["id"], job_id)
    if status is None:
        raise HTTPException(404, "Image job not found")
    return JSONResponse(status, headers={"Cache-Control": "no-store"})


@router.post("/detect", response_model=CommonResponse)
@router.post("/mask", response_model=CommonResponse)
async def mask_image(
    request: Request,
    user: Dict[str, str] = Depends(get_current_user),
):
    if not is_tool_active("image-masking"):
        raise HTTPException(503, "Image Masking is unavailable")
    queue = admission(request)
    async with queue.upload(user["id"], request.headers.get("X-Image-Job")) as job:
        raw, media_type, options, settings, expected_version = await read_upload(request)
        policy, v2 = await run_in_threadpool(resolve_option, user, options)
        version = policy_digest(policy, v2)
        if expected_version and version != expected_version:
            raise HTTPException(409, "정책이 변경되었습니다. 전체 탐지를 다시 실행하세요.")
        digest = hashlib.sha256(raw).hexdigest()
        await queue.wait(job, request, (request.url.path, digest, version, settings))
        return await process_image(request, user, raw, media_type, options, settings, policy, v2, version, job.wait_ms, digest)


async def process_image(request, user, raw, media_type, options, settings, policy, v2, version, wait_ms, digest):
    base, key = upstream()
    try:
        legacy_mask = request.url.path.endswith("/mask")
        suffix = "/detect"
        fields = {"policy": policy, "settings": settings}
        if v2 is not None:
            fields["effective_policy"] = json.dumps(v2, ensure_ascii=False, separators=(",", ":"))
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0), trust_env=False, follow_redirects=False) as client:
            response = await client.post(
                f"{base}/utils/image_masking{suffix}",
                headers={"Authorization": f"Bearer {key}"},
                files={"file": ("upload", raw, media_type)},
                data=fields,
            )
        if response.status_code in (429, 503):
            raise HTTPException(response.status_code, "LiteIDP에서 이미지를 처리할 수 없습니다. 다시 시도하세요.",
                                headers={"Retry-After": response.headers.get("Retry-After", "2")})
        if response.status_code in (413, 415, 422):
            raise HTTPException(response.status_code, "이미지 또는 정책을 처리할 수 없습니다.")
        response.raise_for_status()
        payload = response.json()
        if v2 is not None and payload.get("effective_policy_digest") != policy_digest(policy, v2):
            raise ValueError("Shared Core policy application not confirmed")
        result = checked_result(payload, raw, False, digest, json.loads(settings).get("include_ocr_text", False))
        crop = json.loads(settings).get("crop")
        mandatory_semantic = v2 is not None and any(rule.get("mandatory") and rule["type"] == "semantic" for rule in v2["rules"])
        warnings = set(result["warnings"])
        unavailable = (crop is None and "no_ocr_blocks" in warnings) or (mandatory_semantic and any(
            warning.startswith(("text_llm_", "semantic_detection_")) for warning in warnings
        ))
        exportable = v2 is not None and not unavailable
        result.update(policy_version=version, policy_ids=options, queue_ms=wait_ms, exportable=exportable,
                      partial_export_allowed=exportable and os.getenv("MASKING_ALLOW_PARTIAL_MANUAL_EXPORT") == "1")
        if legacy_mask and result["status"] == "partial":
            raise HTTPException(409, "Partial detection requires manual review")
        result["review_receipt"] = sign_review(user["id"], result, crop)
    except httpx.RequestError:
        raise HTTPException(503, "LiteIDP에 연결할 수 없습니다.", headers={"Retry-After": "2"}) from None
    except (httpx.HTTPStatusError, ValueError, KeyError):
        raise HTTPException(502, "Image masking failed") from None
    try:
        record_api_run(user, "image-masking")
    except Exception:
        pass
    return JSONResponse(CommonResponse(data=result).model_dump(), headers={"Cache-Control": "no-store", "X-Masking-Queue-Ms": str(wait_ms)})


def policy_digest(policy, v2=None):
    wire = v2 if v2 is not None else json.loads(policy)
    return hashlib.sha256(json.dumps(wire, sort_keys=True).encode()).hexdigest()


def upstream():
    base = os.environ.get("LITEIDP_MASKING_URL", "").rstrip("/")
    key = os.environ.get("LITEIDP_MASKING_API_KEY", "")
    endpoint = urlsplit(base)
    if not key or not (endpoint.scheme == "https" or (
        endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
    )) or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:
        raise HTTPException(503, "Masking upstream is not configured")
    return base, key


@router.post("/export")
async def export_image(request: Request, user: Dict[str, str] = Depends(get_current_user)):
    if not is_tool_active("image-masking"):
        raise HTTPException(503, "Image Masking is unavailable")
    queue = admission(request)
    async with queue.upload(user["id"], request.headers.get("X-Image-Job")) as job:
        raw, media_type, submitted = await read_upload(request, export=True)
        try:
            review = ExportReview.model_validate_json(submitted)
            plan, policy_ids, version = validated_review(review, user["id"], raw, os.getenv("MASKING_ALLOW_PARTIAL_MANUAL_EXPORT") == "1")
        except (ValueError, TypeError):
            raise HTTPException(422, "검토 정보가 만료되었거나 필수 영역이 가려지지 않았습니다.") from None
        policy, v2 = await run_in_threadpool(resolve_option, user, policy_ids)
        if policy_digest(policy, v2) != version:
            raise HTTPException(409, "정책이 변경되었습니다. 이미지를 다시 탐지하세요.")
        await queue.wait(job, request, (request.url.path, hashlib.sha256(raw).hexdigest(), json.dumps(plan)))
        base, key = upstream()
        try:
            async with httpx.AsyncClient(timeout=90, trust_env=False, follow_redirects=False) as client:
                response = await client.post(f"{base}/utils/image_masking/render",
                    headers={"Authorization": f"Bearer {key}"}, files={"file": ("upload", raw, media_type)},
                    data={"plan": json.dumps(plan, ensure_ascii=False)})
            response.raise_for_status()
            if not response.content.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("invalid PNG")
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, "마스킹 PNG를 저장하지 못했습니다.") from None
        latest_policy, latest_v2 = await run_in_threadpool(resolve_option, user, policy_ids)
        if policy_digest(latest_policy, latest_v2) != version:
            raise HTTPException(409, "정책이 변경되었습니다. 이미지를 다시 탐지하세요.")
        return Response(response.content, media_type="image/png", headers={"Cache-Control": "no-store"})


class LayoutFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event: Literal["missed", "false_positive", "resized", "added", "deleted", "recategorized", "repeated_miss", "repeated_value", "layout", "ocr_error"]
    review_receipt: str = Field(max_length=250000)
    category: str | None = Field(default=None, max_length=80)
    pattern: Literal["reference_code", "account"] | None = None
    policy_id: str | None = Field(default=None, max_length=64)
    rule_ids: list[str] = Field(default_factory=list, max_length=20)
    grid_cell: tuple[int, int] | None = None


@router.post("/feedback")
async def submit_feedback(feedback: LayoutFeedback, request: Request, user: Dict[str, str] = Depends(get_current_user)):
    import re

    try:
        claims = review_claims(feedback.review_receipt, user["id"])
    except (ValueError, KeyError):
        raise HTTPException(422, "검토 정보가 만료됐습니다. 이미지를 다시 탐지하세요.") from None
    policy, v2 = await run_in_threadpool(resolve_option, user, claims["policies"])
    if policy_digest(policy, v2) != claims["version"]:
        raise HTTPException(409, "정책이 변경되었습니다. 이미지를 다시 탐지하세요.")
    if feedback.policy_id:
        if feedback.policy_id not in claims["policies"]:
            raise HTTPException(403, "검토에 사용한 개인 정책만 연결할 수 있습니다.")
        saved = await run_in_threadpool(get_user_policy, feedback.policy_id, user)
        if saved["owner_id"] != user["id"] or saved.get("scope") == "corporate_mandatory":
            raise HTTPException(403, "개인 정책만 연결할 수 있습니다.")
    if (any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", rid) for rid in feedback.rule_ids)
            or (feedback.grid_cell and not all(0 <= c <= 4 for c in feedback.grid_cell))):
        raise HTTPException(422, "Invalid feedback fields")
    result = await run_in_threadpool(record_image_feedback, user, feedback.model_dump(exclude={"review_receipt"}), claims)
    return JSONResponse({"saved": True, "candidate_created": result["candidate"] is not None},
                        headers={"Cache-Control": "no-store"})
