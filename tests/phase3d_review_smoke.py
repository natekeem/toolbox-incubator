"""Independent normal-path review against the dedicated Phase 3D loopback stack.

Outputs status/count evidence only. Inputs are synthetic and the review platform uses an isolated DB.
"""
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
from unittest.mock import patch
from uuid import uuid4

import httpx
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
from playwright.sync_api import expect, sync_playwright

from image_masking_fixture import BASE, ROOT, document

OUT = ROOT / ".local-runtime/phase3d-review/smoke"
LABEL = "REVIEW-CODE-37"
RULE = "review.synthetic.approved"
EMAIL = "reviewer@example.test"


def logged_in(stack, user):
    client = stack.enter_context(httpx.Client(base_url=BASE, trust_env=False, timeout=100))
    client.post("/api/auth/dev-login", json={"user_id": user}).raise_for_status()
    return client


def data(response):
    response.raise_for_status()
    return response.json()["data"]


def image(text):
    img = Image.new("RGB", (1000, 310), "white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 70), text, fill="black", font=ImageFont.truetype("malgun.ttf", 58))
    buffer = io.BytesIO()
    tags = PngImagePlugin.PngInfo()
    tags.add_text("Comment", "Synthetic input metadata")
    img.save(buffer, "PNG", pnginfo=tags)
    return buffer.getvalue()


def api_review():
    with ExitStack() as stack:
        bare = stack.enter_context(httpx.Client(base_url=BASE, trust_env=False, timeout=30))
        admin = logged_in(stack, "admin")
        employee = logged_in(stack, "user1")
        coworker = logged_in(stack, "user2")
        unauth = {route: bare.get(route).status_code for route in (
            "/api/image-masking/capabilities", "/api/text-masking/capabilities", "/api/masking-policies",
        )}
        assert set(unauth.values()) == {401}
        image_caps = employee.get("/api/image-masking/capabilities").json()
        text_caps = data(employee.get("/api/text-masking/capabilities"))
        assert image_caps["text_llm"] is False and image_caps["vision_llm"] is False
        personal = data(employee.post("/api/masking-policies", json={"title": "Synthetic phase3d " + uuid4().hex[:6]}))
        policy_restricted = coworker.get("/api/masking-policies/" + personal["id"]).status_code
        assert policy_restricted in (403,404)
        employee.delete("/api/masking-policies/" + personal["id"]).raise_for_status()

        create = {"title": "Synthetic company rule " + uuid4().hex[:6], "scope": "corporate_mandatory",
            "rules_v2": [{"id": RULE, "type": "keyword", "category": "review_code", "values": [LABEL]}]}
        regular_admin_action = employee.post("/api/masking-policies", json=create).status_code
        assert regular_admin_action == 403
        policy = data(admin.post("/api/masking-policies", json=create))
        try:
            resolved = data(employee.post("/api/masking-policies/resolve", json={}))
            text = data(employee.post("/api/text-masking/mask", json={"text": LABEL, "detection_mode": "balanced"}))
            image_source = image(LABEL)
            detection_reply = employee.post("/api/image-masking/detect",
                files={"file": ("upload", image_source, "image/png")},
                data={"policy_id": "policy.default", "settings": '{"mode":"balanced"}'})
            found = data(detection_reply)
            approved_in_text = next(hit for hit in text["detections"] if RULE in hit["rule_ids"])
            approved_in_image = next(hit for hit in found["regions"] if RULE in hit["rule_ids"])
            compiled = next(rule for rule in resolved["policy"]["rules"] if rule["id"] == RULE)
            assert approved_in_text["mandatory"] is True
            assert detection_reply.headers["Cache-Control"] == "no-store"
            assert LABEL not in detection_reply.text and LABEL not in text["masked_text"]
            export = employee.post("/api/image-masking/export", files={"file": ("upload", image_source, "image/png")},
                data={"review": json.dumps({"checked": True, "receipts": [found["review_receipt"]],
                                             "regions": [dict(bbox=hit["bbox"]) for hit in found["regions"]]})})
            export.raise_for_status()
            with Image.open(io.BytesIO(export.content)) as png:
                assert png.mode == "RGB" and not png.getexif() and not png.text
                assert png.crop(approved_in_image["bbox"]).getextrema() == ((0,0), (0,0), (0,0))
            approved = {"text_mandatory": approved_in_text["mandatory"], "image_mandatory": approved_in_image["mandatory"],
                        "wire_has_mandatory": "mandatory" in compiled, "image_export_status": export.status_code,
                        "image_no_source_text_or_metadata": True}
        finally:
            admin.delete("/api/masking-policies/" + policy["id"]).raise_for_status()

        text_missing = data(employee.post("/api/text-masking/detect",
            json={"text": "Synthetic contact " + EMAIL, "detection_mode": "ai_precision"}))
        files = {"file": ("upload", document(), "image/png")}
        fields = {"policy_id": "policy.default", "settings": '{"mode":"semantic"}'}
        image_missing = data(employee.post("/api/image-masking/detect", files=files, data=fields))
        image_cli_status = employee.post("/api/image-masking/mask", files=files, data=fields).status_code
        assert text_missing["status"] == image_missing["status"] == "partial" and image_cli_status == 409

        catalog = data(employee.get("/api/masking-policies/catalog"))
        preset_ids = [row["id"] for row in catalog.get("presets", [])]
        limits_reply = employee.post("/api/masking-policies/resolve", json={"preset_ids": preset_ids})
        limits = {"http": limits_reply.status_code, "selected_presets": len(preset_ids)}
        if limits_reply.is_success:
            effective = data(limits_reply)
            limits.update(v2_rules=len(effective["policy_v2"]["rules"]), v1_rules=len(effective["policy"]["rules"]),
                          wire_bytes=len(effective["policy_json"].encode("utf-8")))

        bundle = data(employee.post("/api/masking-policies/bundle", json={}))["bundle"]
        return {"anonymous": unauth, "employee_company_policy_create": regular_admin_action,
                "other_user_personal_policy": policy_restricted, "approved_rule": approved,
                "missing_models": {"text_warnings": text_missing["warnings"], "image_warnings": image_missing["warnings"],
                                   "image_cli_http": image_cli_status, "image_feedback_enabled": image_caps["feedback"],
                                   "text_capabilities_keys": sorted(text_caps)},
                "all_presets_wire": limits, "bundle_algorithm": bundle["integrity"]["algorithm"],
                "bundle_has_signature": bool(bundle["integrity"].get("signature"))}


def verifier_round_trip():
    sys.path.insert(0, str(ROOT / "tool-box-ad"))
    from services.masking_core.compiler import build_policy_bundle, verify_policy_bundle_integrity
    from services.masking_core.types import PolicySpecV2

    key = os.urandom(32)
    policy = PolicySpecV2(rules=[])
    bundle = build_policy_bundle(policy, bundle_id="phase3d-unit", sources=[], signing_secret=key)

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(timezone.utc) + timedelta(hours=25)

    current = verify_policy_bundle_integrity(bundle, signing_secret=key)
    with patch("services.masking_core.compiler.datetime", Later):
        expired = verify_policy_bundle_integrity(bundle, signing_secret=key)
    inconsistent = dict(bundle, policy_version="different-version")
    integrity = verify_policy_bundle_integrity(inconsistent, signing_secret=key)
    assert current == (True, "ok") and expired == (False, "bundle_expired") and integrity[0] is False
    return {"authentic": current[1], "expired": expired[1], "inconsistent": integrity[1]}


def browser_review():
    with sync_playwright() as pw:
        edge = os.getenv("MASKING_BROWSER_EXE")
        browser = pw.chromium.launch(headless=True, executable_path=edge)
        page = browser.new_page(viewport={"width": 1538, "height": 980}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(type(error).__name__))
        page.goto(BASE + "/login")
        page.get_by_role("button", name="User 1", exact=False).click()
        page.locator("nav").get_by_role("link", name="AI Text Masking", exact=False).click()
        page.get_by_test_id("text-masking-input").fill("Synthetic contact: " + EMAIL)
        with page.expect_response(lambda r: r.url.endswith("/api/text-masking/mask")) as request:
            page.get_by_test_id("run-text-masking-btn").click()
        response = request.value
        assert response.ok and EMAIL not in response.json()["data"]["masked_text"]
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=str(OUT / "text.png"))
        page.locator("nav").get_by_role("link", name="AI Image Masking", exact=False).click()
        page.get_by_label("이미지 업로드").set_input_files({"name":"synthetic.png", "mimeType":"image/png", "buffer":image(EMAIL)})
        with page.expect_response(lambda r: r.url.endswith("/api/image-masking/detect"), timeout=60000) as request:
            page.get_by_role("button", name="자동 마스킹").click()
        det = request.value.json()["data"]
        assert det["status"] == "completed" and any(r["category"] == "email" and r["mandatory"] for r in det["regions"])
        expect(page.get_by_role("button", name="PNG 다운로드", exact=True)).to_be_disabled()
        page.get_by_label("영역과 탐지 상태를 검토했습니다.").check()
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=str(OUT / "image.png"))
        with page.expect_download() as result:
            page.get_by_role("button", name="PNG 다운로드", exact=True).click()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image.png"
            result.value.save_as(path)
            with Image.open(path) as png:
                assert png.mode == "RGB" and not png.info
                for r in det["regions"]:
                    if r["mandatory"]:
                        assert png.crop(r["bbox"]).getextrema() == ((0,0),(0,0),(0,0))
        assert not errors
        browser.close()
        return {"text_masked": True, "reviewed_image_download": True, "page_errors": len(errors)}


