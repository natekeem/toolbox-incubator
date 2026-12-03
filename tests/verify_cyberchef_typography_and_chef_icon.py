"""Real-browser verification of CyberChef unified typography scale & chef emoji (`👨‍🍳`):
1. Tool Box header & Home page card display `👨‍🍳` for CyberChef (zero `🧪` left).
2. All 4 pane headers (`연산 카탈로그`, `레시피 파이프라인`, `입력 데이터 (Input)`, `변환 결과 (Output)`) share exact 13px font size & 40px header height.
3. Recipe pipeline operation cards (`To Hexdump`, `AES Decrypt`, `Regular expression`) use compact 12.5px title, 11px labels, and 12px inputs/selects/checkboxes (fixing 16px bloat).
4. Input (`#input-text .cm-content`) and Output (`#output-text .cm-content`) share identical 12.5px monospace font size.
"""
from __future__ import annotations

import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "tests" / "artifacts" / "e2e"


def find_browser() -> str:
    for p in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ):
        if Path(p).exists():
            return p
    raise RuntimeError("No Chromium browser found")


def main() -> None:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=find_browser(), headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()

        page.goto("http://127.0.0.1:8000/login")
        page.get_by_role("button", name="User 1").click()
        page.wait_for_url("http://127.0.0.1:8000/")
        page.wait_for_timeout(250)

        nav_text = page.locator(".tb-header .tb-nav").inner_text()
        home_text = page.locator(".tb-container").inner_text()
        assert "👨‍🍳" in nav_text and "🧪" not in nav_text, f"Expected 👨‍🍳 in navbar, got: {nav_text}"
        assert "👨‍🍳" in home_text and "🧪" not in home_text, f"Expected 👨‍🍳 on home card, got: {home_text}"
        page.screenshot(path=str(ARTIFACTS / "cc_typo_01_home_chef_icon.png"))

        page.goto("http://127.0.0.1:8000/tools/cyberchef")
        page.wait_for_function(
            """() => {
                const f = document.querySelector('iframe[title="CyberChef Studio Workbench"]')?.contentWindow;
                return f && f.__cyberchefToolBox && f.__cyberchefToolBox.isReady();
            }""",
            timeout=25000,
        )
        cf = page.locator('iframe[title="CyberChef Studio Workbench"]').element_handle().content_frame()
        cf.evaluate(
            """() => {
                window.__cyberchefToolBox.setRecipeOnly([
                    { op: 'To Hexdump', args: [16, false, false, false] },
                    { op: 'XOR', args: [{'option':'Hex','string':'00'}, 'Standard', false] },
                    { op: 'Regular expression', args: ['User defined', 'Tool Box', true, true, false, false, false, false, 'Highlight matches'] }
                ]);
                window.__cyberchefToolBox.setInput('Tool Box CyberChef 일관된 폰트 크기 및 요리사 아이콘 검증 샘플 2026-11-28');
            }"""
        )
        page.wait_for_timeout(900)
        page.screenshot(path=str(ARTIFACTS / "cc_typo_02_studio_dark_unified.png"))

        checks = cf.evaluate(
            """() => {
                const fs = sel => {
                    const el = document.querySelector(sel);
                    return el ? parseFloat(getComputedStyle(el).fontSize) : null;
                };
                const ht = sel => {
                    const el = document.querySelector(sel);
                    return el ? Math.round(el.getBoundingClientRect().height) : null;
                };
                return {
                    opHeaderFs: fs('#operations > .title'),
                    recHeaderFs: fs('#recipe > .title'),
                    inHeaderLabelFs: fs('label[for="input-text"]'),
                    outHeaderLabelFs: fs('label[for="output-text"]'),
                    opHeaderH: ht('#operations > .title'),
                    recHeaderH: ht('#recipe > .title'),
                    inHeaderH: ht('#input > .title'),
                    outHeaderH: ht('#output > .title'),
                    catOpFs: fs('#categories li.operation'),
                    recOpTitleFs: fs('#rec-list .op-title'),
                    recArgFloatingLabelFs: fs('#rec-list .bmd-label-floating'),
                    recInputFs: fs('#rec-list input.form-control'),
                    recSelectFs: fs('#rec-list select.form-control'),
                    recDropdownBtnFs: fs('#rec-list .dropdown-toggle'),
                    recCheckboxFs: fs('#rec-list .boolean-arg label'),
                    inputCmFs: fs('#input-text .cm-content') ?? fs('#input-text'),
                    outputCmFs: fs('#output-text .cm-content') ?? fs('#output-text'),
                    hexdumpCheckLabels: [...document.querySelectorAll('#rec-list li.operation:first-child .boolean-arg label')].map(l => l.innerText.trim()),
                };
            }"""
        )
        print(json.dumps(checks, indent=2, ensure_ascii=False))

        # 1. All 4 headers must be identical 13px & 40px height!
        assert checks["opHeaderFs"] == checks["recHeaderFs"] == checks["inHeaderLabelFs"] == checks["outHeaderLabelFs"] == 13.0, checks
        assert checks["opHeaderH"] == checks["recHeaderH"] == checks["inHeaderH"] == checks["outHeaderH"] == 40, checks

        # 2. Catalog op item, Recipe op title, Input CM, and Output CM all unified at 12.5px!
        assert checks["catOpFs"] == 12.5, checks
        assert checks["recOpTitleFs"] == 12.5, checks
        assert checks["inputCmFs"] == 12.5, checks
        assert checks["outputCmFs"] == 12.5, checks

        # 3. Recipe options compact (11px-12px, NEVER 16px!)
        assert checks["recArgFloatingLabelFs"] == 11.0, checks
        assert checks["recInputFs"] == 12.0, checks
        assert checks["recSelectFs"] == 12.0, checks
        assert checks["recDropdownBtnFs"] == 11.5, checks
        assert checks["recCheckboxFs"] == 12.0, checks
        assert "최종 길이 줄 포함" in checks["hexdumpCheckLabels"] and "UNIX 포맷 출력" in checks["hexdumpCheckLabels"], checks

        browser.close()
        print("ALL CYBERCHEF TYPOGRAPHY & CHEF EMOJI CHECKS PASSED!")


if __name__ == "__main__":
    main()
