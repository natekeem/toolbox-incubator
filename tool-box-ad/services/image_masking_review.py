"""Short-lived authorization for edits to one reviewed image."""
import hashlib
import hmac
import json
import os
import secrets
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode

from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

KEY = os.environ.get("MASKING_REVIEW_SECRET", os.environ.get("TOOLBOX_AUTH_SECRET", "")).encode() or secrets.token_bytes(32)


class EditRegion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bbox: tuple[int, int, int, int]
    shape: Literal["rectangle", "ellipse", "polygon"] = "rectangle"
    style: Literal["solid", "pattern", "label"] = "solid"
    color: str = Field(default="#000000", pattern=r"^#[0-9a-fA-F]{6}$")
    category: str = Field(default="Mask", max_length=80)
    points: list[tuple[float, float]] | None = Field(default=None, max_length=100)


class ExportReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    checked: Literal[True]
    agent: bool = False
    receipts: list[str] = Field(min_length=1, max_length=12)
    regions: list[EditRegion] = Field(max_length=2400)


def sign_review(user_id, result, crop):
    claims = {
        "sub": user_id, "image": result["image"], "version": result["policy_version"],
        "partial": result["status"] != "completed", "crop": crop, "policies": result["policy_ids"],
        "exportable": result.get("exportable", False),
        "required": [r["bbox"] for r in result["regions"] if r["mandatory"]],
        "exp": int(time.time()) + 7200,
    }
    body = urlsafe_b64encode(json.dumps(claims, separators=(",", ":")).encode())
    return (body + b"." + hmac.digest(KEY, body, "sha256").hex().encode()).decode()


def review_claims(receipt, user_id):
    body, separator, signature = receipt.encode().partition(b".")
    expected = hmac.digest(KEY, body, "sha256").hex().encode()
    if not separator or not hmac.compare_digest(signature, expected):
        raise ValueError("invalid receipt")
    claims = json.loads(urlsafe_b64decode(body))
    if claims["sub"] != user_id or claims["exp"] < time.time():
        raise ValueError("receipt does not match current user")
    return claims


def validated_review(review, user_id, raw, allow_partial):
    items = [review_claims(receipt, user_id) for receipt in review.receipts]
    base = items[0]
    image = base["image"]
    if base["crop"] or (base["partial"] and (review.agent or not allow_partial)):
        raise ValueError("complete analysis or manual partial export permission required")
    if hashlib.sha256(raw).hexdigest() != image["sha256"]:
        raise ValueError("image changed")
    for claim in items:
        if (claim["sub"] != user_id or claim["exp"] < time.time() or claim["image"] != image
                or claim["version"] != base["version"] or not claim.get("exportable")):
            raise ValueError("receipt does not match current image")
    paint_area = 0
    for region in review.regions:
        x, y, right, bottom = region.bbox
        if not (0 <= x < right <= image["width"] and 0 <= y < bottom <= image["height"]):
            raise ValueError("invalid mask geometry")
        paint_area += (right-x) * (bottom-y)
        if paint_area > image["width"] * image["height"] * 12:
            raise ValueError("mask area exceeds rendering budget")
        if region.points and (len(region.points) < 3 or any(
                not 0 <= point <= 1 for vertex in region.points for point in vertex)):
            raise ValueError("invalid polygon")
    boxes = [r.bbox for r in review.regions if r.shape == "rectangle"]
    for claim in items:
        for x, y, right, bottom in claim["required"]:
            if not any(a <= x and b <= y and c >= right and d >= bottom for a, b, c, d in boxes):
                raise ValueError("a mandatory mask is missing")
    return [r.model_dump() for r in review.regions], base["policies"], base["version"]
