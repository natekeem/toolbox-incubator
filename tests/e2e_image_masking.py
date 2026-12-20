"""Playwright regression through real LiteIDP OCR, gateway, browser editing and the CLI."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from uuid import uuid4
from zipfile import ZipFile

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from benchmark_image_masking_phase3 import DOCS, drawing
from image_masking_fixture import BASE, POLICY, ROOT, LINES, document, session

ART = Path(os.getenv("MASKING_E2E_ARTIFACTS", ROOT / ".local-runtime/image-masking/phase3-e2e"))
SEMANTIC = bool(os.getenv("MASKING_SEMANTIC_FIXTURE"))


def check_png(raw, size=None):
    with Image.open(io.BytesIO(raw)) as image:
        assert image.format == "PNG" and image.mode == "RGB"
        assert not image.getexif() and not image.text and not image.info
        if size:
            assert image.size == size
        return image.copy()


def saved_policy(page):
    policy = json.loads(POLICY.read_text(encoding="utf-8-sig"))
    if not SEMANTIC:
        policy["rules"] = [r for r in policy["rules"] if r["type"] != "semantic"]
    policy["enable_text_llm"] = SEMANTIC
    saved = page.request.post(BASE + "/api/masking-policies", data={
        "title": "Phase 3 synthetic " + uuid4().hex[:6], "policy": policy,
    })
    assert saved.ok
    policy_id = saved.json()["data"]["id"]
    masked = page.request.post(BASE + "/api/text-masking/mask", data={
        "text": "\n".join(LINES), "policy_ids": [policy_id], "detection_mode": "ai_precision" if SEMANTIC else "balanced",
    })
    assert masked.ok
    return policy_id, {rule for det in masked.json()["data"]["detections"] for rule in det["rule_ids"]}


def cli_flow(folder):
    source = folder / "in"
    source.mkdir()
    (source / "synthetic-0.png").write_bytes(document())
    (source / "synthetic-1.png").write_bytes(drawing(DOCS[3])[0])
    output = folder / "out"
    review = folder / "review.json"
    exported = folder / "export.json"
    cli = [sys.executable, str(ROOT / "tool-box-ad/skills/image-masking/mask_image.py"),
           str(source), "policy.default", str(output), "--mode", "balanced"]
    with session() as api:
        env = dict(os.environ, TOOLBOX_IMAGE_MASKING_URL=BASE + "/api/image-masking/mask",
                   TOOLBOX_API_TOKEN=api.cookies["tb_session"])
        plan = subprocess.check_output(cli + ["--plan"], env=env)
        assert json.loads(plan)["planned_files"] == 2
        subprocess.check_output(cli + ["--manifest", str(review)], env=env)
        subprocess.check_output(cli + ["--reviews", str(review), "--manifest", str(exported)], env=env)
        subprocess.check_output(cli + ["--verify", str(exported)], env=env)
    return len(list(output.glob("masked-*.png")))


def browser_flow(folder):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.getenv("MASKING_BROWSER_EXE"))
        page = browser.new_page(viewport={"width": 1570, "height": 1030}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(BASE)
        page.get_by_role("button", name="User 1", exact=False).click()
        policy_id, text_rules = saved_policy(page)
        try:
            page.goto(BASE + "/tools/image-masking")
            expect(page).to_have_url(BASE + "/tools/image-masking")
            page.locator(f'.im-policy input[value="{policy_id}"]').check()
            page.get_by_text("고급 탐지 설정", exact=True).click()
            page.get_by_text("의료 양식 탐지", exact=True).click()
            if SEMANTIC:
                page.get_by_label("탐지 방식").select_option("semantic")
            cases = [("wafer.png", document()), ("bank.png", drawing(DOCS[0])[0]),
                     ("medical.png", drawing(DOCS[1])[0]), ("settings.png", drawing(DOCS[3])[0]),
                     ("upright.jpg", drawing(DOCS[5])[0])]
            results = {}
            attempts = []
            transient = [True]

            def route_request(route):
                raw = route.request.post_data_buffer
                if transient[0] and b"--" in raw and cases[3][1] in raw:
                    transient[0] = False
                    route.fulfill(status=503, json={"detail": "synthetic transient fault"})
                else:
                    route.continue_()

            def capture(response):
                if response.url.endswith("/api/image-masking/detect"):
                    attempts.append(response.status)
                    if response.ok:
                        data = response.json()["data"]
                        if "crop_only" not in data["warnings"]:
                            results[data["image"]["sha256"]] = data

            page.route("**/api/image-masking/detect", route_request)
            page.on("response", capture)
            page.get_by_label("이미지 업로드").set_input_files([
                {"name": name, "mimeType": "image/jpeg" if name.endswith(".jpg") else "image/png", "buffer": raw}
                for name, raw in cases])
            expect(page.locator(".im-file")).to_have_count(5)
            page.get_by_role("button", name="자동 마스킹").click()
            expect(page.locator(".im-file").filter(has_text="실패")).to_have_count(1, timeout=100000)
            expect(page.locator(".im-file").filter(has_text="완료")).to_have_count(4, timeout=100000)
            page.locator(".im-file").filter(has_text="settings.png").get_by_role("button", name="재시도").click()
            expect(page.locator(".im-file").filter(has_text="완료")).to_have_count(5, timeout=100000)
            get_data = lambda index: results[hashlib.sha256(cases[index][1]).hexdigest()]
            image_rules = {rule for region in get_data(0)["regions"] for rule in region["rule_ids"]}
            assert text_rules == image_rules, (text_rules, image_rules)
            assert len(get_data(0)["policy_ids"]) == 2
            assert {"person_name", "account_number"} <= {r["category"] for r in get_data(1)["regions"]}
            assert {"person_name", "patient_id", "diagnosis", "disease_code"} <= {r["category"] for r in get_data(2)["regions"]}
            assert get_data(4)["image"]["width"] == 1040

            page.locator(".im-file-pick").filter(has_text="bank.png").click()
            expect(page.get_by_label("마스킹 미리보기")).to_be_visible()
            regions = page.locator(".im-region")
            expect(regions).to_have_count(len(get_data(1)["regions"]))
            expect(page.get_by_role("region", name="영역 목록")).to_be_visible()
            page.locator(".im-region-list li button").first.click()
            page.get_by_text("추가 편집 도구", exact=True).click()
            selection = page.get_by_label("영역 선택", exact=True)
            for mode in ("row", "column", "category", "ocr"):
                selection.select_option(mode)
                assert page.locator(".im-region.selected").count() >= 1
            page.get_by_label("이미지 편집기").focus()
            page.keyboard.press("Escape")
            page.get_by_role("button", name="실제 크기").click()
            viewports = page.locator(".im-viewport")
            viewports.nth(1).evaluate("(el) => {el.scrollLeft = 170; el.dispatchEvent(new Event('scroll'));}")
            assert viewports.nth(0).evaluate("(el) => el.scrollLeft") == viewports.nth(1).evaluate("(el) => el.scrollLeft") > 0
            page.get_by_role("button", name="화면 맞춤").click()
            page.get_by_role("button", name="+ 마스킹 추가").click()
            page.get_by_role("button", name="사각형", exact=True).click()
            box = page.get_by_label("마스킹 미리보기").bounding_box()
            page.mouse.move(box["x"]+12, box["y"]+12)
            page.mouse.down()
            page.mouse.move(box["x"]+54, box["y"]+36, steps=5)
            page.mouse.up()
            initial = len(get_data(1)["regions"])
            expect(regions).to_have_count(initial + 1)
            page.get_by_role("button", name="실행 취소").click()
            expect(regions).to_have_count(initial)
            page.get_by_role("button", name="다시 실행").click()
            expect(regions).to_have_count(initial + 1)
            page.locator(".im-panel li button").last.click()
            def coord():
                return page.locator(".im-region.selected").last.evaluate('''(el) => {
                    const canvas = el.parentElement.querySelector('canvas');
                    const [x, y, w, h] = ['left', 'top', 'width', 'height'].map(key => parseFloat(el.style[key]) / 100);
                    return [x * canvas.width, y * canvas.height, (x+w) * canvas.width, (y+h) * canvas.height].map(Math.round);
                }''')
            page.get_by_role("button", name="실제 크기").click()
            page.get_by_label("이미지 편집기").focus()
            initial_x = coord()[0]
            page.keyboard.press("ArrowRight")
            assert coord()[0] == initial_x + 1
            before_move = coord()
            selected = page.locator(".im-region.selected").last
            location = selected.bounding_box()
            page.mouse.move(location["x"]+10, location["y"]+10)
            page.mouse.down()
            page.mouse.move(location["x"]+24, location["y"]+14, steps=5)
            page.mouse.up()
            assert coord() != before_move
            before_resize = coord()
            handle = selected.locator(".im-handle").bounding_box()
            page.mouse.move(handle["x"]+4, handle["y"]+4)
            page.mouse.down()
            page.mouse.move(handle["x"]+14, handle["y"]+10, steps=5)
            page.mouse.up()
            assert coord() != before_resize
            page.get_by_label("모양", exact=True).select_option("ellipse")
            manual = tuple(coord())
            with page.expect_response(lambda r: r.url.endswith("/api/image-masking/detect")):
                page.get_by_role("button", name="부분 재탐지").click()
            expect(page.get_by_role("button", name="부분 재탐지")).to_be_enabled(timeout=20000)
            page.get_by_label("영역과 탐지 상태를 검토했습니다.").check()
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path=str(ART / "editor.png"), full_page=True)
            with page.expect_download() as pending:
                page.get_by_role("button", name="PNG 다운로드", exact=True).click()
            target = ART / "browser.png"
            pending.value.save_as(target)
            masked = check_png(target.read_bytes(), (1040,375))
            for region in get_data(1)["regions"]:
                assert masked.crop(region["bbox"]).getextrema() == ((0,0), (0,0), (0,0))
            left, top, right, bottom = manual
            with Image.open(io.BytesIO(cases[1][1])) as original:
                assert masked.getpixel((left, top)) == original.getpixel((left, top))
            assert masked.getpixel(((left+right)//2, (top+bottom)//2)) == (0, 0, 0)

            for name, _ in cases:
                page.locator(".im-file-pick").filter(has_text=name).click()
                expect(page.get_by_label("영역과 탐지 상태를 검토했습니다.")).to_be_enabled()
                page.get_by_label("영역과 탐지 상태를 검토했습니다.").check()
            with page.expect_download(timeout=90000) as pending:
                page.get_by_role("button", name="전체 ZIP 다운로드").click()
            zip_path = folder / "bundle.zip"
            pending.value.save_as(zip_path)
            with ZipFile(zip_path) as bundle:
                assert bundle.testzip() is None
                manifest = json.loads(bundle.read("manifest.json"))
                assert len(manifest["files"]) == 5
                assert set(bundle.namelist()) == {f"masked-{i:02}.png" for i in range(1,6)} | {"manifest.json"}
                for file in manifest["files"]:
                    raw = bundle.read(file["name"])
                    assert hashlib.sha256(raw).hexdigest() == file["sha256"]
                    check_png(raw)

            receipt = get_data(1)["review_receipt"]
            if not SEMANTIC:
                page.get_by_role("button", name="전체 삭제").click()
                reset = page.get_by_role("dialog", name="전체 초기화할까요?")
                reset.get_by_role("button", name="취소").click()
                expect(page.locator(".im-file")).to_have_count(5)
                page.get_by_role("button", name="전체 삭제").click()
                reset.get_by_role("button", name="전체 초기화").click()
                expect(page.locator(".im-file")).to_have_count(0)
                page.get_by_label("이미지 업로드").set_input_files({"name": "cancel.png", "mimeType": "image/png", "buffer": cases[1][1]})
                with page.expect_request(lambda r: r.url.endswith("/api/image-masking/detect")):
                    page.get_by_role("button", name="자동 마스킹").click()
                page.get_by_role("button", name="처리 취소").click()
                expect(page.locator(".im-file")).to_contain_text("취소됨")
            def export(receipt, raw, regions):
                return page.request.post(BASE + "/api/image-masking/export", multipart={
                    "file": {"name": "upload", "mimeType": "image/png", "buffer": raw},
                    "review": json.dumps({"receipts": [receipt], "regions": regions, "checked": True})})
            assert export(receipt, cases[1][1], []).status == 422
            invalid = page.request.post(BASE + "/api/image-masking/detect", multipart={
                "file": {"name": "upload", "mimeType": "image/png", "buffer": b"invalid"},
                "policy_id": "policy.default"})
            assert invalid.status in (422,503)
            page.get_by_label("SSO 테스트 계정 전환").select_option("user2")
            expect(page.locator('.im-policy input[value="policy.default"]')).to_be_attached()
            expect(page.locator(f'.im-policy input[value="{policy_id}"]')).to_have_count(0)
            expect(page.locator("canvas")).to_have_count(0)
            approved = [{"bbox": region["bbox"]} for region in get_data(1)["regions"]]
            assert export(receipt, cases[1][1], approved).status == 422
            denial = page.request.post(BASE + "/api/image-masking/detect", multipart={
                "file": {"name": "upload", "mimeType": "image/png", "buffer": cases[1][1]}, "policy_id": policy_id})
            assert denial.status == 403
            assert not errors, errors
            return {"browser_batch": len(cases), "retry_faults": attempts.count(503),
                    "actual_initial_region_counts": [len(get_data(i)["regions"]) for i in range(5)],
                    "detected_rules": sorted(image_rules), "zip_entries": 5, "browser_cancel": not SEMANTIC}
        finally:
            with session() as owner:
                owner.delete("/api/masking-policies/" + policy_id).raise_for_status()
            browser.close()


if __name__ == "__main__":
    ART.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmp:
        output = browser_flow(Path(tmp))
        if not SEMANTIC:
            output["cli_verified_files"] = cli_flow(Path(tmp))
    output["wall_seconds"] = round(time.perf_counter()-start, 2)
    (ART / "report.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output, indent=2))
