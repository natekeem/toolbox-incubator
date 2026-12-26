"""Phase 3C: one browser session, real OCR, and normal cross-tool policy lifecycle."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import expect, sync_playwright

from image_masking_fixture import BASE, ROOT

OUT = Path(os.getenv("PHASE3C_E2E_OUTPUT", ROOT / ".local-runtime/phase3c/e2e"))
VALUE = "QZX-4821"
CORPORATE = "CORP-SYNTH-73"
RULE_ID = "rc.corporate.fixture"


def get_data(reply):
    assert reply.ok, reply.status
    return reply.json()["data"]


def make_image():
    pic = Image.new("RGB", (1000, 420), "white")
    draw = ImageDraw.Draw(pic)
    font = ImageFont.truetype("malgun.ttf", 54)
    draw.text((52,83), VALUE, fill="black", font=font)
    draw.text((52,243), CORPORATE, fill="black", font=font)
    file = io.BytesIO()
    pic.save(file, "PNG")
    return file.getvalue()


def run_agents(token, policy, raw):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        image_path, text_path = folder/"source.png", folder/"source.txt"
        image_path.write_bytes(raw)
        text_path.write_text(VALUE + "\n" + CORPORATE, encoding="utf-8")
        env = dict(os.environ, TOOLBOX_BASE_URL=BASE, TOOLBOX_API_TOKEN=token,
                   TOOLBOX_IMAGE_MASKING_URL=BASE+"/api/image-masking/mask",
                   MASKING_BUNDLE_SUBJECT="user1",
                   MASKING_AGENT_REQUIRE_APPROVED_BUNDLE="1",
                   MASKING_BUNDLE_VERIFY_KEY_FILE=os.getenv(
                       "MASKING_BUNDLE_VERIFY_KEY_FILE", str(ROOT/".local-runtime/phase3c/bundle-public-key.txt")))
        text_cli = [sys.executable, str(ROOT/"tool-box-ad/skills/text-masking/mask_text.py")]
        bundle = folder/"bundle.json"
        subprocess.run(text_cli + ["policy-export", str(bundle), "--policy-id", policy], env=env, check=True)
        approval = json.loads(bundle.read_text(encoding="utf-8"))
        assert approval["integrity"]["algorithm"] == "ed25519"
        env["MASKING_BUNDLE_POLICY_SHA256"] = approval["approval"]["policy_sha256"]
        image_cli = [sys.executable, str(ROOT/"tool-box-ad/skills/image-masking/mask_image.py"),
                     str(image_path), policy, str(folder/"masked.png"), "--mode", "balanced",
                     "--policy", "policy.default", "--bundle", str(bundle)]
        review = json.loads(subprocess.check_output(image_cli, env=env))
        subprocess.run(image_cli + ["--reviewed", review["review_id"]], env=env, check=True)
        stale = dict(env, MASKING_BUNDLE_POLICY_SHA256="0" * 64)
        blocked = subprocess.run(
            text_cli + ["mask", str(text_path), str(folder/"stale.txt"), "--bundle", str(bundle), "--reviewed"],
            env=stale, capture_output=True,
        )
        assert blocked.returncode == 2 and not (folder/"stale.txt").exists()
        subprocess.run(text_cli + ["mask", str(text_path), str(folder/"masked.txt"), "--bundle", str(bundle), "--reviewed"],
                       env=env, check=True)
        assert VALUE not in (folder/"masked.txt").read_text(encoding="utf-8")
        assert image_path.read_bytes() == raw and text_path.read_text(encoding="utf-8").startswith(VALUE)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.getenv("MASKING_BROWSER_EXE"))
        page = browser.new_page(viewport={"width": 1530, "height": 1030}, accept_downloads=True)
        admin = pw.request.new_context(base_url=BASE)
        other = pw.request.new_context(base_url=BASE)
        assert admin.post("/api/auth/dev-login", data={"user_id": "admin"}).ok
        assert other.post("/api/auth/dev-login", data={"user_id": "user2"}).ok
        deadline = time.monotonic() + 90
        while not admin.get("/api/image-masking/ready").ok:
            assert time.monotonic() < deadline, "OCR did not become ready"
            time.sleep(1)
        approved = get_data(admin.post("/api/masking-policies", data={
            "scope":"corporate_mandatory", "title":"Phase 3C synthetic admin rule " + uuid4().hex[:6],
            "rules_v2":[{"id":RULE_ID,"type":"keyword","category":"rc_fixture","values":[CORPORATE]}],
        }))["id"]
        personal = None
        page.on("dialog", lambda dialog: dialog.accept())
        try:
            page.goto(BASE + "/login")
            page.get_by_role("button", name="User 1", exact=False).click()
            page.get_by_role("navigation", name="도구 탐색").get_by_role("link", name="마스킹 테이프").click()
            page.get_by_test_id("tab-policies").click()
            page.get_by_test_id("pm-new-policy-btn").click()
            page.get_by_test_id("pm-title-input").fill("Phase 3C synthetic personal " + uuid4().hex[:6])
            with page.expect_response(lambda r: r.url.endswith("/api/masking-policies") and r.request.method == "POST") as saved:
                page.get_by_test_id("pm-save-policy-btn").click()
            personal = get_data(saved.value)["id"]
            page.screenshot(path=str(OUT/"policy-manager.png"))
            page.get_by_test_id("pm-open-rule-builder-btn").click()
            page.screenshot(path=str(OUT/"rule-builder.png"))
            page.goto(BASE + "/tools/text-masking")
            page.get_by_test_id("mode-btn-balanced").click()
            page.get_by_test_id("text-masking-input").fill(VALUE + "\n" + CORPORATE)
            with page.expect_response(lambda r: r.url.endswith("/api/text-masking/mask")) as text:
                page.get_by_test_id("run-text-masking-btn").click()
            assert any(RULE_ID in hit["rule_ids"] and hit["mandatory"] for hit in get_data(text.value)["detections"])
            page.get_by_test_id("human-review-checkbox").check()
            with page.expect_download() as masked_text_download:
                page.get_by_test_id("download-masked-btn").click()
            masked_path = Path(masked_text_download.value.path())
            assert CORPORATE not in masked_path.read_text(encoding="utf-8")
            page.screenshot(path=str(OUT/"text.png"))
            page.get_by_test_id("tab-policies").click()
            page.get_by_role("button", name="정책 모음·작업 템플릿 관리", exact=True).click()
            page.get_by_role("button", name="새 작업 템플릿", exact=True).click()
            page.get_by_test_id("recipe-title-input").fill("Phase3C test recipe")
            page.screenshot(path=str(OUT/"recipe.png"))
            page.get_by_test_id("confirm-save-recipe-btn").click()
            expect(page.get_by_test_id("save-recipe-modal")).not_to_be_visible()

            page.get_by_test_id("tab-image").click()
            page.get_by_role("button", name="개별 정책", exact=True).click()
            required_checkbox = page.locator(f'.im-policy input[value="{approved}"]')
            expect(required_checkbox).to_be_checked()
            expect(required_checkbox).to_be_disabled()
            page.locator('.im-policy input[value="policy.default"]').uncheck()
            page.locator(f'.im-policy input[value="{personal}"]').check()
            raw = make_image()
            page.get_by_label("이미지 업로드").set_input_files({"name":"synthetic.png","mimeType":"image/png","buffer":raw})
            with page.expect_response(lambda r: r.url.endswith("/api/image-masking/detect")) as detected:
                page.get_by_role("button", name="자동 마스킹").click()
            before = get_data(detected.value)
            required = next(hit for hit in before["regions"] if RULE_ID in hit["rule_ids"] and hit["mandatory"])
            expected = [{"bbox":r["bbox"]} for r in before["regions"]]

            def export(session, receipt, masks):
                return session.post(BASE + "/api/image-masking/export", multipart={
                    "file": {"name":"upload","mimeType":"image/png","buffer":raw},
                    "review": json.dumps({"checked": True, "receipts":[receipt], "regions":masks}),
                })

            assert export(page.request, before["review_receipt"], []).status == 422
            left, top, right, bottom = required["bbox"]
            assert export(page.request, before["review_receipt"],
                          [{"bbox": [left + 1, top, right, bottom]}]).status == 422
            assert export(page.request, before["review_receipt"],
                          [{"bbox": [left + 1, top, right + 1, bottom]}]).status == 422
            assert export(other, before["review_receipt"], expected).status == 422
            source_upload = {"name": "upload", "mimeType": "image/png", "buffer": raw}
            without_policy = page.request.post(BASE + "/api/image-masking/detect", multipart={"file": source_upload})
            assert without_policy.status == 422
            low_sensitivity = get_data(page.request.post(BASE + "/api/image-masking/detect", multipart={
                "file": source_upload, "policy_id": personal, "settings": '{"mode":"fast","sensitivity":"low"}',
            }))
            assert any(RULE_ID in hit["rule_ids"] and hit["mandatory"] for hit in low_sensitivity["regions"])
            page.get_by_label("영역과 탐지 상태를 검토했습니다.").check()
            page.screenshot(path=str(OUT/"image.png"))
            with page.expect_download():
                page.get_by_role("button", name="PNG 다운로드", exact=True).click()

            page.locator(".im-result-fields summary").filter(has_text="개선 피드백").click()
            page.get_by_label("값 형식").select_option("reference_code")
            with page.expect_response(lambda r: r.url.endswith("/api/image-masking/feedback")) as feedback:
                page.get_by_role("button", name="피드백 저장").click()
            assert feedback.value.json()["candidate_created"] is True

            page.goto(BASE + "/tools/text-masking?tab=learning")
            dashboard = get_data(page.request.get(BASE + "/api/masking-policies/learning/dashboard"))
            candidate = next(c for c in dashboard["candidates"] if c["target_policy_id"] == personal and c["status"] == "pending")
            rule_id = candidate["rule_v2"]["id"]
            page.screenshot(path=str(OUT/"learning.png"))
            assert not page.get_by_test_id("lf-approve-" + candidate["id"]).count()
            reviewed = admin.post(f"/api/masking-policies/learning/candidates/{candidate['id']}/review",
                                  data={"action": "approve"})
            assert get_data(reviewed)["status"] == "approved"
            assert export(page.request, before["review_receipt"], expected).status == 409

            text_result = get_data(page.request.post(BASE + "/api/text-masking/mask", data={
                "text":VALUE + "\n" + CORPORATE,"policy_ids":[personal],"detection_mode":"balanced",
            }))
            def image_detect(session):
                return session.post(BASE + "/api/image-masking/detect", multipart={
                    "file": {"name":"upload","mimeType":"image/png","buffer":raw},
                    "policy_id":personal, "settings":'{"mode":"balanced"}',
                })
            after = get_data(image_detect(page.request))
            assert any(rule_id in hit["rule_ids"] for hit in text_result["detections"])
            assert any(rule_id in hit["rule_ids"] for hit in after["regions"])
            assert after["policy_version"] != before["policy_version"]
            assert image_detect(other).status == 403
            token = page.evaluate("window.localStorage.getItem('tb.token')")
            run_agents(token, personal, raw)

            assert get_data(admin.post(f"/api/masking-policies/learning/candidates/{candidate['id']}/rollback"))["status"] == "rolled_back"
            reverted = get_data(image_detect(page.request))
            assert not any(rule_id in hit["rule_ids"] for hit in reverted["regions"])
            assert any(RULE_ID in hit["rule_ids"] and hit["mandatory"] for hit in reverted["regions"])
            summary = {"same_user_session":True,"shared_candidate_approved_and_rolled_back":True,
                "mandatory_text_image":True,"server_checked_text_download":True,"empty_required_plan_rejected":422,
                "mandatory_move_and_shrink_rejected":422,"omitted_policy_rejected":422,
                "mandatory_at_low_sensitivity":True,
                "stale_receipt_rejected":409,"other_user_policy_rejected":403,
                "other_user_receipt_rejected":422,"signed_bundle_and_cli":True,"old_agent_policy_pin_rejected":True,
                "screenshots":["text","image","policy-manager","rule-builder","learning","recipe"]}
            (OUT/"report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
            print(json.dumps(summary, indent=2))
        finally:
            if personal:
                page.request.delete(BASE + "/api/masking-policies/" + personal)
            admin.delete("/api/masking-policies/" + approved)
            browser.close()


if __name__ == "__main__":
    main()
