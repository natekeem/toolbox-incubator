import hashlib
import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api import image_masking


@pytest.fixture
def client(monkeypatch, tmp_path):
    from core.auth_dev import get_current_user
    app = FastAPI()
    app.include_router(image_masking.router)
    app.dependency_overrides[get_current_user] = lambda: {"id": "test"}
    monkeypatch.setattr(image_masking, "is_tool_active", lambda _: True)
    monkeypatch.setattr(image_masking, "record_api_run", lambda *_: None)
    monkeypatch.setenv("LITEIDP_MASKING_URL", "https://mock.example")
    monkeypatch.setenv("LITEIDP_MASKING_SHARED_CORE", "0")
    monkeypatch.setenv("LITEIDP_MASKING_API_KEY", "mock-key")
    monkeypatch.setenv("TOOLBOX_SQLITE_PATH", str(tmp_path / "registry.sqlite"))
    return TestClient(app)


@pytest.mark.parametrize(("options", "enabled"), [
    (["policy.default"], True),
    (["policy.mandatory"], False),
    (["preset.biz-finance-proof"], False),
    (["group.business"], False),
    (["preset.semi-all-bundle"], True),
    (["policy.default", "preset.biz-finance-proof"], True),
])
def test_selection_controls_default_pii(client, monkeypatch, options, enabled):
    monkeypatch.setenv("LITEIDP_MASKING_SHARED_CORE", "1")
    _, shared_policy = image_masking.resolve_option({"id": "test"}, options)
    assert shared_policy["enable_default_pii"] is enabled
    if set(options) & {"preset.biz-finance-proof", "group.business", "preset.semi-all-bundle"}:
        assert shared_policy["rules"]


def test_proxy_success(client, monkeypatch):
    raw = b"synthetic-image"
    async def fake_post(self, url, **kwargs):
        assert json.loads(kwargs["data"]["policy"])["version"] == "1.0"
        assert kwargs["files"]["file"][1] == raw
        return httpx.Response(200, json={"status": "completed", "requires_review": True,
            "image": {"width": 1, "height": 1, "coordinate_system": "pixel_xyxy_exclusive", "sha256": hashlib.sha256(raw).hexdigest()},
            "regions": [], "warnings": []}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = client.post("/api/image-masking/detect", files={"file": ("x.png", raw, "image/png")}, data={"policy_id": "policy.default"})
    assert result.status_code == 200
    assert result.json()["data"]["requires_review"] is True
    assert result.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("invalid", [False, True])
def test_ocr_review_geometry_only(invalid):
    raw = b"synthetic-image"
    box = [0, 0, 3 if invalid else 2, 2]
    payload = {
        "status": "completed", "requires_review": True,
        "image": {"width": 2, "height": 2, "coordinate_system": "pixel_xyxy_exclusive",
                  "sha256": hashlib.sha256(raw).hexdigest()},
        "regions": [], "warnings": [],
        "ocr_blocks": [{"id": 1, "bbox": box, "confidence": 0.9, "kind": "word", "text": "private"}],
    }
    if invalid:
        with pytest.raises(ValueError, match="invalid coordinates"):
            image_masking.checked_result(payload, raw, False)
    else:
        assert image_masking.checked_result(payload, raw, False)["ocr_blocks"] == [
            {"id": 1, "bbox": box, "confidence": 0.9, "kind": "word"},
        ]
        assert image_masking.checked_result(payload, raw, False, include_ocr_text=True)["ocr_blocks"][0]["text"] == "private"


def test_rejects_oversize(client):
    result = client.post("/api/image-masking/mask", files={"file": ("x.png", b"x" * (image_masking.MAX_BYTES + 1), "image/png")}, data={"policy_id": "policy.default"})
    assert result.status_code == 413


def test_rejects_upstream_without_review(client, monkeypatch):
    async def fake_post(self, url, **kwargs):
        return httpx.Response(200, json={"status": "completed", "requires_review": False}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    result = client.post("/api/image-masking/mask", files={"file": ("x.png", b"x", "image/png")}, data={"policy_id": "policy.default"})
    assert result.status_code == 502


@pytest.mark.parametrize("change", ["coordinate_system", "sha256", "bbox", "duplicate"])
def test_rejects_mismatched_detection(change):
    raw = b"fixture"
    region = {"bbox": [1, 1, 4, 4], "id": "one", "category": "sample", "sources": [], "rule_ids": []}
    info = {"width": 4, "height": 4, "sha256": hashlib.sha256(raw).hexdigest(),
            "coordinate_system": "pixel_xyxy_exclusive"}
    result = {"image": info, "regions": [region], "status": "completed", "warnings": [], "requires_review": True}
    if change in info:
        info[change] = "mismatch"
    elif change == "duplicate":
        result["regions"].append(region)
    else:
        region["bbox"][2] = 5
    with pytest.raises(ValueError):
        image_masking.checked_result(result, raw, False)


def test_server_requires_full_mandatory_coverage_and_same_user():
    from services.image_masking_review import ExportReview, sign_review, validated_review

    raw = b"synthetic"
    result = {"image": {"sha256": hashlib.sha256(raw).hexdigest(), "width": 20, "height": 20},
              "policy_version": "test", "policy_ids": ["policy.default"], "status": "completed", "exportable": True,
              "regions": [{"bbox": [1, 1, 10, 10], "mandatory": True}]}
    token = sign_review("owner", result, None)
    review = ExportReview(checked=True, receipts=[token], regions=[{"bbox": [0, 0, 12, 12]}])
    assert validated_review(review, "owner", raw, False)[2] == "test"
    with pytest.raises(ValueError):
        validated_review(review, "different-user", raw, False)
    with pytest.raises(ValueError):
        validated_review(review, "owner", raw + b"changed", False)
    with pytest.raises(ValueError):
        validated_review(review.model_copy(update={"regions": []}), "owner", raw, False)
    result["status"] = "partial"
    partial = review.model_copy(update={"receipts": [sign_review("owner", result, None)]})
    with pytest.raises(ValueError):
        validated_review(partial, "owner", raw, False)
    assert validated_review(partial, "owner", raw, True)[2] == "test"


def test_unreachable_liteidp_is_retryable(client, monkeypatch):
    import socket

    with socket.socket() as endpoint:
        endpoint.bind(("127.0.0.1", 0))
        monkeypatch.setenv("LITEIDP_MASKING_URL", f"http://127.0.0.1:{endpoint.getsockname()[1]}")
        response = client.post("/api/image-masking/detect",
            files={"file": ("x.png", b"x", "image/png")}, data={"policy_id": "policy.default"})
    assert response.status_code == 503 and response.headers["Retry-After"] == "2"
