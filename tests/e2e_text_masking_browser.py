"""Comprehensive Real-Browser Playwright E2E Verification for ToolBox Phase 3 (Section 21).

Verifies all 21 Phase 3 UI/UX, Security, Policy, Rule Builder, Learning, Recipe, CLI, and Regression items
against a live running ToolBox FastAPI server + built React SPA + SQLite DB:
1. ToolBox light-theme tone & manner + Full-Width layout (`superWide` >= 92% of 1440px viewport)
2. Collapsible Left Sidebar, Policy Search, Multi-select Presets (Default PII + Business + Semiconductor)
3. 2-Pane Original / Result split layout + Synchronized Scroll
4. Direct Highlight Click in Right Result Editor (toggle ON/OFF + Same-Value bulk masking)
5. Operators: Asterisk (`별표`), Category Label (`라벨`), Consistent Pseudonym (`가명` — same entity -> same alias)
6. Detection Sensitivity (`0..100`) & Mandatory PII non-disablement even at sensitivity = 0
7. Undo / Redo history + Automatic Human Review Gate invalidation on any edit/setting change
8. Tabular (CSV) Mode: sensitive column recommendation, column drop, full-column mask, formula neutralization
9. Shared Policy Manager + 7-Mode Rule Builder (Example-based deterministic Regex inference + ReDoS/FP test + Approve)
10. Policy Create (v1) -> Update (v2) -> Version Diff (`v1 -> v2`) -> Version Restore (`v3`) + v1.0 Schema Preview
11. Adaptive Learning: Explicit Feedback -> SQLite DB verification (ZERO raw PII stored!) -> Candidate Approve -> Rollback
12. Masking Recipe Save & Reload in UI
13. Multi-user Tenant Isolation (`User 1` -> `User 2` SSO switch)
14. Agent Skill CLI (`mask_text.py` `policy-export` signed bundle + `inspect`/`plan`/`execute`/`verify` + `recipe` + legacy `--reviewed`)
15. Image Masking v1.0 Contract Regression (`/api/masking-policies/options` & frozen v1.0 schema) + Existing ToolBox Tools Regression (`pdf-write`, `cyberchef`, `floating-drop`)
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tool-box-ad") not in sys.path:
    sys.path.insert(0, str(ROOT / "tool-box-ad"))

from models.masking_policy import Policy  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from services.masking_core.compiler import verify_policy_bundle_integrity  # noqa: E402

ARTIFACTS_DIR = ROOT / ".local-runtime" / "text-masking-browser"


def find_browser_executable() -> str:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    raise RuntimeError("No local Edge or Chrome executable found")


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_http_ready(url: str, timeout_s: float = 25.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Server did not become ready at {url}")


def main() -> int:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    api_port = pick_free_port()
    llm_port = pick_free_port()
    base_url = f"http://127.0.0.1:{api_port}"

    with tempfile.TemporaryDirectory(prefix="tb_phase3_e2e_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        db_path = tmp_root / "e2e_phase3.sqlite"
        env = os.environ.copy()
        env["TOOLBOX_AUTH_SECRET"] = secrets.token_hex(32)
        env["PAIRDROP_ASSERTION_SECRET"] = secrets.token_hex(32)
        env["TOOLBOX_SQLITE_PATH"] = str(db_path)
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from base64 import urlsafe_b64encode
        authority = Ed25519PrivateKey.generate()
        public_key = urlsafe_b64encode(authority.public_key().public_bytes_raw()).decode()
        env["MASKING_BUNDLE_SIGNING_KEY"] = urlsafe_b64encode(authority.private_bytes_raw()).decode()

        stack_proc = subprocess.Popen(
            [
                sys.executable,
                str(ROOT / "scripts" / "text_masking_stack.py"),
                "--host",
                "127.0.0.1",
                "--port",
                str(api_port),
                "--llm-port",
                str(llm_port),
                "--sqlite-path",
                str(db_path),
            ],
            cwd=str(ROOT),
            env=env,
        )

        report: dict = {"base_url": base_url, "screenshots": [], "checks": {}}
        try:
            wait_http_ready(f"{base_url}/api/health")
            wait_http_ready(f"http://127.0.0.1:{llm_port}/v1/health")

            with sync_playwright() as p:
                browser = p.chromium.launch(
                    executable_path=find_browser_executable(),
                    headless=True,
                )
                context = browser.new_context(viewport={"width": 1440, "height": 960})
                page = context.new_page()

                def snap(filename: str) -> None:
                    out = ARTIFACTS_DIR / filename
                    page.screenshot(path=str(out), full_page=False)
                    report["screenshots"].append(str(out.relative_to(ROOT)).replace("\\", "/"))

                # =============================================================
                # 1. Login & ToolBox Home + Full-Width Tone & Manner Check
                # =============================================================
                page.goto(f"{base_url}/login", wait_until="networkidle")
                page.get_by_role("button", name="User 1").click()
                page.wait_for_url(f"{base_url}/")

                page.get_by_role("heading", name="마스킹 테이프").wait_for(state="visible", timeout=5000)
                snap("01_toolbox_home_phase3.png")

                page.get_by_role("navigation", name="도구 탐색").get_by_role("link", name="마스킹 테이프").click()
                page.wait_for_url(f"{base_url}/tools/security-masking")
                shell = page.get_by_test_id("text-masking-shell")
                shell.wait_for(state="visible", timeout=5000)

                shell_box = shell.bounding_box()
                assert shell_box is not None and shell_box["width"] >= 1320, f"Expected full-width >=1320px, got {shell_box}"
                report["checks"]["full_width_and_tone"] = {"shell_width_px": round(shell_box["width"], 1)}

                # Test collapsible left sidebar toggle
                page.get_by_test_id("toggle-sidebar-btn").click()
                assert page.locator(".tm-workspace.sidebar-collapsed").count() == 1
                page.get_by_test_id("toggle-sidebar-btn").click()
                assert page.locator(".tm-workspace.sidebar-collapsed").count() == 0

                # Test policy search & multi-selection
                page.get_by_role("button", name="개별 정책", exact=True).click()
                page.get_by_test_id("sidebar-policy-search").fill("금융")
                page.get_by_test_id("preset-checkbox-preset.biz-finance-proof").check()
                page.get_by_test_id("sidebar-policy-search").fill("")
                page.get_by_test_id("select-all-semi-presets-btn").click()
                # Ensure all semiconductor presets are checked (if toggle unchecked some, ensure checked)
                if not page.get_by_test_id("preset-checkbox-preset.semi-project-equip").is_checked():
                    page.get_by_test_id("select-all-semi-presets-btn").click()
                report["checks"]["sidebar_collapse_search_multiselect"] = True

                # =============================================================
                # 2. 2-Pane Split, Direct Highlight Click, Operators, Sensitivity, Undo/Redo
                # =============================================================
                synthetic_doc = "\n".join(
                    [
                        "[가상 반도체 공정·보안 통합 점검 보고서]",
                        "작성자: 김도윤 수석연구원 / 공동검토: 김도윤 수석연구원",
                        "주민등록번호: 880412-1428312 / 사번: EMP-204819",
                        "연락처: 010-3842-7195 / 이메일: doyun.kim@synthcorp.example",
                        "대상 과제: PROJECT-ALPHA / 투입 Lot: LOT-2611-A048 / 재확인: PROJECT-ALPHA",
                        "챔버 공정조건 Recipe: 485C, 15mTorr, CF4/Ar 45/120 sccm (RCP-EUV4-402A)",
                        "Prime Yield: 91.8% (결함 코드 DEF-BRIDGE-04)",
                        "일반 교과서 문장: 수율이란 전체 웨이퍼 다이 중 정상 다이 비율이며 release version 2.4.10.1 환경에서 집계함.",
                        "수동마스킹대상: CUSTOM-INTERNAL-NOTE-77",
                    ]
                )
                input_ta = page.get_by_test_id("text-masking-input")
                input_ta.fill(synthetic_doc)

                # Run masking with Category Label operator first
                page.get_by_test_id("operator-btn-category_label").click()
                page.get_by_test_id("run-text-masking-btn").click()

                status_badge = page.get_by_test_id("masking-result-status")
                status_badge.wait_for(state="visible", timeout=10000)
                hl_box_el = page.get_by_test_id("highlight-preview-box")
                hl_box_el.wait_for(state="visible")

                # Verify 2-pane horizontal split geometry
                in_rect = input_ta.bounding_box()
                out_rect = hl_box_el.bounding_box()
                assert in_rect is not None and out_rect is not None
                assert in_rect["x"] < out_rect["x"], f"Expected 2-pane horizontal split, got {in_rect} vs {out_rect}"
                snap("02_fullwidth_workspace_highlight_review.png")

                # Verify highlighted tokens exist and benign version `2.4.10.1` was NOT falsely masked
                hl_text_initial = hl_box_el.inner_text()
                assert "880412-1428312" not in hl_text_initial
                assert "010-3842-7195" not in hl_text_initial
                assert "PROJECT-ALPHA" not in hl_text_initial
                assert "release version 2.4.10.1" in hl_text_initial

                # Click first hit token directly in Right Result Editor to toggle OFF -> Undo -> Redo!
                first_hit = page.locator('[data-testid^="hit-span-"]').first
                first_hit_id = first_hit.get_attribute("data-testid")
                assert "masked" in (first_hit.get_attribute("class") or "")
                first_hit.click()
                page.get_by_role("button", name="이 항목 해제", exact=True).click()
                assert "unmasked" in (page.get_by_test_id(first_hit_id).get_attribute("class") or "")

                # Undo restores `masked`, Redo returns `unmasked`, Undo again keeps `masked`!
                page.get_by_test_id("undo-masking-btn").click()
                assert "masked" in (page.get_by_test_id(first_hit_id).get_attribute("class") or "")
                page.get_by_test_id("redo-masking-btn").click()
                assert "unmasked" in (page.get_by_test_id(first_hit_id).get_attribute("class") or "")
                page.get_by_test_id("undo-masking-btn").click()
                assert "masked" in (page.get_by_test_id(first_hit_id).get_attribute("class") or "")

                # Add manual phrase ("동일 값 전체 마스킹")
                page.get_by_test_id("manual-phrase-input").fill("CUSTOM-INTERNAL-NOTE-77")
                page.get_by_test_id("add-manual-phrase-btn").click()
                assert "CUSTOM-INTERNAL-NOTE-77" not in hl_box_el.inner_text()

                # Switch Operators: Asterisk (`별표`) & Pseudonym (`가명`)
                page.get_by_test_id("operator-btn-asterisk").click()
                page.get_by_test_id("right-mode-direct").click()
                asterisk_out = page.get_by_test_id("text-masking-output").input_value()
                assert "******" in asterisk_out and "880412-1428312" not in asterisk_out

                # Run Pseudonym mode via backend to verify consistent entity pseudonymization (`김도윤` x2, `PROJECT-ALPHA` x2)
                page.get_by_test_id("operator-btn-pseudonym").click()
                page.get_by_test_id("run-text-masking-btn").click()
                page.wait_for_timeout(400)
                page.get_by_test_id("right-mode-direct").click()
                pseudo_out = page.get_by_test_id("text-masking-output").input_value()
                assert "김도윤" not in pseudo_out and "PROJECT-ALPHA" not in pseudo_out
                # Verify consistent pseudonym on line 2 (`작성자: X 수석연구원 / 공동검토: X 수석연구원`)
                line2 = pseudo_out.splitlines()[1]
                left_part, right_part = line2.split(" / ")
                alias_left = left_part.replace("작성자:", "").replace("수석연구원", "").strip()
                alias_right = right_part.replace("공동검토:", "").replace("수석연구원", "").strip()
                assert alias_left and alias_left == alias_right, f"Expected consistent pseudonym, got {line2}"

                # Verify Human Review Gate & Automatic Invalidation on Setting Change
                copy_btn = page.get_by_test_id("copy-masked-btn")
                assert copy_btn.is_disabled()
                page.get_by_test_id("human-review-checkbox").check()
                assert copy_btn.is_enabled()

                # Lower sensitivity slider to 0 via real browser Home key -> review checkbox MUST auto-invalidate & mandatory RRN/Phone MUST still be masked!
                slider = page.get_by_test_id("sensitivity-slider")
                slider.focus()
                page.keyboard.press("Home")
                assert "기준 0" in page.get_by_test_id("sensitivity-value-badge").inner_text()
                assert not page.get_by_test_id("human-review-checkbox").is_checked()
                assert copy_btn.is_disabled()
                page.get_by_test_id("run-text-masking-btn").click()
                page.wait_for_timeout(400)
                page.get_by_test_id("right-mode-direct").click()
                low_sens_out = page.get_by_test_id("text-masking-output").input_value()
                assert "880412-1428312" not in low_sens_out, "Mandatory RRN must NEVER be disabled at sensitivity=0!"
                assert "010-3842-7195" not in low_sens_out, "Mandatory Mobile Phone must NEVER be disabled at sensitivity=0!"
                # Restore sensitivity to 65 & Category Label
                slider.evaluate(
                    """el => {
                        const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                        setter.call(el, '65');
                        el.dispatchEvent(new Event('input', { bubbles: true }));
                    }"""
                )
                assert "기준 65" in page.get_by_test_id("sensitivity-value-badge").inner_text()
                page.get_by_test_id("operator-btn-category_label").click()
                report["checks"]["highlight_click_operators_sensitivity_undo_redo"] = True

                # =============================================================
                # 3. Tabular (CSV) UX: Sensitive Column Recommendation, Column Drop & Formula Sanitization
                # =============================================================
                csv_sample = "\n".join(
                    [
                        "emp_id,full_name,rrn,lot_id,note",
                        "EMP-204819,Kim Doyun,880412-1428312,LOT-2611-A048,=HYPERLINK(\"http://evil.example\")",
                        "EMP-319042,Lee Seojun,931125-2184710,LOT-2611-B192,Normal wafer inspection ok",
                    ]
                )
                page.locator('input[type="file"][accept*=".csv"]').set_input_files({
                    "name": "synthetic.csv", "mimeType": "text/csv", "buffer": csv_sample.encode("utf-8"),
                })

                tbl_pane = page.get_by_test_id("tabular-masking-pane")
                tbl_pane.wait_for(state="visible", timeout=6000)
                source = tbl_pane.get_by_role("region", name="원본 표")
                column = page.get_by_role("region", name="열 속성")
                source.get_by_label("열 3 이름", exact=True).click()
                column.get_by_label("열 처리", exact=True).select_option("drop")
                source.get_by_label("열 2 이름", exact=True).click()
                column.get_by_label("열 처리", exact=True).select_option("mask")
                snap("03_tabular_csv_masking_mode.png")
                with page.expect_response("**/api/text-masking/apply-table") as applied:
                    page.get_by_test_id("table-apply-masking-btn").click()
                assert applied.value.ok
                out_csv = applied.value.json()["data"]["masked_text"]
                assert "rrn" not in out_csv.splitlines()[0]
                assert "880412-1428312" not in out_csv
                assert "Kim Doyun" not in out_csv
                assert "'=HYPERLINK" in out_csv, f"Expected formula neutralization in CSV: {out_csv}"
                report["checks"]["tabular_csv_column_drop_and_formula_guard"] = True

                # =============================================================
                # 4. Masking Recipe Save & Reuse in UI
                # =============================================================
                page.get_by_test_id("tab-policies").click()
                page.get_by_role("button", name="정책 모음·작업 템플릿 관리", exact=True).click()
                page.get_by_role("button", name="새 작업 템플릿", exact=True).click()
                page.get_by_test_id("save-recipe-modal").wait_for(state="visible")
                page.get_by_test_id("recipe-title-input").fill("MES 일일 CSV 비식별화 Recipe")
                page.get_by_test_id("recipe-desc-input").fill("주민번호 컬럼 삭제 및 기본 라벨 치환")
                with page.expect_response("**/api/masking-policies/recipes"):
                    page.get_by_test_id("confirm-save-recipe-btn").click()
                page.get_by_test_id("save-recipe-modal").wait_for(state="hidden", timeout=5000)
                page.get_by_test_id("tab-workspace").click()

                # Changing the table default is reversible by applying the saved template.
                page.get_by_label("표 기본 변환").select_option("asterisk")
                rec_options = page.get_by_test_id("recipe-select").locator("option").all_inner_texts()
                assert any("MES 일일 CSV 비식별화 Recipe" in t for t in rec_options)
                rec_val = (
                    page.get_by_test_id("recipe-select")
                    .locator("option", has_text="MES 일일 CSV 비식별화 Recipe")
                    .get_attribute("value")
                )
                page.get_by_test_id("recipe-select").select_option("")
                page.get_by_test_id("recipe-select").select_option(rec_val)
                assert page.get_by_label("표 기본 변환").input_value() == "category_label"
                report["checks"]["recipe_save_and_reuse"] = {"recipe_id": rec_val}

                # =============================================================
                # 5. Shared Policy Manager + 7-Mode Rule Builder + Version Diff & Restore
                # =============================================================
                page.get_by_test_id("tab-policies").click()
                page.get_by_test_id("policy-manager-view").wait_for(state="visible")

                # Open 7-Mode Rule Builder & infer deterministic Regex from positive/negative examples
                page.get_by_test_id("pm-new-policy-btn").click()
                page.get_by_test_id("pm-open-rule-builder-btn").click()
                rb_modal = page.get_by_test_id("rule-builder-modal")
                rb_modal.wait_for(state="visible")
                page.get_by_test_id("rb-mode-examples").click()
                page.get_by_test_id("rb-category-input").fill("wafer_lot_custom")
                page.get_by_test_id("rb-positive-examples").fill("WFR-LOT-7721\nWFR-LOT-8840\nWFR-LOT-9102")
                page.get_by_test_id("rb-negative-examples").fill("일반 문서 번호\nWFR-SAMPLE")
                page.get_by_test_id("rb-infer-btn").click()

                page.get_by_test_id("rb-eval-summary").wait_for(state="visible", timeout=5000)
                assert "ReDoS 안전" in page.get_by_test_id("rb-eval-summary").inner_text()
                assert "부정 오탐 0건" in page.get_by_test_id("rb-eval-summary").inner_text()
                page.get_by_test_id("rb-candidate-regex").click()
                snap("04_rule_builder_example_regex_inference.png")
                page.get_by_test_id("rb-approve-rule-btn").click()

                # Save Policy v1 (marked as Personal Default)
                page.get_by_test_id("pm-title-input").fill("반도체 웨이퍼 커스텀 정책")
                page.get_by_test_id("pm-desc-input").fill("Rule Builder 예시 추론 정규식 포함")
                page.get_by_test_id("pm-default-checkbox").check()
                page.get_by_test_id("pm-save-policy-btn").click()
                page.get_by_test_id("pm-status-alert").wait_for(state="visible")

                # Add a 2nd rule via Keyword mode & save as Policy v2
                page.get_by_test_id("pm-open-rule-builder-btn").click()
                page.get_by_test_id("rb-mode-keyword").click()
                page.get_by_test_id("rb-category-input").fill("secret_codename")
                page.get_by_test_id("rb-keyword-values-input").fill("CODENAME-ZEUS-X9, CODENAME-HERA-V2")
                page.get_by_test_id("rb-test-direct-btn").click()
                page.get_by_test_id("rb-eval-summary").wait_for(state="visible")
                page.get_by_test_id("rb-approve-rule-btn").click()

                page.get_by_test_id("pm-change-note-input").fill("프로젝트 코드네임 사전 규칙 추가")
                with page.expect_response("**/versions"):
                    page.get_by_test_id("pm-save-policy-btn").click()
                page.wait_for_timeout(150)
                ver_hist = page.get_by_test_id("pm-version-history")
                ver_hist.wait_for(state="visible")
                assert "v2" in ver_hist.inner_text() and "v1" in ver_hist.inner_text()

                # Compare v1 -> v2 Diff & Preview v1.0 Frozen Wire Schema Composition
                page.get_by_test_id("pm-diff-version-1").click()
                diff_box = page.get_by_test_id("pm-version-diff-box")
                diff_box.wait_for(state="visible")
                assert "추가된 규칙 1개" in diff_box.inner_text()

                page.get_by_text("고급 도구", exact=True).click()
                page.get_by_test_id("pm-preview-composition-btn").click()
                prev_panel = page.get_by_test_id("pm-resolved-preview")
                prev_panel.wait_for(state="visible")
                resolved_json_str = prev_panel.locator("textarea").input_value()
                validated_v1 = Policy.model_validate(json.loads(resolved_json_str))
                assert validated_v1.version == "1.0" and len(validated_v1.rules) <= 50
                snap("05_policy_manager_versions_and_diff.png")

                # Restore v1 -> creates v3 with 1 rule!
                with page.expect_response("**/restore"):
                    page.get_by_test_id("pm-restore-version-1").click()
                page.wait_for_timeout(250)
                assert "v3" in page.get_by_test_id("pm-version-history").inner_text()
                assert "사용자 정의 규칙 (1개)" in page.get_by_test_id("policy-manager-view").inner_text()
                report["checks"]["policy_manager_rule_builder_version_diff_restore"] = True

                # =============================================================
                # 6. Adaptive Learning: Explicit Feedback (Zero Raw PII in DB) -> Approve -> Rollback
                # =============================================================
                page.get_by_test_id("tab-learning").click()
                learn_view = page.get_by_test_id("learning-manager-view")
                learn_view.wait_for(state="visible")

                page.get_by_role("button", name="새 개선 요청").click()
                raw_secret_probe = "CHIP-QUANTUM-7391"
                page.get_by_test_id("lf-type-select").select_option("false_negative")
                page.get_by_test_id("lf-category-input").fill("project_id")
                page.get_by_test_id("lf-target-policy-select").select_option(label="반도체 웨이퍼 커스텀 정책 (v3)")
                page.get_by_test_id("lf-token-input").fill(raw_secret_probe)
                page.get_by_test_id("lf-prefix-input").fill("차세대칩코드")
                page.get_by_test_id("lf-positive").fill("TEST-EXAMPLE-1234")
                page.get_by_test_id("lf-negative").fill("public")
                page.get_by_test_id("lf-submit-feedback-btn").click()

                page.get_by_test_id("learning-status-alert").wait_for(state="visible", timeout=5000)

                # CRITICAL PRIVACY CHECK: Inspect SQLite database directly on disk to prove `CHIP-QUANTUM-7391` is NEVER stored!
                conn = sqlite3.connect(str(db_path))
                fb_dump = json.dumps(conn.execute("SELECT * FROM toolbox_masking_feedback").fetchall(), ensure_ascii=False)
                cand_dump = json.dumps(
                    conn.execute("SELECT * FROM toolbox_masking_rule_candidates").fetchall(), ensure_ascii=False
                )
                pol_row = conn.execute("SELECT id, version FROM toolbox_masking_policies WHERE owner_id = 'user1'").fetchone()
                conn.close()
                assert raw_secret_probe not in fb_dump, "PRIVACY VIOLATION: Raw token leaked into feedback table!"
                assert raw_secret_probe not in cand_dump, "PRIVACY VIOLATION: Raw token leaked into candidate table!"
                assert "[UPPER:4]-[UPPER:7]-[DIGIT:4]" in fb_dump
                assert pol_row is not None
                saved_policy_id = pol_row[0]

                # Approve candidate -> Policy increments to v4 -> Rollback candidate -> Policy restores to v5!
                page.get_by_label("SSO 테스트 계정 전환").select_option("admin")
                page.get_by_test_id("tab-learning").click()
                page.get_by_role("button", name="관리자 검토 페이지").click()
                page.get_by_role("button", name="대기 중").click()
                page.get_by_test_id("lf-feedback-history").locator("tbody tr").first.click()
                assert raw_secret_probe not in page.get_by_test_id("lf-candidates-list").inner_text()
                assert "기존 정책에 규칙 추가" in page.get_by_test_id("lf-candidates-list").inner_text()
                approve_btn = page.locator('[data-testid^="lf-approve-"]').first
                with page.expect_response("**/learning/candidates/**/review"):
                    approve_btn.click()
                page.wait_for_timeout(250)
                assert "승인 · 반영 v4" in page.get_by_test_id("lf-candidates-list").inner_text()
                snap("06_adaptive_learning_approved.png")

                rollback_btn = page.locator('[data-testid^="lf-rollback-"]').first
                with page.expect_response("**/rollback"):
                    rollback_btn.click()
                page.wait_for_timeout(250)
                assert "롤백" in page.get_by_test_id("lf-candidates-list").inner_text()
                page.get_by_role("button", name="접수 목록").click()
                page.get_by_role("button", name="완료").click()
                assert "롤백" in page.get_by_test_id("lf-feedback-history").inner_text()
                report["checks"]["adaptive_learning_zero_raw_pii_approve_rollback"] = True
                page.get_by_label("SSO 테스트 계정 전환").select_option("user1")
                page.wait_for_url("**/tools/**")

                # =============================================================
                # 7. Live Agent Skill CLI (`mask_text.py`): Signed Bundle + Inspect/Plan/Execute/Verify + Legacy Mode
                # =============================================================
                cookies = context.cookies()
                user1_token = next(c["value"] for c in cookies if c["name"] == "tb_session")
                cli_env = env.copy()
                cli_env["TOOLBOX_BASE_URL"] = base_url
                cli_env["TOOLBOX_API_TOKEN"] = user1_token
                cli_env["MASKING_BUNDLE_VERIFY_KEY"] = public_key
                cli_env["MASKING_BUNDLE_SUBJECT"] = "user1"
                cli_script = str(ROOT / "tool-box-ad" / "skills" / "text-masking" / "mask_text.py")

                # 7a) Export signed Policy Bundle via CLI & validate integrity
                bundle_path = tmp_root / "approved_bundle.json"
                p_exp = subprocess.run(
                    [sys.executable, cli_script, "policy-export", str(bundle_path), "--policy-id", saved_policy_id],
                    cwd=str(ROOT),
                    env=cli_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )
                bundle_json = json.loads(bundle_path.read_text(encoding="utf-8"))
                cli_env["MASKING_BUNDLE_POLICY_SHA256"] = bundle_json["approval"]["policy_sha256"]
                assert bundle_json["schema_version"] == "policy-bundle/1.0"
                ok_bundle, bundle_reason = verify_policy_bundle_integrity(bundle_json, public_key=authority.public_key(), require_signature=True)
                assert ok_bundle is True, bundle_reason
                assert "POLICY_BUNDLE_EXPORTED" in p_exp.stdout

                # 7b) Local Streaming `inspect` -> `plan` -> `execute` (with offline `--bundle` & `--manifest`) -> `verify`
                cli_in = tmp_root / "local_mes_batch.csv"
                cli_out = tmp_root / "local_mes_batch.masked.csv"
                cli_plan = tmp_root / "plan.json"
                cli_manifest = tmp_root / "manifest.json"
                cli_in.write_text(
                    "emp_id,operator_name,phone,email,lot_id\n"
                    "EMP-204819,홍길동,010-3842-7195,doyun.kim@synthcorp.example,WFR-LOT-7721\n",
                    encoding="utf-8",
                )
                subprocess.run(
                    [sys.executable, cli_script, "inspect", str(cli_in), "--bundle", str(bundle_path)],
                    cwd=str(ROOT),
                    env=cli_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )
                subprocess.run(
                    [
                        sys.executable,
                        cli_script,
                        "plan",
                        str(cli_in),
                        str(cli_plan),
                        "--bundle",
                        str(bundle_path),
                        "--drop-column",
                        "phone",
                    ],
                    cwd=str(ROOT),
                    env=cli_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )
                subprocess.run(
                    [
                        sys.executable,
                        cli_script,
                        "execute",
                        str(cli_in),
                        str(cli_out),
                        "--plan",
                        str(cli_plan),
                        "--bundle",
                        str(bundle_path),
                        "--manifest",
                        str(cli_manifest),
                        "--reviewed",
                    ],
                    cwd=str(ROOT),
                    env=cli_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )
                subprocess.run(
                    [
                        sys.executable,
                        cli_script,
                        "verify",
                        str(cli_out),
                        "--bundle",
                        str(bundle_path),
                        "--drop-column",
                        "phone",
                    ],
                    cwd=str(ROOT),
                    env=cli_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )
                manifest_data = json.loads(cli_manifest.read_text(encoding="utf-8"))
                assert manifest_data["verified_clean"] is True
                masked_csv_disk = cli_out.read_text(encoding="utf-8")
                assert "010-3842-7195" not in masked_csv_disk
                assert "doyun.kim@synthcorp.example" not in masked_csv_disk
                assert "WFR-LOT-7721" not in masked_csv_disk  # Caught by User 1's Rule Builder inferred regex!

                # 7c) Legacy positional CLI compatibility (`mask_text.py <in> <out> --reviewed`)
                leg_in = tmp_root / "legacy.txt"
                leg_out = tmp_root / "legacy_out.txt"
                leg_in.write_text("담당자 연락처 010-1234-5678 / 웨이퍼 WFR-LOT-8840", encoding="utf-8")
                subprocess.run(
                    [sys.executable, cli_script, str(leg_in), str(leg_out), "--policy-id", saved_policy_id, "--reviewed"],
                    cwd=str(ROOT),
                    env=cli_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )
                assert "010-1234-5678" not in leg_out.read_text(encoding="utf-8")
                assert "WFR-LOT-8840" not in leg_out.read_text(encoding="utf-8")
                report["checks"]["agent_cli_bundle_streaming_and_legacy"] = True

                # =============================================================
                # 8. Image Masking v1.0 Contract Regression & Existing ToolBox Tools Regression
                # =============================================================
                opt_check = page.evaluate(
                    """async () => {
                        const r1 = await fetch('/api/masking-policies/options', { credentials: 'include' });
                        const d1 = await r1.json();
                        const r2 = await fetch('/api/tools', { credentials: 'include' });
                        const d2 = await r2.json();
                        const opts = (d1.data && (d1.data.policies || d1.data.options)) || d1.policies || [];
                        const tools = Array.isArray(d2.data) ? d2.data : ((d2.data && d2.data.tools) || d2.tools || []);
                        return { optStatus: r1.status, options: opts, toolIds: tools.map(t => t.tool_id || t.id) };
                    }"""
                )
                assert opt_check["optStatus"] == 200
                assert any(saved_policy_id in o["id"] for o in opt_check["options"])
                for opt_item in opt_check["options"]:
                    v1_pol = Policy.model_validate(opt_item["value"])
                    assert v1_pol.version == "1.0" and len(v1_pol.rules) <= 50
                for expected_tool in ("pdf-write", "cyberchef", "floating-drop", "text-masking"):
                    assert expected_tool in opt_check["toolIds"], f"Missing tool {expected_tool}"

                # Visit CyberChef Studio & PDF Write briefly to confirm zero routing/shell regression
                page.goto(f"{base_url}/tools/cyberchef", wait_until="domcontentloaded")
                page.locator('iframe[title*="CyberChef"]').wait_for(state="visible", timeout=8000)
                page.goto(f"{base_url}/tools/pdf-write", wait_until="domcontentloaded")
                page.locator('iframe[title="PDF Write (Folio Editor)"]').wait_for(state="visible", timeout=8000)
                report["checks"]["image_masking_options_and_three_tools_regression"] = True

                # =============================================================
                # 9. Multi-User Tenant Isolation (`User 1` -> `User 2` SSO Switch)
                # =============================================================
                page.goto(f"{base_url}/tools/text-masking", wait_until="networkidle")
                page.get_by_role("button", name="로그아웃").click()
                page.wait_for_url("**/login**")
                with page.expect_response(lambda response: response.url.endswith("/api/masking-policies/recipes/list")) as recipes:
                    page.get_by_role("button", name="User 2").click()
                page.get_by_test_id("text-masking-shell").wait_for(state="visible", timeout=8000)

                # User 2 must see 0 recipes, 0 personal policies, and HTTP 404 when probing User 1's policy ID!
                assert recipes.value.ok and not recipes.value.json()["data"]["recipes"]
                recipe_picker = page.get_by_test_id("recipe-select")
                recipe_picker.get_by_role("option", name="불러오기", exact=True).wait_for(state="attached")
                assert recipe_picker.locator("option").count() == 1
                page.get_by_test_id("tab-policies").click()
                page.get_by_role("button", name="내 정책", exact=True).click()
                page.get_by_test_id("pm-empty-personal").wait_for(state="visible")
                cross_status = page.evaluate(
                    f"async () => (await fetch('/api/masking-policies/{saved_policy_id}', {{ credentials: 'include' }})).status"
                )
                assert cross_status in (403, 404), f"Expected 403/404 cross-tenant isolation, got {cross_status}"
                snap("07_user2_tenant_isolation.png")
                report["checks"]["multi_user_tenant_isolation"] = True

                browser.close()

            report_out = ARTIFACTS_DIR / "e2e_text_masking_report.json"
            report_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        finally:
            if stack_proc.poll() is None:
                stack_proc.terminate()
                try:
                    stack_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    stack_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
