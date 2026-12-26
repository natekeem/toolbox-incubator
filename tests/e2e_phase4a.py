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
        page.get_by_role("button", name="개별 정책", exact=True).click()
        optional = page.get_by_test_id("preset-checkbox-preset.biz-finance-proof")
        detail = optional.locator("..").get_by_role("button", name="상세 정보", exact=False)
        detail.click()
        detail_dialog = page.get_by_role("dialog")
        expect(detail_dialog).to_be_visible()
        assert detail_dialog.evaluate("(el) => getComputedStyle(el).cursor") == "default"
        page.keyboard.press("Escape")
        page.get_by_role("button", name="자동 탐지", exact=True).click()
        expect(optional).to_be_hidden()
        expect(page.get_by_test_id("sidebar-policy-search")).to_be_disabled()
        with page.expect_response(lambda response: response.url.endswith("/api/text-masking/mask")):
            page.get_by_test_id("run-text-masking-btn").click()
        page.wait_for_function("""() => {
          const source = document.querySelector('[data-testid="text-masking-input"]');
          const result = document.querySelector('[data-testid="highlight-preview-box"]');
          return result && Math.abs(source.getBoundingClientRect().top - result.getBoundingClientRect().top) < 2;
        }""")
        settings = page.get_by_role("complementary", name="결과 옵션")
        expect(settings).to_be_visible()
        expect(page.get_by_role("log")).to_contain_text("텍스트 탐지를 완료했습니다.")
        expect(page.get_by_role("checkbox", name="기본 보안", exact=False).first).to_be_checked()
        expect(page.get_by_role("checkbox", name="기본 보안", exact=False).first).to_be_disabled()
        expect(page.get_by_text("탐지된 그룹", exact=False)).to_contain_text("기본 보안")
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
        hit_row = settings.locator(".tm-hit-list button").first
        hit_row.click()
        expect(page.get_by_role("group", name="영역 작업")).to_be_visible()
        hit_row.click()
        expect(page.get_by_role("group", name="영역 작업")).to_have_count(0)
        hit.click()
        page.get_by_test_id("text-masking-shell").get_by_text("마스킹 결과", exact=True).click()
        expect(page.get_by_role("group", name="영역 작업")).to_have_count(0)
        page.get_by_test_id("manual-phrase-input").fill("Public")
        page.get_by_test_id("add-manual-phrase-btn").click()
        directory = settings.get_by_role("region", name="탐지 영역")
        rows = directory.locator(".tm-hit-list button")
        expect(rows).to_have_count(2)
        rows.first.click()
        expect(page.get_by_role("group", name="영역 작업")).to_be_visible()
        page.keyboard.press("Escape")
        result_header = page.get_by_role("region", name="마스킹 결과 직접 편집기")
        result_header.get_by_test_id("reset-result-btn").click()
        expect(rows).to_have_count(1)
        result_header.get_by_test_id("undo-masking-btn").focus()
        page.keyboard.press("Control+Z")
        expect(rows).to_have_count(2)
        expect(page.get_by_role("log")).to_contain_text("처음 탐지한 마스킹 영역으로 복원했습니다.")
        expect(page.get_by_role("log")).to_contain_text("마스킹 결과 편집을 실행 취소했습니다.")
        settings.get_by_test_id("clear-all-detections-btn").click()
        expect(page.get_by_test_id("highlight-preview-box").locator(".tm-hit-token.mandatory.masked")).to_have_count(1)
        expect(page.get_by_test_id("highlight-preview-box")).not_to_contain_text("qa@example.test")
        settings.get_by_test_id("apply-all-detections-btn").click()
        page.get_by_test_id("human-review-checkbox").check()
        with page.expect_response(lambda response: response.url.endswith("/api/text-masking/transform")) as rendered:
            page.get_by_test_id("operator-btn-asterisk").click()
        assert rendered.value.ok
        expect(page.get_by_test_id("human-review-checkbox")).not_to_be_checked()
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
        page.set_viewport_size({"width": 1280, "height": 768})
        for label in ("정책 그룹", "개별 정책"):
            page.get_by_role("button", name=label, exact=True).click()
            sidebar_body = page.get_by_role("complementary", name="정책 및 실행 설정").locator(".tm-sidebar-scroll")
            size = sidebar_body.evaluate("node => [node.scrollHeight, node.clientHeight]")
            assert size[0] <= size[1] + 1, (label, size)
        page.get_by_role("button", name="자동 탐지", exact=True).click()
        page.get_by_test_id("open-guide-modal-btn").click()
        guide = page.get_by_role("dialog", name="텍스트 마스킹 가이드")
        expect(guide.locator(".sm-guide-steps li")).to_have_count(3)
        expect(guide.locator("footer").get_by_role("button", name="닫기")).to_be_visible()
        guide.get_by_role("button", name="닫기").click()
        page.set_viewport_size({"width": 1440, "height": 900})
        page.get_by_test_id("tab-image").click()
        image_sidebar = page.get_by_role("complementary", name="정책 및 실행 설정").bounding_box()
        for axis in ("x", "y", "width", "height"):
            assert abs(text_sidebar[axis] - image_sidebar[axis]) < 2, (axis, text_sidebar, image_sidebar)
        page.set_viewport_size({"width": 1280, "height": 768})
        for label in ("정책 그룹", "개별 정책"):
            page.get_by_role("button", name=label, exact=True).click()
            sidebar_body = page.get_by_role("complementary", name="정책 및 실행 설정").locator(".tm-sidebar-scroll")
            size = sidebar_body.evaluate("node => [node.scrollHeight, node.clientHeight]")
            assert size[0] <= size[1] + 1, (label, size)
        page.get_by_role("button", name="자동 탐지", exact=True).click()
        page.get_by_role("button", name="가이드", exact=True).click()
        image_guide = page.get_by_role("dialog", name="이미지 마스킹 가이드")
        expect(image_guide.locator(".sm-guide-steps li")).to_have_count(3)
        image_guide.get_by_role("button", name="닫기").click()
        page.set_viewport_size({"width": 1440, "height": 900})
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
        location = stage.bounding_box()
        page.mouse.move(location["x"] + 210, location["y"] + 220)
        page.mouse.down()
        page.mouse.move(location["x"] + 90, location["y"] + 220, steps=5)
        page.mouse.up()
        assert stage.evaluate("(element) => element.scrollLeft") > 0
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
        assert editor.locator(".im-viewport.is-fit").count() == 0
        log = editor.get_by_role("log")
        expect(log).to_contain_text("탐지 완료")
        page.get_by_role("button", name="개별 정책", exact=True).click()
        page.get_by_role("button", name="전체 해제").first.click()
        expect(log).to_contain_text("탐지 설정이 변경")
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
        expect(log.locator("li").last).to_contain_text("탐지 완료")
        expect(log).to_contain_text("탐지 설정이 변경")
        expect(editor.locator(".im-region")).to_have_count(area_count)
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
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.evaluate('''async () => {
            const canvas = document.createElement('canvas');
            canvas.width = 800;
            canvas.height = 1600;
            const context = canvas.getContext('2d');
            context.fillStyle = 'white';
            context.fillRect(0, 0, canvas.width, canvas.height);
            context.fillStyle = 'black';
            context.font = '54px Arial';
            context.fillText('qa@example.test', 55, 190);
            context.fillText('02-1234-5678', 55, 380);
            context.fillText('Unmasked sample words', 55, 575);
            const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
            await navigator.clipboard.write([new ClipboardItem({'image/png': blob})]);
        }''')
        editor.focus()
        page.keyboard.press("Control+V")
        expect(editor.get_by_label("원본 이미지")).to_be_visible()
        props = editor.locator(".im-region-properties select").first
        expect(props).to_be_disabled()
        assert editor.locator(".im-viewport").first.evaluate(
            "(el) => el.scrollHeight <= el.clientHeight + 1 && el.scrollWidth <= el.clientWidth + 1")
        with page.expect_response(lambda r: r.url.endswith("/api/image-masking/detect")) as before:
            page.get_by_role("button", name="자동 마스킹").click()
        assert before.value.ok
        before_regions = before.value.json()["data"]["regions"]
        def rule_ids(regions):
            return {rid for region in regions for rid in region["rule_ids"]}

        expect(editor.get_by_label("마스킹 미리보기")).to_be_visible()
        assert "pii.contact.phone_landline" in rule_ids(before_regions)
        assert all(editor.locator(".im-viewport").evaluate_all(
            "(panes) => panes.map(el => el.scrollHeight <= el.clientHeight + 1 && el.scrollWidth <= el.clientWidth + 1)"))
        page.get_by_role("button", name="개별 정책", exact=True).click()
        page.get_by_role("button", name="전체 해제").first.click()
        with page.expect_response(lambda r: r.url.endswith("/api/image-masking/detect")) as after:
            page.get_by_role("button", name="전체 재탐지").click()
        assert after.value.ok
        after_data = after.value.json()["data"]
        after_ids = rule_ids(after_data["regions"])
        geometry = after_data["ocr_blocks"]
        assert sum(block["kind"] == "word" for block in geometry if block["bbox"][1] > 475) >= 3, geometry
        assert all(set(block) <= {"id", "bbox", "confidence", "kind", "text"} for block in geometry)
        assert any("Unmasked" in block.get("text", "") for block in geometry)
        assert "pii.contact.email" in after_ids and "pii.contact.phone_landline" not in after_ids, after_ids
        expect(editor.locator(".im-region-list .im-region-row").first).to_be_enabled()
        editor.locator(".im-region-list .im-region-row").first.click()
        expect(props).to_be_enabled()
        editor.get_by_label("영역과 탐지 상태를 검토했습니다.").check()
        editor.get_by_role("button", name="이미지 복사", exact=True).click()
        expect(editor.get_by_role("log")).to_contain_text("검토한 이미지를 복사했습니다.")
        assert "image/png" in page.evaluate("async () => (await navigator.clipboard.read())[0].types")
        word_index = next(index for index, block in enumerate(geometry) if block["bbox"][1] > 475)
        word = editor.get_by_test_id("image-ocr-block").nth(word_index)
        word.hover()
        tooltip = page.get_by_role("tooltip")
        expect(tooltip).to_contain_text("OCR 인식 점수")
        expect(tooltip).to_contain_text(geometry[word_index]["text"])
        assert tooltip.bounding_box()["y"] + tooltip.bounding_box()["height"] <= word.bounding_box()["y"]
        expect(tooltip.get_by_text("이미지 좌표", exact=True)).to_be_visible()
        assert tooltip.evaluate("(el) => el.clientHeight >= el.scrollHeight - 1")
        word.click()
        expect(word).to_have_attribute("aria-pressed", "true")
        editor.get_by_role("button", name="영역 피드백", exact=True).click()
        feedback_dialog = page.get_by_role("dialog", name="영역 피드백")
        expect(feedback_dialog.get_by_label("문제 유형")).to_have_value("missed")
        with page.expect_response(lambda r: r.url.endswith("/api/image-masking/feedback")) as sent:
            feedback_dialog.get_by_role("button", name="피드백 보내기", exact=True).click()
        assert sent.value.ok, sent.value.status
        expect(feedback_dialog).to_have_count(0)
        expect(editor.get_by_role("log")).to_contain_text("영역 피드백을 보냈습니다.")
        x, y, _, _ = geometry[word_index]["bbox"]
        assert sent.value.request.post_data_json["grid_cell"] == [x * 5 // 800, y * 5 // 1600]
        existing = editor.locator(".im-region").count()
        inline_actions = editor.locator(".im-region-actions")
        expect(inline_actions.get_by_role("button", name="영역 피드백", exact=True)).to_be_visible()
        inline_actions.get_by_role("button", name="마스킹 추가", exact=True).click()
        expect(editor.locator(".im-region")).to_have_count(existing + 1)
        padded = editor.locator(".im-region.selected").evaluate("""(el) => {
            const box = el.getBoundingClientRect();
            const canvas = el.parentElement.querySelector('canvas');
            const scaleX = canvas.width / canvas.getBoundingClientRect().width;
            const scaleY = canvas.height / canvas.getBoundingClientRect().height;
            return [box.width * scaleX, box.height * scaleY];
        }""")
        left, top, right, bottom = geometry[word_index]["bbox"]
        assert padded[0] > right - left and padded[1] > bottom - top
        expect(editor.get_by_label("모양", exact=True)).to_be_enabled()
        expect(editor.get_by_role("button", name="영역 피드백", exact=True)).to_be_visible()
        editor.get_by_role("button", name="원본 보기", exact=True).click()
        expect(editor.locator(".im-region")).to_have_count(0)
        editor.get_by_role("button", name="마스킹 보기", exact=True).click()
        expect(editor.locator(".im-region")).to_have_count(existing + 1)
        masks = editor.get_by_role("region", name="영역 목록")
        masks.get_by_role("button", name="수동 영역 (2) 피드백", exact=True).click()
        expect(feedback_dialog).to_be_visible()
        expect(feedback_dialog.get_by_label("문제 유형")).to_have_value("missed")
        feedback_dialog.get_by_role("button", name="닫기", exact=True).click()
        appearance = editor.locator(".im-appearance")
        controls = [appearance.get_by_label(name, exact=True) for name in ("모양", "채움", "색상")]
        assert len({round(control.bounding_box()["y"]) for control in controls}) == 1
        controls[1].select_option("pattern")
        controls[2].fill("#215599")
        page.wait_for_function("""() => {
          const region = document.querySelector('.im-region.selected');
          if (!region) return false;
          const canvas = region.parentElement.querySelector('canvas');
          const context = canvas.getContext('2d');
          const x = Math.round(parseFloat(region.style.left) * canvas.width / 100);
          const y = Math.round(parseFloat(region.style.top) * canvas.height / 100) + 2;
          const fill = context.getImageData(x + 1, y, 1, 1).data;
          const stripe = context.getImageData(x + 6, y, 1, 1).data;
          return fill[0] === 33 && fill[1] === 85 && fill[2] === 153 &&
            stripe[0] === 255 && stripe[1] === 255 && stripe[2] === 255;
        }""")
        log = editor.get_by_role("log")
        editor.focus()
        page.keyboard.press("Control+Z")
        expect(controls[2]).to_have_value("#000000")
        expect(log).to_contain_text("마스킹 편집을 실행 취소했습니다.")
        page.keyboard.press("Control+Shift+Z")
        expect(controls[2]).to_have_value("#215599")
        expect(log).to_contain_text("마스킹 편집을 다시 실행했습니다.")
        editor.get_by_role("button", name="초기화", exact=True).click()
        expect(editor.locator(".im-region")).to_have_count(existing)
        expect(log).to_contain_text("초기 마스킹 결과로 복원했습니다.")
        expect(editor.get_by_role("button", name="초기화", exact=True)).to_be_disabled()
        editor.get_by_role("button", name="실행 취소", exact=True).click()
        expect(editor.locator(".im-region")).to_have_count(existing + 1)
        expect(editor.get_by_role("button", name="다시 실행", exact=True)).to_be_enabled()
        panel_body = editor.locator(".im-panel-body")
        footer_top = editor.locator(".im-release-bar").bounding_box()["y"]
        panel_body.evaluate("(node) => { node.scrollTop = node.scrollHeight; }")
        assert abs(editor.locator(".im-release-bar").bounding_box()["y"] - footer_top) < 1
        expect(editor.get_by_role("button", name="부분 재탐지", exact=True)).to_be_visible()
        footer = editor.locator(".im-export-actions")
        boxes = [button.bounding_box() for button in footer.get_by_role("button").all()]
        assert abs(boxes[0]["width"] - boxes[1]["width"]) < 2
        assert footer.bounding_box()["width"] >= editor.locator(".im-release-bar").bounding_box()["width"] - 25
        page.get_by_label("정책 검색").fill("Excel")
        page.get_by_role("button", name="Excel / CSV / TSV 데이터 상세 정보").click()
        details = page.get_by_role("dialog", name="Excel / CSV / TSV 데이터")
        rules = details.get_by_role("navigation", name="탐지 규칙 목록")
        rules.get_by_role("button", name="고객사 패턴 일치").click()
        selected_rule = details.get_by_role("region", name="선택한 탐지 규칙")
        expect(selected_rule.get_by_text("규칙 ID", exact=True)).to_be_visible()
        expect(selected_rule.get_by_text("정규식 패턴", exact=True)).to_be_visible()
        header_y = details.locator("header").bounding_box()["y"]
        close_y = details.get_by_role("button", name="닫기").bounding_box()["y"]
        selected_rule.evaluate("(node) => { node.scrollTop = node.scrollHeight; }")
        assert abs(details.locator("header").bounding_box()["y"] - header_y) < 1
        assert abs(details.get_by_role("button", name="닫기").bounding_box()["y"] - close_y) < 1
        expect(details.get_by_text("CUST-DEMO-0108", exact=True)).to_be_visible()
        expect(details.get_by_text("PUBLIC-DEMO-0108", exact=True)).to_be_visible()
        page.screenshot(path=str(out / "image-policy-detail.png"))
        details.get_by_role("button", name="닫기").click()
        page.get_by_label("정책 검색").fill("연구개발 문서")
        page.get_by_role("button", name="연구개발 문서 상세 정보", exact=True).click()
        rnd_dialog = page.get_by_role("dialog", name="연구개발 문서", exact=True)
        rules = rnd_dialog.get_by_role("navigation", name="탐지 규칙 목록")
        selected_rule = rnd_dialog.get_by_role("region", name="선택한 탐지 규칙")
        rules.get_by_role("button", name="과제코드 키워드 포함").click()
        expect(selected_rule.get_by_text("포함할 키워드", exact=True)).to_be_visible()
        rules.get_by_role("button", name="과제코드 문맥 탐지").click()
        expect(selected_rule.get_by_text("탐지 시작 항목명", exact=True)).to_be_visible()
        expect(selected_rule).to_contain_text("등호(=)")
        page.screenshot(path=str(out / "image-policy-context.png"))
        rnd_dialog.get_by_role("button", name="닫기").click()
        page.get_by_label("정책 검색").clear()
        panel_body.evaluate("(node) => { node.scrollTop = 0; }")
        page.screenshot(path=str(out / "image-portrait.png"))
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
