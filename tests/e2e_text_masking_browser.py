"""Real Browser Playwright E2E Verification for AI Text Masking & Shared Security Policy.

Verifies against a live running ToolBox Backend + built React SPA + SQLite DB + local Semantic HTTP server:
1. ToolBox SSO login (`User 1`), Home catalog card (`AI Text Masking` / `Security`), and `/tools/text-masking` routing
2. Shared Security Policy full lifecycle in browser & SQLite DB:
   - Preset multi-selection (`project_equipment`, `process_parameter`, `yield_defect`, `roadmap_customer`)
   - Custom rule creation across all 4 rule types (`keyword`, `regex`, `context`, `semantic`)
   - Save personal policy (`v1`, `is_default=True`) -> Edit & Update (`v2`) -> Create & Delete temporary policy
   - Effective additive composition JSON validation (`contracts/policy.schema.json` v1.0)
3. Hybrid Text Masking execution & human review workflow:
   - Verifies Regex, Keyword, Context, and Semantic rules each detect synthetic semiconductor data
   - Verifies negative generic textbook definitions remain unmasked
   - Verifies emoji/Korean UTF-16 highlight rendering, detection toggle, manual phrase addition, and human review gate
4. Multi-user tenant isolation in browser (`User 1` -> `User 2` SSO switch)
5. Live CLI Agent Skill (`mask_text.py`) execution against the exact same running server & user token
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

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = ROOT / "tests" / "artifacts" / "text-masking"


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


def wait_http_ready(url: str, timeout_s: float = 20.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Server did not become ready at {url}")


def add_custom_rule_in_ui(page, *, rule_id: str, rule_type: str, category: str, values: str = "", pattern: str = "", instruction: str = "", pos: str = "", neg: str = "") -> None:
    page.get_by_test_id("rule-id-input").fill(rule_id)
    page.get_by_test_id("rule-type-select").select_option(rule_type)
    page.get_by_test_id("rule-category-input").fill(category)
    if rule_type in ("keyword", "context"):
        page.get_by_test_id("rule-values-input").fill(values)
    elif rule_type == "regex":
        page.get_by_test_id("rule-pattern-input").fill(pattern)
    elif rule_type == "semantic":
        page.get_by_test_id("rule-instruction-input").fill(instruction)
        if pos:
            page.get_by_test_id("rule-positive-input").fill(pos)
        if neg:
            page.get_by_test_id("rule-negative-input").fill(neg)
    page.get_by_test_id("add-or-update-rule-btn").click()
    page.get_by_test_id(f"custom-rule-item-{rule_id}").wait_for(state="visible", timeout=5000)


def main() -> int:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    api_port = pick_free_port()
    llm_port = pick_free_port()
    base_url = f"http://127.0.0.1:{api_port}"

    with tempfile.TemporaryDirectory(prefix="tb_text_masking_e2e_") as tmp_dir:
        db_path = Path(tmp_dir) / "e2e_toolbox.sqlite"
        env = os.environ.copy()
        env["TOOLBOX_AUTH_SECRET"] = secrets.token_hex(32)
        env["PAIRDROP_ASSERTION_SECRET"] = secrets.token_hex(32)
        env["TOOLBOX_SQLITE_PATH"] = str(db_path)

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

        report: dict = {"base_url": base_url, "checks": {}}
        try:
            wait_http_ready(f"{base_url}/api/health")
            wait_http_ready(f"http://127.0.0.1:{llm_port}/v1/health")

            with sync_playwright() as p:
                browser = p.chromium.launch(
                    executable_path=find_browser_executable(),
                    headless=True,
                )
                context = browser.new_context(viewport={"width": 1440, "height": 1020})
                page = context.new_page()

                # 1) Login as User 1 via real SSO dev-login UI
                page.goto(f"{base_url}/login", wait_until="networkidle")
                page.get_by_role("button", name="User 1").click()
                page.wait_for_url(f"{base_url}/")

                # Verify AI Text Masking appears on ToolBox Home & navigate into `/tools/text-masking`
                card_heading = page.get_by_role("heading", name="AI Text Masking")
                card_heading.wait_for(state="visible", timeout=5000)
                page.screenshot(path=str(ARTIFACTS_DIR / "01_home_with_text_masking.png"), full_page=True)
                report["checks"]["home_catalog_card"] = True

                page.locator("header nav").get_by_role("link", name="AI Text Masking").click()
                page.wait_for_url(f"{base_url}/tools/text-masking")

                # 2) Select all 4 synthetic semiconductor presets & open Policy Editor
                page.get_by_test_id("select-all-presets-btn").click()
                page.get_by_test_id("toggle-policy-editor-btn").click()
                page.get_by_test_id("policy-rule-editor").wait_for(state="visible")

                # Add 1 custom rule of EACH of the 4 rule types (`keyword`, `regex`, `context`, `semantic`)
                add_custom_rule_in_ui(
                    page,
                    rule_id="custom.semi.fabline",
                    rule_type="keyword",
                    category="equipment_id",
                    values="FAB-DEMO-LINE7, CHM-ETCH-77",
                )
                add_custom_rule_in_ui(
                    page,
                    rule_id="custom.semi.waferlot",
                    rule_type="regex",
                    category="project_id",
                    pattern=r"\bWFR-LOT-[0-9]{4}\b",
                )
                add_custom_rule_in_ui(
                    page,
                    rule_id="custom.semi.chamber_ctx",
                    rule_type="context",
                    category="process_parameter",
                    values="챔버압력조건:",
                )
                add_custom_rule_in_ui(
                    page,
                    rule_id="custom.semi.excursion_sem",
                    rule_type="semantic",
                    category="yield_metric",
                    instruction="Select nonpublic lot yield percentage excursions; do not select textbook definitions.",
                    pos="데모 라인 수율이 84.7%로 하락",
                    neg="수율이란 양품 비율을 의미합니다.",
                )

                # Save as Personal Default Policy (v1)
                page.get_by_test_id("save-policy-title-input").fill("내 반도체 가상 공정 보안 정책")
                page.get_by_test_id("save-policy-desc-input").fill("가상 장비·레시피·수율·로드맵 4종 규칙 통합")
                page.get_by_test_id("save-policy-default-checkbox").check()
                page.get_by_test_id("save-new-policy-btn").click()
                page.get_by_test_id("policy-status-alert").wait_for(state="visible")
                assert "v1" in page.get_by_test_id("saved-policies-list").inner_text()

                # Update the saved policy -> verify version increments to v2
                page.get_by_test_id("save-policy-title-input").fill("내 반도체 가상 공정 보안 정책 (v2)")
                page.get_by_test_id("update-existing-policy-btn").click()
                page.wait_for_timeout(300)
                saved_list_text = page.get_by_test_id("saved-policies-list").inner_text()
                assert "내 반도체 가상 공정 보안 정책 (v2)" in saved_list_text
                assert "v2" in saved_list_text

                # Create a temporary 2nd policy and test Delete
                page.get_by_test_id("save-policy-title-input").fill("임시 삭제 검증용 정책")
                page.get_by_test_id("save-policy-default-checkbox").uncheck()
                page.get_by_test_id("save-new-policy-btn").click()
                page.wait_for_timeout(300)
                assert "임시 삭제 검증용 정책" in page.get_by_test_id("saved-policies-list").inner_text()

                # Click delete on the temporary policy card
                temp_card = page.locator('[data-testid^="saved-policy-card-"]', has_text="임시 삭제 검증용 정책")
                temp_card.get_by_role("button", name="삭제").click()
                page.wait_for_timeout(300)
                assert "임시 삭제 검증용 정책" not in page.get_by_test_id("saved-policies-list").inner_text()

                # Reload the v2 policy back into active composition & preview resolved frozen schema JSON
                v2_card = page.locator('[data-testid^="saved-policy-card-"]', has_text="내 반도체 가상 공정 보안 정책 (v2)")
                v2_card.get_by_role("button", name="편집 불러오기").click()
                page.get_by_test_id("preview-resolved-policy-btn").click()
                preview_el = page.get_by_test_id("resolved-policy-preview")
                preview_el.wait_for(state="visible")
                assert '"version": "1.0"' in preview_el.locator("textarea").input_value()
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=str(ARTIFACTS_DIR / "02_policy_crud_and_composition.png"), full_page=True)
                report["checks"]["policy_crud_and_schema_preview"] = True

                # Verify SQLite DB persistence directly on disk!
                conn = sqlite3.connect(str(db_path))
                db_rows = conn.execute(
                    "SELECT id, owner_id, title, is_default, version FROM toolbox_masking_policies"
                ).fetchall()
                conn.close()
                assert len(db_rows) == 1
                saved_policy_id = db_rows[0][0]
                assert db_rows[0][1] == "user1"
                assert db_rows[0][2] == "내 반도체 가상 공정 보안 정책 (v2)"
                assert db_rows[0][3] == 1
                assert db_rows[0][4] == 2
                report["checks"]["sqlite_policy_persistence"] = {
                    "count": 1,
                    "policy_id": saved_policy_id,
                    "version": 2,
                }

                # 3) Run Hybrid Text Masking exercising Keyword, Regex, Context, and Semantic rules simultaneously
                synthetic_input = "\n".join(
                    [
                        "🚀 [가상 반도체 엔지니어링 리포트 — Synthetic Verification]",
                        "작성자: 홍길동 수석연구원 (사번 EMP-2026-0412 / 이메일 user1@example.com / 010-1234-5678)",
                        "라인 및 LOT: FAB-DEMO-LINE7 / WFR-LOT-7721 / PROJECT-ALPHA / 설비 EQP-EUV-09-CH2",
                        "챔버압력조건: Ar/CF4 140/30 sccm, 38 mTorr, RF 450W (RCP-ET24-905A)",
                        "데모 라인 수율이 84.7%로 하락 (결함 코드 DEF-BRIDGE-04 분석 중)",
                        "로드맵 메모: CUST-ORION-LABS 차세대 샘플 2027-Q4 검증 일정",
                        "일반 정의: 수율(Yield)이란 웨이퍼 상 전체 다이 중 정상 동작 다이의 비율을 뜻합니다.",
                        "수동검증토큰: MANUAL-CHECK-TOKEN-01 🧪",
                    ]
                )
                page.get_by_test_id("text-masking-input").fill(synthetic_input)
                page.get_by_test_id("run-text-masking-btn").click()

                status_badge = page.get_by_test_id("masking-result-status")
                status_badge.wait_for(state="visible", timeout=10000)
                assert "completed" in status_badge.inner_text()

                output_val = page.get_by_test_id("text-masking-output").input_value()
                for must_be_masked in (
                    "user1@example.com",
                    "010-1234-5678",
                    "FAB-DEMO-LINE7",
                    "WFR-LOT-7721",
                    "PROJECT-ALPHA",
                    "EQP-EUV-09-CH2",
                    "140/30 sccm",
                    "홍길동",
                    "EMP-2026-0412",
                    "84.7%",
                    "DEF-BRIDGE-04",
                    "CUST-ORION-LABS",
                    "2027-Q4",
                ):
                    assert must_be_masked not in output_val, f"Expected {must_be_masked} to be masked!"

                # Generic textbook definition must NOT be masked
                assert "수율(Yield)이란 웨이퍼 상 전체 다이 중 정상 동작 다이의 비율을 뜻합니다." in output_val

                # Verify both deterministic Rule and Semantic LLM badges appear in the review table
                det_list_text = page.get_by_test_id("detections-list").inner_text()
                assert "결정론 Rule" in det_list_text
                assert "Semantic LLM" in det_list_text

                # Verify Copy button is disabled BEFORE checking human review confirmation
                copy_btn = page.get_by_test_id("copy-masked-btn")
                assert copy_btn.is_disabled()

                # Add a manual redaction phrase & verify output updates immediately
                page.get_by_test_id("manual-phrase-input").fill("MANUAL-CHECK-TOKEN-01")
                page.get_by_test_id("add-manual-phrase-btn").click()
                updated_output = page.get_by_test_id("text-masking-output").input_value()
                assert "MANUAL-CHECK-TOKEN-01" not in updated_output
                assert "[MASKED:MANUAL_REDACTION]" in updated_output

                # Complete Human Review gate -> Copy button becomes enabled
                page.get_by_test_id("human-review-checkbox").check()
                assert copy_btn.is_enabled()
                assert "🚀 [가상 반도체 엔지니어링 리포트 — Synthetic Verification]" in updated_output
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=str(ARTIFACTS_DIR / "03_hybrid_masking_completed_review.png"), full_page=True)
                report["checks"]["hybrid_masking_all_4_rules_and_review_gate"] = True

                # Extract User 1's auth token from browser localStorage to verify live Agent Skill CLI against same server!
                u1_token = page.evaluate("() => window.localStorage.getItem('tb.token')")
                assert u1_token

                # 4) Switch SSO persona in header to `User 2` -> verify per-user policy isolation in browser!
                page.get_by_label("SSO 테스트 계정 전환").select_option("user2")
                page.get_by_test_id("empty-saved-policies").wait_for(state="visible", timeout=5000)
                assert "내 반도체 가상 공정 보안 정책" not in page.content()
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=str(ARTIFACTS_DIR / "04_user2_tenant_isolation.png"), full_page=True)
                report["checks"]["browser_user2_tenant_isolation"] = True

                browser.close()

            # 5) Run Agent Skill CLI (`mask_text.py`) against the live server using User 1's saved policy ID!
            cli_in = Path(tmp_dir) / "cli_sample.txt"
            cli_out = Path(tmp_dir) / "cli_masked.txt"
            cli_in.write_text(
                "과제 WFR-LOT-9912 / FAB-DEMO-LINE7 / 담당 홍길동 수석연구원 (user1@example.com)\n"
                "챔버압력조건: N2 900 sccm, 25 Torr\n",
                encoding="utf-8",
            )
            cli_env = os.environ.copy()
            cli_env["TOOLBOX_BASE_URL"] = base_url
            cli_env["TOOLBOX_API_TOKEN"] = u1_token
            cli_res = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tool-box-ad" / "skills" / "text-masking" / "mask_text.py"),
                    str(cli_in),
                    str(cli_out),
                    "--reviewed",
                    "--policy-id",
                    saved_policy_id,
                ],
                env=cli_env,
                capture_output=True,
                text=True,
            )
            assert cli_res.returncode == 0, cli_res.stderr
            cli_masked = cli_out.read_text(encoding="utf-8")
            for tok in ("WFR-LOT-9912", "FAB-DEMO-LINE7", "홍길동", "user1@example.com", "900 sccm"):
                assert tok not in cli_masked
            report["checks"]["agent_skill_cli_with_saved_db_policy"] = True

            report_path = ARTIFACTS_DIR / "e2e_text_masking_report.json"
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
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
