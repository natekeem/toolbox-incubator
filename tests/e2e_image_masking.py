"""Run against the real loopback development stack. All inputs are synthetic."""
import base64
from concurrent.futures import ThreadPoolExecutor
import io
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageDraw
from playwright.sync_api import expect, sync_playwright

from image_masking_fixture import BASE, POLICY, ROOT, LINES, detect, document, session
from uuid import uuid4

ART = ROOT / "tests/artifacts/image-masking"
if os.getenv("MASKING_SEMANTIC_FIXTURE"):
    ART = ART / "semantic-fixture"


def pixels(path, raw, boxes):
    with Image.open(io.BytesIO(raw)) as original, Image.open(path) as output:
        assert output.format == "PNG" and output.size == original.size
        assert not output.getexif() and not output.text
        assert output.convert("RGBA").getchannel("A").getextrema() == (255, 255)
        expected = original.convert("RGB")
        draw = ImageDraw.Draw(expected)
        for x, y, right, bottom in boxes:
            draw.rectangle((x, y, right - 1, bottom - 1), fill="black")
        assert ImageChops.difference(expected, output.convert("RGB")).getbbox() is None


def service_and_skill(raw, folder, policy_id, expected_rules):
    with session() as client:
        alternate = io.BytesIO()
        with Image.open(io.BytesIO(raw)) as doc:
            doc.save(alternate, "WEBP", lossless=True)
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda content: detect(client, content, policy_id),
                                      (raw, alternate.getvalue())))
        assert [r["image"]["sha256"] for r in responses] == [
            hashlib.sha256(content).hexdigest() for content in (raw, alternate.getvalue())]
        assert responses[0]["regions"] == responses[1]["regions"]
        regions = responses[0]["regions"]
        assert {rid for r in regions for rid in r["rule_ids"]} == expected_rules
        if os.getenv("MASKING_SEMANTIC_FIXTURE"):
            assert responses[0]["status"] == "completed"
        else:
            assert responses[0]["warnings"] == ["semantic_detection_disabled"]
            missing = detect(client, raw, "preset.semi-project-equip")
            assert missing["status"] == "partial" and "text_llm_unavailable" in missing["warnings"]
        fixture = folder / "fixture.png"
        fixture.write_bytes(raw)
        output = folder / "skill.png"
        command = [sys.executable, str(ROOT / "tool-box-ad/skills/image-masking/mask_image.py"),
                   str(fixture), policy_id, str(output)]
        env = dict(os.environ, TOOLBOX_IMAGE_MASKING_URL=BASE + "/api/image-masking/mask",
                   TOOLBOX_API_TOKEN=client.cookies["tb_session"])
        summary = json.loads(subprocess.check_output(command, env=env))
        assert not output.exists() and summary["regions"] == regions
        subprocess.run(command + ["--reviewed", summary["review_id"]], env=env, check=True)
        pixels(output, raw, [r["bbox"] for r in regions])
        (ART / "skill.png").write_bytes(output.read_bytes())
        return regions


