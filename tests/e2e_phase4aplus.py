
import csv
import io
import json
import os
import uuid
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from PIL import Image, ImageDraw, ImageFont
from image_masking_fixture import BASE, ROOT


def make_image():
    image = Image.new("RGB", (1000, 360), "white")
    font = ImageFont.truetype("malgun.ttf", 52)
    ImageDraw.Draw(image).text((55, 100), "010-1234-5678", fill="black", font=font)
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def main():
    out = ROOT / ".local-runtime/phase4aplus/evidence"
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True, executable_path=os.getenv("MASKING_BROWSER_EXE"))
        context = browser.new_context(viewport={"width": 1440, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
        page = context.new_page()
        page.set_default_timeout(12000)
        tag = uuid.uuid4().hex[:6]
        template_title = "Synthetic Table " + tag
        policy_title = "Synthetic Shared " + tag
        collection_title = "Synthetic Collection " + tag
        page.goto(BASE + "/login")
        page.get_by_role("button", name="User 1", exact=False).click()
        page.goto(BASE + "/tools/security-masking")
        text = page.get_by_test_id("text-masking-input")
        expect(text).to_have_value("")
        divider = page.get_by_role("separator", name="원본과 결과 너비 조절")
        initial_width = text.bounding_box()["width"]
        divider.press("ArrowRight")
        assert text.bounding_box()["width"] > initial_width
        divider.dblclick()
        text.fill("Synthetic public summary and contact qa@example.test")
        page.get_by_test_id("run-text-masking-btn").click()
        result = page.get_by_test_id("highlight-preview-box")
        expect(result).to_be_visible()
        assert abs(text.bounding_box()["y"] - result.bounding_box()["y"]) < 2
        page.screenshot(path=str(out / "text-1440.png"))
        common = page.locator(".tm-common-toolbar")
        expect(common.get_by_test_id("load-file-btn")).to_be_visible()
        original_text = '첫 줄, 쉼표 포함\n둘째 "텍스트" 줄\n마지막, 문장, 유지'
        text.fill(original_text)
        sidebar = page.get_by_role("complementary", name="정책 및 실행 설정")
        sidebar.get_by_role("button", name="설정 패널 접기").click()
        expand = sidebar.get_by_role("button", name="설정 패널 펼치기")
        expect(sidebar.get_by_role("button")).to_have_count(1)
        rail_box, expand_box = sidebar.bounding_box(), expand.bounding_box()
        assert expand_box["x"] >= rail_box["x"] and expand_box["x"] + expand_box["width"] <= rail_box["x"] + rail_box["width"]
        expand.click()
        common.get_by_test_id("center-mode-table").click()
        transition = page.get_by_role("dialog", name="표 모드로 전환할까요?")
        expect(transition).to_be_visible()
        transition.get_by_role("button", name="취소").click()
        expect(text).to_have_value(original_text)
        common.get_by_test_id("center-mode-table").click()
        transition.get_by_role("button", name="초기화하고 전환").click()
        converted = page.get_by_role("region", name="원본 표")
        expect(converted.locator("tbody td")).to_have_count(16)
        assert all(not field.input_value() for field in converted.locator(".sg-grid input").all())
        sidebar.get_by_role("button", name="설정 패널 접기").click()
        expect(sidebar.get_by_role("button")).to_have_count(1)
        sidebar.get_by_role("button", name="설정 패널 펼치기").click()
        common.get_by_test_id("sample-select").select_option("csv-analysis-utility")
        expect(converted.locator("thead th")).to_have_count(12)
        common.get_by_test_id("center-mode-text").click()
        back = page.get_by_role("dialog", name="텍스트 모드로 전환할까요?")
        expect(back).to_be_visible()
        back.get_by_role("button", name="취소").click()
        expect(converted.locator("thead th")).to_have_count(12)
        common.get_by_test_id("center-mode-text").click()
        back.get_by_role("button", name="초기화하고 전환").click()
        expect(text).to_have_value("")
        common.get_by_test_id("center-mode-table").click()
        expect(converted.locator("tbody td")).to_have_count(16)
        common.get_by_test_id("sample-select").select_option("csv-analysis-utility")
        page.get_by_test_id("clear-input-btn").click()
        reset = page.get_by_role("dialog", name="전체 초기화할까요?")
        expect(reset).to_be_visible()
        reset.press("Escape")
        expect(converted.locator("thead th")).to_have_count(12)
        page.get_by_test_id("clear-input-btn").click()
        reset.get_by_role("button", name="전체 초기화").click()
        original = page.get_by_role("region", name="원본 표")
        masked = page.get_by_role("region", name="결과 표")
        expect(original.locator("tbody td")).to_have_count(16)
        assert all(not field.input_value() for field in original.locator(".sg-grid input").all())
        assert original.locator("thead th").nth(1).bounding_box()["width"] <= 70
        actions = original.get_by_role("group", name="원본 표 편집")
        expect(actions.get_by_role("button", name="전체 삭제")).to_be_visible()
        table_run = page.get_by_role("complementary", name="정책 및 실행 설정").get_by_test_id("table-apply-masking-btn")
        expect(table_run).to_be_visible()
        expect(table_run).to_be_disabled()
        expect(masked.locator("tbody td")).to_have_count(16)
        original.get_by_label("열 1 이름", exact=True).fill("contact")
        cell = original.get_by_label("1행 1열", exact=True)
        cell.fill("synthetic")
        cell.evaluate(r"""element => {
          const data = new DataTransfer();
          data.setData('text/plain', 'qa@example.test\t12.7\t정상\t"sample, checked"\t=1+1\nqa@example.test\t15.1\t확인\t""\tplain');
          element.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true}));
        }""")
        expect(original.get_by_label("1행 5열", exact=True)).to_have_value("=1+1")
        original.get_by_label("4행 1열", exact=True).hover()
        add_last_row = original.get_by_role("button", name="4행 뒤에 행 추가", exact=True)
        expect(add_last_row).to_have_css("opacity", "1")
        add_last_row.click()
        expect(original.locator("tbody tr")).to_have_count(5)
        original.get_by_label("5행 1열", exact=True).click()
        page.get_by_role("button", name="선택 행 삭제").click()
        expect(original.locator("tbody tr")).to_have_count(4)
        original.get_by_label("열 5 이름", exact=True).hover()
        add_last_column = original.get_by_role("button", name="5열 뒤에 열 추가", exact=True)
        expect(add_last_column).to_have_css("opacity", "1")
        add_last_column.click()
        expect(original.locator("thead th")).to_have_count(7)
        original.get_by_label("열 6 이름", exact=True).click()
        page.get_by_role("button", name="원본 열 삭제").click()
        expect(original.locator("thead th")).to_have_count(6)
        original.get_by_label("1행 1열", exact=True).click()
        props = page.get_by_role("region", name="열 속성")
        props.get_by_label("열 처리", exact=True).select_option("keep")
        props.get_by_label("출력 열 이름").fill("masked-contact")
        original.get_by_label("1행 3열", exact=True).click()
        props.get_by_label("열 처리", exact=True).select_option("drop")
        original.get_by_label("열 1 이름", exact=True).hover()
        original.get_by_role("button", name="1열 뒤에 열 추가", exact=True).click()
        expect(original.get_by_label("1행 2열", exact=True)).to_have_value("")
        expect(original.get_by_label("1행 3열", exact=True)).to_have_value("12.7")
        actions.get_by_role("button", name="실행 취소").click()
        expect(original.get_by_label("1행 2열", exact=True)).to_have_value("12.7")
        actions.get_by_role("button", name="다시 실행").click()
        expect(original.get_by_label("1행 3열", exact=True)).to_have_value("12.7")
        actions.get_by_role("button", name="실행 취소").click()
        original.get_by_label("1행 1열", exact=True).hover()
        original.get_by_role("button", name="1행 뒤에 행 추가", exact=True).click()
        expect(original.get_by_label("2행 1열", exact=True)).to_have_value("")
        expect(original.get_by_label("3행 2열", exact=True)).to_have_value("15.1")
        actions.get_by_role("button", name="실행 취소").click()
        with page.expect_response(lambda response: "/api/text-masking/" in response.url and response.url.endswith("/apply-table")) as applied:
            page.get_by_test_id("table-apply-masking-btn").click()
        assert applied.value.ok, applied.value.text()
        expect(masked.get_by_text("삭제됨")).to_be_visible()
        expect(masked.get_by_text("masked-contact")).to_be_visible()
        expect(masked.get_by_test_id("table-result-cell-0-1")).to_have_text("12.7")
        expect(masked.get_by_test_id("table-result-cell-0-0")).not_to_have_text("qa@example.test")
        expect(page.get_by_role("navigation", name="표 페이지")).to_have_count(0)
        before = applied.value.json()["data"]["masked_cell_count"]
        default_style = page.get_by_label("표 기본 변환")
        next_style = "category_label" if default_style.input_value() != "category_label" else "asterisk"
        before_value = masked.get_by_test_id("table-result-cell-0-0").inner_text()
        with page.expect_response("**/api/text-masking/apply-table") as converted_style:
            default_style.select_option(next_style)
        assert converted_style.value.json()["data"]["masked_cell_count"] == before
        expect(masked.get_by_test_id("table-result-cell-0-0")).not_to_have_text(before_value)
        expect(masked.get_by_test_id("table-result-cell-0-0")).not_to_have_text("qa@example.test")
        expect(page.get_by_test_id("download-masked-btn")).to_be_disabled()
        original.get_by_label("1행 1열", exact=True).click()
        with page.expect_response("**/api/text-masking/apply-table") as column_style:
            props.get_by_label("열 변환", exact=True).select_option("asterisk" if next_style == "category_label" else "category_label")
        assert column_style.value.json()["data"]["masked_cell_count"] == before
        expect(masked.get_by_test_id("table-result-cell-0-1")).to_have_text("12.7")
        original.get_by_label("1행 2열", exact=True).click()
        expect(masked.get_by_test_id("table-result-cell-0-1")).to_have_class("sg-selected")
        page.screenshot(path=str(out / "table-1440.png"))
        page.set_viewport_size({"width": 1280, "height": 768})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        source_scroll = original.locator(".sg-scroll")
        source_scroll.evaluate("(element) => { element.scrollLeft = 150; element.dispatchEvent(new Event('scroll')); }")
        assert masked.locator(".sg-scroll").evaluate("(element) => element.scrollLeft") == source_scroll.evaluate("(element) => element.scrollLeft")
        page.screenshot(path=str(out / "table-1280.png"))
        page.get_by_test_id("human-review-checkbox").check()
        for name, delimiter in (("csv", ","), ("tsv", "\t"), ("txt", "\t")):
            page.get_by_label("표 출력 형식").select_option(name)
            with page.expect_download() as download:
                page.get_by_test_id("download-masked-btn").click()
            assert download.value.suggested_filename.endswith("." + name)
            content = Path(download.value.path()).read_text(encoding="utf-8")
            rows = list(csv.reader(io.StringIO(content), delimiter=delimiter))
            assert rows[0][0] == "masked-contact" and len(rows[0]) == 4
            assert rows[1][1] == "12.7" and rows[1][-1].startswith("'=")
            with page.expect_response(lambda response: response.url.endswith("/api/text-masking/export")) as copied:
                page.get_by_test_id("copy-masked-btn").click()
            assert copied.value.ok
        original.get_by_label("1행 2열", exact=True).fill("99")
        expect(page.get_by_test_id("download-masked-btn")).to_be_disabled()
        page.get_by_test_id("tab-policies").click()
        page.get_by_role("button", name="정책 모음·작업 템플릿 관리", exact=True).click()
        page.get_by_role("button", name="새 작업 템플릿", exact=True).click()
        page.get_by_test_id("recipe-title-input").fill(template_title)
        with page.expect_response(lambda response: response.url.endswith("/recipes") and response.request.method == "POST") as saved:
            page.get_by_test_id("confirm-save-recipe-btn").click()
        assert saved.value.ok, saved.value.text()
        assert saved.value.json()["data"]["verify_conditions"]["table_columns"]
        page.get_by_test_id("tab-recipes").click()
        page.get_by_role("button", name=template_title).click()
        page.screenshot(path=str(out / "templates-1280.png"))
        page.get_by_role("button", name="현재 작업에 적용").click()
        expect(original.get_by_label("1행 2열", exact=True)).to_have_value("99")
        page.locator('input[type="file"][accept*=".csv"]').set_input_files({
            "name": "pagination.csv", "mimeType": "text/csv",
            "buffer": ("header\n" + "\n".join(f"sample-{i}" for i in range(1, 22))).encode(),
        })
        pages = page.get_by_role("navigation", name="표 페이지")
        expect(pages).to_contain_text("1–20행 / 전체 21행")
        pages.get_by_role("button", name="다음").click()
        expect(original.get_by_label("21행 1열", exact=True)).to_have_value("sample-21")
        page.get_by_test_id("tab-image").click()
        page.get_by_label("이미지 업로드").set_input_files({"name": "synthetic.png", "mimeType": "image/png", "buffer": make_image()})
        with page.expect_response(lambda response: response.url.endswith("/api/image-masking/detect")) as detected:
            page.get_by_role("button", name="자동 마스킹").click()
        assert detected.value.ok, detected.value.status
        assert detected.value.json()["data"]["regions"], "OCR sample did not produce a masking region"
        region = page.locator(".im-region").first
        region.hover()
        tooltip = page.get_by_role("tooltip")
        expect(tooltip).to_be_visible()
        assert not region.get_attribute("title")
        assert tooltip.evaluate("(el) => getComputedStyle(el).pointerEvents") == "none"
        page.screenshot(path=str(out / "image-tooltip-1280.png"))
        page.keyboard.press("Escape")
        expect(tooltip).to_have_count(0)
        image_copy = page.get_by_role("button", name="이미지 복사", exact=True)
        expect(image_copy).to_be_disabled()
        page.get_by_label("영역과 탐지 상태를 검토했습니다.").check()
        with page.expect_response(lambda response: response.url.endswith("/api/image-masking/export")) as copied_image:
            image_copy.click()
        assert copied_image.value.ok
        expect(page.get_by_text("검토한 이미지를 복사했습니다.", exact=True)).to_be_visible()
        assert "image/png" in page.evaluate("async () => (await navigator.clipboard.read()).flatMap(item => item.types)")
        page.get_by_test_id("tab-policies").click()
        readonly_policy = page.get_by_role("region", name="기본 제공 정책 상세")
        expect(readonly_policy).to_contain_text("6개 탐지 분야")
        field_order = readonly_policy.locator(".tm-policy-field h3").all_text_contents()
        page.get_by_test_id("pm-new-policy-btn").click()
        editable_policy = page.get_by_role("region", name="정책 설정")
        assert editable_policy.locator(".tm-policy-field h3").all_text_contents()[:len(field_order)] == field_order
        page.get_by_test_id("pm-open-rule-builder-btn").click()
        rule_modal = page.get_by_test_id("rule-builder-modal")
        expect(rule_modal).to_be_visible()
        assert rule_modal.bounding_box()["width"] >= 1150
        initial_height = rule_modal.bounding_box()["height"]
        for mode in ("column", "selection", "keyword", "label_context", "semantic", "regex", "examples"):
            rule_modal.get_by_test_id("rb-mode-" + mode).click()
            assert rule_modal.bounding_box()["height"] == initial_height
        rule_modal.get_by_test_id("rb-mode-selection").click()
        sample = rule_modal.get_by_test_id("rb-selection-textarea")
        sample.focus()
        assert sample.bounding_box()["x"] >= rule_modal.locator(".tm-rb-left").bounding_box()["x"] + 4
        for box in (sample, rule_modal.get_by_test_id("rb-positive-examples"), rule_modal.get_by_test_id("rb-negative-examples")):
            assert box.bounding_box()["height"] >= 110
        page.keyboard.press("Escape")
        expect(rule_modal).not_to_be_visible()
        page.get_by_test_id("pm-title-input").fill(policy_title)
        with page.expect_response(lambda response: response.url.endswith("/api/masking-policies") and
                                  response.request.method == "POST") as created:
            page.get_by_test_id("pm-save-policy-btn").click()
        assert created.value.ok, created.value.text()
        policy = created.value.json()["data"]
        page.get_by_test_id("pm-edit-policy-" + policy["id"]).click()
        expect(page.get_by_test_id("pm-title-input")).to_have_value(policy_title)
        page.get_by_test_id("pm-desc-input").fill("공유 전 설정 편집")
        with page.expect_response(lambda response: response.url.endswith("/" + policy["id"]) and
                                  response.request.method == "PUT") as updated:
            page.get_by_test_id("pm-save-policy-btn").click()
        assert updated.value.json()["data"]["description"] == "공유 전 설정 편집"
        expect(page.get_by_role("button", name="전사 공유 요청")).to_be_visible()
        with page.expect_response(lambda response: response.url.endswith("/share-request")) as requested:
            page.get_by_role("button", name="전사 공유 요청").click()
        assert requested.value.ok
        page.get_by_label("SSO 테스트 계정 전환").select_option("user2")
        page.get_by_test_id("tab-policies").click()
        expect(page.get_by_test_id("pm-select-policy-" + policy["id"])).to_have_count(0)
        page.get_by_label("SSO 테스트 계정 전환").select_option("admin")
        share_requests = "**/api/masking-policies/share-requests"
        page.route(share_requests, lambda route: route.fulfill(status=503, json={"detail": "Synthetic test outage"}))
        page.get_by_test_id("tab-policies").click()
        expect(page.get_by_role("region", name="기본 제공 정책 상세")).to_be_visible()
        expect(page.get_by_text("공유 요청 목록을 불러오지 못했습니다.")).to_be_visible()
        page.locator(".tm-preset-name").nth(1).click()
        expect(page.get_by_role("region", name="기본 제공 정책 상세")).to_contain_text("읽기 전용")
        expect(page.get_by_test_id("pm-save-policy-btn")).to_have_count(0)
        page.screenshot(path=str(out / "built-in-admin-share-unavailable-1280.png"))
        page.unroute(share_requests)
        page.get_by_role("button", name="다시 불러오기").click()
        expect(page.get_by_text("공유 요청 목록을 불러오지 못했습니다.")).to_have_count(0)
        page.screenshot(path=str(out / "built-in-admin-1280.png"))
        page.get_by_role("button", name="전사 공유", exact=True).click()
        page.get_by_text("전사 공유 요청 (", exact=False).click()
        pending = page.locator(".tm-policy-card").filter(has_text=policy_title)
        with page.expect_response(lambda response: "/share-requests/" in response.url) as approved:
            pending.get_by_role("button", name="공유 승인").click()
        assert approved.value.ok, approved.value.text()
        public_id = approved.value.json()["data"]["published_id"]
        page.get_by_label("SSO 테스트 계정 전환").select_option("user2")
        page.get_by_test_id("tab-policies").click()
        page.get_by_role("button", name="전사 공유", exact=True).click()
        page.get_by_role("button", name=policy_title, exact=False).click()
        expect(page.get_by_test_id("pm-save-policy-btn")).to_be_disabled()
        page.screenshot(path=str(out / "shared-policy-1280.png"))
        page.get_by_test_id("tab-image").click()
        expect(page.locator(".im-policy-options input[value='" + public_id + "']")).not_to_be_checked()
        page.get_by_test_id("tab-workspace").click()
        expect(page.get_by_test_id("open-save-recipe-btn")).to_have_count(0)
        page.get_by_test_id("tab-policies").click()
        page.get_by_role("button", name="정책 모음·작업 템플릿 관리", exact=True).click()
        page.get_by_role("button", name="새 정책 모음", exact=True).click()
        recipe_dialog = page.get_by_test_id("save-recipe-modal")
        expect(recipe_dialog.locator("footer").get_by_role("button", name="닫기")).to_be_visible()
        expect(recipe_dialog.locator("header").get_by_role("button", name="닫기")).to_have_count(0)
        page.get_by_label("종류").select_option("work_template")
        expect(recipe_dialog.locator("select.tm-full-select")).to_have_count(5)
        page.get_by_label("종류").select_option("policy_collection")
        page.get_by_test_id("recipe-title-input").fill(collection_title)
        with page.expect_response(lambda response: response.url.endswith("/recipes") and response.request.method == "POST") as collection:
            page.get_by_test_id("confirm-save-recipe-btn").click()
        assert collection.value.ok, collection.value.text()
        page.get_by_test_id("tab-policies").click()
        page.get_by_role("button", name="정책 모음·작업 템플릿 관리", exact=True).click()
        page.get_by_role("button", name=collection_title).click()
        page.get_by_role("button", name="설정 편집", exact=True).click()
        page.get_by_test_id("recipe-desc-input").fill("합성 정책 모음 설정 검증")
        with page.expect_response(lambda response: "/recipes/" in response.url and response.request.method == "PUT") as edited:
            page.get_by_test_id("confirm-save-recipe-btn").click()
        assert edited.value.ok, edited.value.text()
        expect(page.get_by_text("합성 정책 모음 설정 검증", exact=True)).to_be_visible()
        page.get_by_role("button", name="현재 작업에 적용").click()
        expect(page.get_by_test_id("text-masking-input")).to_be_visible()
        page.get_by_test_id("tab-policies").click()
        page.get_by_role("button", name="기본 제공", exact=True).click()
        page.locator(".tm-preset-name").nth(1).click()
        expect(page.get_by_role("region", name="기본 제공 정책 상세")).to_be_visible()
        page.screenshot(path=str(out / "built-in-1280.png"))
        page.get_by_role("button", name="개선 요청", exact=True).click()
        expect(page.get_by_test_id("feedback-form")).to_contain_text("관리자에게 전사 개선 요청")
        page.get_by_test_id("lf-token-input").fill("SYN-3867")
        with page.expect_response(lambda response: response.url.endswith("/learning/feedback")) as submitted:
            page.get_by_test_id("lf-submit-feedback-btn").click()
        assert submitted.value.ok, submitted.value.text()
        page.screenshot(path=str(out / "learning-user-1280.png"))
        page.get_by_label("SSO 테스트 계정 전환").select_option("admin")
        page.get_by_test_id("tab-learning").click()
        page.get_by_role("button", name="관리자 검토 페이지").click()
        expect(page.get_by_role("heading", name="관리자 개선 요청 검토")).to_be_visible()
        page.get_by_test_id("lf-feedback-history").locator("tbody tr").filter(has_text="전사 제안").first.click()
        organization_candidates = page.locator(".tm-candidate-item").filter(has_text="전사 제안")
        candidate = organization_candidates.filter(has=page.get_by_role("button", name="검토 시작")).first
        candidate.get_by_role("button", name="검토 시작").click()
        reviewing = organization_candidates.filter(has_text="검토 중").first
        bounds = page.locator(".lf-detail > section").evaluate_all("els => els.map(el => [el.clientWidth, el.clientHeight])")
        assert len(bounds) == 4 and all(max(axis) - min(axis) <= 1 for axis in zip(*bounds)), bounds
        reviewing.get_by_test_id("lf-positive").fill("SYN-3867")
        reviewing.get_by_test_id("lf-negative").fill("public")
        with page.expect_response(lambda response: response.url.endswith("/review")) as tested:
            reviewing.get_by_role("button", name="테스트 실행").click()
        assert tested.value.ok, tested.value.text()
        expect(organization_candidates.filter(has_text="테스트 완료").first).to_be_visible()
        page.screenshot(path=str(out / "learning-admin-1280.png"))
        browser.close()
    print(json.dumps({"browser": "passed", "screenshots": str(out)}))


if __name__ == "__main__":
    main()
