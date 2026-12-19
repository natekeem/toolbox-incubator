"""Authenticated Image Masking proxy. No image content is persisted or logged."""
from __future__ import annotations

import os
import hashlib
from typing import Dict, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from core.auth_dev import get_current_user
from core.stats import record_api_run
from models.toolbox import CommonResponse
from services.tool_registry_service import is_tool_active
from services.masking_policy_service import PolicyResolver, PRESET_MAP

router = APIRouter(prefix="/api/image-masking", tags=["Image Masking"])
MAX_BYTES = 12 * 1024 * 1024
MAX_BODY = MAX_BYTES + 128 * 1024


async def read_upload(request):
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        raise HTTPException(415, "Multipart form required")

    async def bounded_stream():
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_BODY:
                raise HTTPException(413, "Upload too large")
            yield chunk

    parser = MultiPartParser(request.headers, bounded_stream(), max_files=1, max_fields=1)
    parser.spool_max_size = MAX_BODY
    try:
        form = await parser.parse()
    except (ValueError, MultiPartException):
        raise HTTPException(422, "Invalid multipart upload") from None
    try:
        file, option = form.get("file"), form.get("policy_id")
        if not isinstance(file, UploadFile) or not isinstance(option, str) or not (0 < len(option.strip()) <= 150):
            raise HTTPException(422, "Image and shared policy ID required")
        if file.size > MAX_BYTES:
            raise HTTPException(413, "Image too large")
        if file.content_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise HTTPException(415, "Unsupported image type")
        return await file.read(), file.content_type, option.strip()
    finally:
        await form.close()


class ImageInfo(BaseModel):
    model_config = ConfigDict(strict=True)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    sha256: str
    coordinate_system: Literal["pixel_xyxy_exclusive"]


def resolve_option(user, option):
    resolver = PolicyResolver()
    if option == "policy.default":
        return resolver.resolve_wire_json(user, include_user_defaults=True)
    if option == "preset.semi-all-bundle":
        return resolver.resolve_wire_json(user, preset_ids=list(PRESET_MAP), include_user_defaults=True)
    if option in PRESET_MAP:
        return resolver.resolve_wire_json(user, preset_ids=[option])
    return resolver.resolve_wire_json(user, policy_ids=[option])


class Region(BaseModel):
    model_config = ConfigDict(strict=True)
    id: str
    category: str
    bbox: list[int] = Field(min_length=4, max_length=4)
    sources: list[str]
    rule_ids: list[str]


class Detection(BaseModel):
    status: Literal["completed", "partial"]
    requires_review: Literal[True]
    image: ImageInfo
    regions: list[Region]
    warnings: list[str]


def checked_result(payload, raw, include_png):
    data = Detection.model_validate(payload)
    info = data.image
    if (payload.get("requires_review") is not True or info.sha256 != hashlib.sha256(raw).hexdigest()
            or info.width * info.height > 12_000_000 or len({r.id for r in data.regions}) != len(data.regions)
            or (data.warnings and data.status != "partial")):
        raise ValueError("inconsistent detection")
    for region in data.regions:
        x, y, right, bottom = region.bbox
        if not (0 <= x < right <= info.width and 0 <= y < bottom <= info.height):
            raise ValueError("invalid coordinates")
    result = data.model_dump()
    if include_png:
        result["masked_image_base64"] = payload["masked_image_base64"]
    return result


@router.post("/detect", response_model=CommonResponse)
@router.post("/mask", response_model=CommonResponse)
async def mask_image(
    request: Request,
    user: Dict[str, str] = Depends(get_current_user),
):
    if not is_tool_active("image-masking"):
        raise HTTPException(503, "Image Masking is unavailable")
    raw, media_type, option = await read_upload(request)
    policy = await run_in_threadpool(resolve_option, user, option)
    base = os.environ.get("LITEIDP_MASKING_URL", "").rstrip("/")
    key = os.environ.get("LITEIDP_MASKING_API_KEY", "")
    endpoint = urlsplit(base)
    if not key or not (endpoint.scheme == "https" or (
        endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
    )) or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:
        raise HTTPException(503, "Masking upstream is not configured")
    try:
        include_png = request.url.path.endswith("/mask")
        suffix = "" if include_png else "/detect"
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0), trust_env=False, follow_redirects=False) as client:
            response = await client.post(
                f"{base}/utils/image_masking{suffix}",
                headers={"Authorization": f"Bearer {key}"},
                files={"file": ("upload", raw, media_type)},
                data={"policy": policy},
            )
        if response.status_code in (413, 422):
            raise HTTPException(response.status_code, "이미지 또는 정책을 처리할 수 없습니다.")
        response.raise_for_status()
        result = checked_result(response.json(), raw, include_png)
    except (httpx.HTTPError, ValueError, KeyError):
        raise HTTPException(502, "Image masking failed") from None
    try:
        record_api_run(user, "image-masking")
    except Exception:
        pass
    return JSONResponse(CommonResponse(data=result).model_dump(), headers={"Cache-Control": "no-store"})