def drag(page, locator, dx, dy):
    rect = locator.bounding_box()
    x = rect["x"] + rect["width"] / 2
    y = rect["y"] + rect["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=4)
    page.mouse.up()


def browser_flow(raw, folder):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.getenv("MASKING_BROWSER_EXE"))
        page = browser.new_page(viewport={"width": 1360, "height": 940}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(BASE)
        page.get_by_role("button", name="User 1", exact=False).click()
        page.locator("nav").get_by_role("link", name="AI Text Masking", exact=False).click()
        page.get_by_test_id("clear-all-presets-btn").click()
        page.get_by_test_id("include-user-defaults-checkbox").uncheck()
        policy = json.loads(POLICY.read_text(encoding="utf-8-sig"))
        policy["enable_text_llm"] = bool(os.getenv("MASKING_SEMANTIC_FIXTURE"))
        page.get_by_role("button", name="Policy JSON 가져오기", exact=False).click()
        page.get_by_label("가져올 Policy JSON").fill(json.dumps(policy, ensure_ascii=False))
        page.get_by_role("button", name="스키마 검증 및 규칙 반영").click()
        title = "합성 웨이퍼 검토 " + uuid4().hex[:6]
        page.get_by_test_id("save-policy-title-input").fill(title)
        with page.expect_response(lambda r: r.url.endswith("/api/masking-policies") and r.request.method == "POST") as saved:
            page.get_by_test_id("save-new-policy-btn").click()
        policy_id = saved.value.json()["data"]["id"]
        expect(page.get_by_test_id("saved-policy-checkbox-" + policy_id)).to_be_checked()
        page.get_by_test_id("text-masking-input").fill("\n".join(LINES))
        with page.expect_response(lambda r: "/api/text-masking/" in r.url) as masked:
            page.get_by_test_id("run-text-masking-btn").click()
        detections = masked.value.json()["data"]["detections"]
        text_rules = {rule for det in detections for rule in det["rule_ids"]}
        required = {"demo.keyword", "demo.code", "demo.context"}
        if policy["enable_text_llm"]:
            required.add("demo.yield")
        assert text_rules == required, text_rules
        regions = service_and_skill(raw, folder, policy_id, text_rules)
        page.locator("nav").get_by_role("link", name="AI Image Masking", exact=False).click()
        expect(page).to_have_url(BASE + "/tools/image-masking")
        page.locator(".im-policy select").select_option(policy_id)
        upload = page.get_by_label("이미지 업로드")
        run = page.get_by_role("button", name="자동 마스킹")
        upload.set_input_files({"name": "broken.png", "mimeType": "image/png", "buffer": b"broken"})
        run.click()
        expect(page.get_by_role("alert")).to_be_visible()
        assert page.get_by_text("PNG 다운로드").count() == 0
        transfer = page.evaluate_handle("""b64 => {
          const dt = new DataTransfer();
          dt.items.add(new File([Uint8Array.from(atob(b64), c => c.charCodeAt(0))],
            '가상 업무 문서.png', {type:'image/png'}));
          return dt;
        }""", base64.b64encode(raw).decode())
        page.locator(".im-drop").dispatch_event("drop", {"dataTransfer": transfer})
        run.click()
        expect(page.get_by_text("문자와 마스킹 좌표를 찾고 있습니다.")).to_be_visible()
        boxes = page.locator(".im-region")
        expect(boxes).to_have_count(len(regions), timeout=90000)
        download = page.get_by_role("button", name="PNG 다운로드")
        expect(download).to_be_disabled()
        page.get_by_role("button", name="원본 보기").click()
        expect(boxes).to_have_count(0)
        page.get_by_role("button", name="마스킹 보기").click()
        page.get_by_role("button", name="확대").click()
        expect(page.locator("output")).to_have_text("125%")
        page.get_by_role("button", name="축소").click()
        page.get_by_role("button", name="영역 추가").click()
        expect(boxes).to_have_count(len(regions) + 1)
        page.get_by_role("button", name="선택 삭제").click()
        expect(boxes).to_have_count(len(regions))
        page.get_by_role("button", name="영역 추가").click()
        last = boxes.last
        coords = page.locator(".im-panel li small")
        parse = lambda: [int(n) for n in coords.last.inner_text().split(", ")]
        before = parse()
        drag(page, last, 30, 16)
        moved = parse()
        assert moved[0] > before[0] and moved[2]-moved[0] == before[2]-before[0]
        page.get_by_role("checkbox").check()
        drag(page, last.locator(".im-handle"), 20, 10)
        resized = parse()
        assert resized[:2] == moved[:2] and resized[2] > moved[2] and resized[3] > moved[3]
        expect(download).to_be_disabled()
        page.get_by_role("checkbox").check()
        page.screenshot(path=str(ART / "editor.png"), full_page=True)
        with page.expect_download() as pending:
            download.click()
        target = ART / "browser.png"
        pending.value.save_as(target)
        pixels(target, raw, [r["bbox"] for r in regions] + [resized])
        page.get_by_role("button", name="초기화").click()
        expect(run).to_be_disabled()
        # EXIF orientation 6 must restore the upright dimensions and boxes.
        buf = io.BytesIO()
        with Image.open(io.BytesIO(raw)) as img:
            rotated = img.transpose(Image.Transpose.ROTATE_90)
            exif = Image.Exif()
            exif[274] = 6
            rotated.save(buf, "JPEG", exif=exif, quality=95)
        upload.set_input_files({"name":"orientation.jpg", "mimeType":"image/jpeg", "buffer":buf.getvalue()})
        run.click()
        expect(boxes).to_have_count(len(regions), timeout=90000)
        assert page.locator("canvas").evaluate("c => [c.width,c.height]") == [900,580]
        page.get_by_label("SSO 테스트 계정 전환").select_option("user2")
        expect(page.locator(".im-policy option[value='policy.default']")).to_be_attached()
        expect(page.locator(".im-policy option[value='" + policy_id + "']")).to_have_count(0)
        expect(page.locator("canvas")).to_have_count(0)
        denial = page.request.post(BASE + "/api/image-masking/detect", multipart={
            "file": {"name": "fixture", "mimeType": "image/png", "buffer": raw}, "policy_id": policy_id})
        assert denial.status == 403, denial.status
        with session() as owner:
            owner.delete("/api/masking-policies/" + policy_id).raise_for_status()
        assert not errors, errors
        browser.close()
        return regions, resized


if __name__ == "__main__":
    ART.mkdir(parents=True, exist_ok=True)
    raw = document()
    with tempfile.TemporaryDirectory() as temp:
        regions, resized = browser_flow(raw, Path(temp))
    print("Real OCR rules:", [r["rule_ids"] for r in regions], "manual bbox:", resized)
    print("CLI and browser PNGs matched every expected RGB pixel; alpha and metadata checks passed.")