def image_regression_with_policy_setup():
    """Reuse the existing full Image E2E, replacing only its obsolete Text setup."""
    import e2e_image_masking as original
    from image_masking_fixture import LINES, POLICY

    def create_policy_with_normal_api(page):
        policy = json.loads(POLICY.read_text(encoding="utf-8-sig"))
        policy["rules"] = [rule for rule in policy["rules"] if rule["type"] != "semantic"]
        policy["enable_text_llm"] = False
        reply = page.request.post(BASE + "/api/masking-policies", data={
            "title": "Synthetic integration E2E " + uuid4().hex[:6], "policy": policy,
        })
        assert reply.ok
        policy_id = reply.json()["data"]["id"]
        result = page.request.post(BASE + "/api/text-masking/mask", data={
            "text": "\n".join(LINES), "detection_mode": "balanced", "policy_ids": [policy_id],
        })
        assert result.ok
        rules = {rid for det in result.json()["data"]["detections"] for rid in det["rule_ids"]}
        assert {"demo.code", "demo.context", "demo.keyword"} <= rules
        return policy_id, rules

    original.ART = OUT / "image-adapted"
    original.ART.mkdir(parents=True, exist_ok=True)
    original.saved_policy = create_policy_with_normal_api
    with tempfile.TemporaryDirectory() as folder:
        report = original.browser_flow(Path(folder))
        report["cli_verified_files"] = original.cli_flow(Path(folder))
    (original.ART / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def cli_partial_guards():
    with ExitStack() as cleanup:
        employee = logged_in(cleanup, "user1")
        root = Path(cleanup.enter_context(tempfile.TemporaryDirectory(prefix="phase3d-cli-")))
        image_input, text_input = root / "input.png", root / "input.txt"
        image_input.write_bytes(document())
        text_input.write_text("Synthetic contact: " + EMAIL, encoding="utf-8")
        env = dict(os.environ, TOOLBOX_API_TOKEN=employee.cookies["tb_session"],
                   TOOLBOX_BASE_URL=BASE, TOOLBOX_IMAGE_MASKING_URL=BASE+"/api/image-masking/mask")
        report = {}
        cases = [
            ("image", "image-masking/mask_image.py", image_input, root/"out.png",
             [str(image_input), "policy.default", str(root/"out.png"), "--mode", "semantic"]),
            ("text", "text-masking/mask_text.py", text_input, root/"out.txt",
             [str(text_input), str(root/"out.txt"), "--mode", "ai_precision", "--reviewed"]),
        ]
        for tool, script, src, target, args in cases:
            contents = src.read_bytes()
            attempted = subprocess.run(
                [sys.executable, str(ROOT/"tool-box-ad/skills"/script), *args],
                env=env, capture_output=True, timeout=90,
            )
            assert attempted.returncode != 0 and not target.exists() and src.read_bytes() == contents
            report[tool] = {"exit": attempted.returncode, "wrote_output": False, "source_preserved": True}
        return report


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if "--adapted-image" in sys.argv:
        print(json.dumps(image_regression_with_policy_setup(), indent=2))
        raise SystemExit(0)
    if "--partial-agents" in sys.argv:
        report = cli_partial_guards()
        (OUT / "partial-agents.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        raise SystemExit(0)
    output = {"api": api_review(), "reference_bundle_verifier": verifier_round_trip()}
    (OUT / "report.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    output["browser"] = browser_review()
    (OUT / "report.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output, indent=2))
