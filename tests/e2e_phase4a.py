"""Browser regression for the unified workspace and pending-policy behavior."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from e2e_phase3c import make_image
from image_masking_fixture import BASE, ROOT


def main():
    out = ROOT / ".local-runtime/phase4a"
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, executable_path=os.getenv("MASKING_BROWSER_EXE"))
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(BASE + "/login")
        page.get_by_role("button", name="User 1", exact=False).click()
        page.get_by_role("navigation", name="도구 탐색").get_by_role("link", name="마스킹 테이프").click()
        original = page.get_by_test_id("text-masking-input")
        text = "Public summary and qa@example.test\n" + "\n".join(
            f"Routine synthetic note {index}" for index in range(1, 65)
        )
        original.fill(text)
        optional = page.get_by_test_id("preset-checkbox-preset.biz-finance-proof")
        detail = optional.locator("..").get_by_role("button", name="상세 정보", exact=False)
        detail.click()
        expect(page.get_by_role("dialog")).to_be_visible()
        page.keyboard.press("Escape")
        with page.expect_response(lambda response: response.url.endswith("/api/text-masking/mask")):
            page.get_by_test_id("run-text-masking-btn").click()
        page.wait_for_function("""() => {
          const source = document.querySelector('[data-testid="text-masking-input"]');
          const result = document.querySelector('[data-testid="highlight-preview-box"]');
          return result && Math.abs(source.getBoundingClientRect().top - result.getBoundingClientRect().top) < 2;
        }""")
        settings = page.get_by_role("complementary", name="결과 옵션")
        expect(settings).to_be_visible()
        source_box = original.bounding_box()
        result_geometry = page.get_by_test_id("highlight-preview-box").bounding_box()
        options_box = settings.bounding_box()
        policy_box = page.get_by_role("complementary", name="정책 및 실행 설정").bounding_box()
        assert options_box["x"] >= result_geometry["x"] + result_geometry["width"] - 2
        assert source_box["width"] > policy_box["width"] and result_geometry["width"] > options_box["width"]
        hit = page.locator("[data-testid^='hit-span-']").first
        hit.click()
        expect(page.get_by_role("group", name="영역 작업")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.get_by_role("group", name="영역 작업")).to_have_count(0)
        hit.click()
        page.get_by_test_id("text-masking-shell").get_by_text("마스킹 결과", exact=True).click()
        expect(page.get_by_role("group", name="영역 작업")).to_have_count(0)
        page.get_by_test_id("manual-phrase-input").fill("Public")
        page.get_by_test_id("add-manual-phrase-btn").click()
        page.locator(".tm-result-settings summary").click()
        page.get_by_test_id("human-review-checkbox").check()
        with page.expect_response(lambda response: response.url.endswith("/api/text-masking/transform")) as rendered:
            page.get_by_test_id("operator-btn-asterisk").click()
        assert rendered.value.ok
        expect(page.get_by_test_id("human-review-checkbox")).not_to_be_checked()
        page.locator(".tm-result-settings summary").click()
        result_box = page.get_by_test_id("highlight-preview-box")
        original.evaluate("(element) => { element.scrollTop = 160; element.dispatchEvent(new Event('scroll')); }")
        page.wait_for_function("document.querySelector('[data-testid=highlight-preview-box]').scrollTop > 0")
        page.get_by_label("스크롤 동기화").uncheck()
        before = result_box.evaluate("(element) => element.scrollTop")
        original.evaluate("(element) => { element.scrollTop = 320; element.dispatchEvent(new Event('scroll')); }")
        assert result_box.evaluate("(element) => element.scrollTop") == before
        page.get_by_label("스크롤 동기화").check()
        original.evaluate("(element) => { element.scrollTop = 0; element.dispatchEvent(new Event('scroll')); }")
        page.screenshot(path=str(out / "text.png"))

        text_sidebar = page.get_by_role("complementary", name="정책 및 실행 설정").bounding_box()
        page.get_by_test_id("tab-image").click()
        image_sidebar = page.get_by_role("complementary", name="정책 및 실행 설정").bounding_box()
        for axis in ("x", "y", "width", "height"):
            assert abs(text_sidebar[axis] - image_sidebar[axis]) < 2, (axis, text_sidebar, image_sidebar)
        editor = page.get_by_label("이미지 편집기")
        expect(editor.get_by_text("이미지 없음")).to_be_visible()
        expect(editor.get_by_text("결과 없음")).to_be_visible()
        expect(editor.get_by_role("button", name="PNG 다운로드")).to_be_disabled()
        empty_views = [viewport.bounding_box() for viewport in editor.locator(".im-viewport").all()]
        page.screenshot(path=str(out / "image-empty.png"))
        page.get_by_label("이미지 업로드").set_input_files({
            "name": "synthetic.png", "mimeType": "image/png", "buffer": make_image(),
        })
        expect(editor.get_by_label("원본 이미지")).to_be_visible()
        expect(editor.get_by_text("결과 없음")).to_be_visible()
        with page.expect_response(lambda response: response.url.endswith("/api/image-masking/detect")) as detected:
            page.get_by_role("button", name="자동 마스킹").click()
        assert detected.value.ok, detected.value.status
        editor = page.get_by_label("이미지 편집기")
        expect(editor).to_be_visible()
        processed_views = [viewport.bounding_box() for viewport in editor.locator(".im-viewport").all()]
        assert [(v["width"], v["height"]) for v in processed_views] == [(v["width"], v["height"]) for v in empty_views], (
            empty_views, processed_views, editor.get_by_role("status").all_text_contents(),
        )
        page.get_by_role("button", name="실제 크기").click()
        stage = editor.locator(".im-viewport").last
        stage.hover()
        page.keyboard.down("Control")
        page.mouse.wheel(0, -120)
        page.keyboard.up("Control")
        expect(editor).to_contain_text("125%")
        page.get_by_role("button", name="화면 이동", exact=True).click()
        location = stage.bounding_box()
        page.mouse.move(location["x"] + 210, location["y"] + 100)
        page.mouse.down()
        page.mouse.move(location["x"] + 90, location["y"] + 100, steps=5)
        page.mouse.up()
        assert stage.evaluate("(element) => element.scrollLeft") > 0
        page.get_by_role("button", name="화면 이동", exact=True).click()
        page.get_by_role("button", name="실제 크기").click()
        editor.focus()
        page.keyboard.press("r")
        expect(page.get_by_role("button", name="사각형", exact=True)).to_have_attribute("aria-pressed", "true")
        bounds = stage.bounding_box()
        page.mouse.move(bounds["x"] + 30, bounds["y"] + 35)
        page.mouse.down()
        page.mouse.move(bounds["x"] + 125, bounds["y"] + 65, steps=4)
        page.mouse.up()
        area_count = editor.locator(".im-region").count()
        assert area_count >= 1
        page.get_by_test_id("tab-workspace").click()
        expect(original).to_have_value(text)
        expect(page.get_by_test_id("masking-result-status")).to_be_visible()
        page.get_by_test_id("tab-image").click()
        expect(editor).to_contain_text("100%")
        page.get_by_role("button", name="전체 해제").first.click()
        expect(page.get_by_role("status").filter(has_text="탐지 설정이 변경")).to_be_visible()
        expect(page.get_by_role("button", name="PNG 다운로드", exact=True)).to_be_disabled()
        page.route("**/api/image-masking/detect", lambda route: route.abort())
        page.get_by_role("button", name="전체 재탐지").click()
        expect(page.locator(".im-file").filter(has_text="실패")).to_have_count(1)
        expect(editor.get_by_label("마스킹 미리보기")).to_be_visible()
        expect(editor.locator(".im-region")).to_have_count(area_count)
        page.unroute("**/api/image-masking/detect")
        with page.expect_response(lambda response: response.url.endswith("/api/image-masking/detect")) as rerun:
            page.get_by_role("button", name="자동 마스킹").click()
        assert rerun.value.ok
        expect(page.get_by_role("status").filter(has_text="탐지 설정이 변경")).to_have_count(0)
        expect(editor.locator(".im-region")).to_have_count(area_count)
        page.get_by_role("button", name="영역 설명").click()
        expect(page.get_by_role("button", name="영역 설명")).to_have_attribute("aria-pressed", "false")
        page.screenshot(path=str(out / "image.png"))
        page.set_viewport_size({"width": 1280, "height": 768})
        expect(editor).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.screenshot(path=str(out / "image-1280.png"))
        page.get_by_test_id("tab-policies").click()
        page.screenshot(path=str(out / "policies-1280.png"))
        page.get_by_label("SSO 테스트 계정 전환").select_option("user2")
        page.get_by_test_id("tab-workspace").click()
        expect(original).not_to_have_value(text)
        page.get_by_test_id("tab-image").click()
        expect(page.locator(".im-file")).to_have_count(0)
        for legacy, test_id in [("text-masking", "text-masking-input"), ("image-masking", None)]:
            page.goto(BASE + "/tools/" + legacy)
            if test_id:
                expect(page.get_by_test_id(test_id)).to_be_visible()
            else:
                expect(page.get_by_role("button", name="파일 열기", exact=True)).to_be_visible()
        browser.close()
    print(json.dumps({"workspace_and_operator_preview": "passed", "image_draft_preservation": "passed",
                      "account_isolation_and_legacy_urls": "passed"}))


if __name__ == "__main__":
    main()
