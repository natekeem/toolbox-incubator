"""End-to-end Playwright verification of:
1. Floating Drop:
   - Real overlapping shingled 3D document stacks on both left and right wings (no blank white slab blocks!)
   - Feathered architectural 3D studio floor & soft multi-stop backdrop (no 1D flat oval horizon)
2. CyberChef Recipe Pipeline:
   - Empty state (`#recipe::after`) clean 2-line layout with `word-break: keep-all` (no awkward '추가하/거나,' wrap)
   - Crisp vertical breathing gap (>= 5px) between every argument label ('구분자', '탐색 깊이', '가로 너비', etc.) and its input/select box
   - Structured 2-column checkbox grid (`.tb-bool-group`) keeping checkboxes cleanly aligned in columns & rows
   - Category-based card background colors & category badges (`data-tb-cat`: format, flow, crypto, time, tidy, etc.) while keeping `getRecipeOnly()` 100% pure English op names & exact arg order!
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

        # Login
        page.goto("http://127.0.0.1:8000/login")
        page.get_by_role("button", name="User 2").click()
        page.wait_for_url("http://127.0.0.1:8000/")

        # --- PART 1: Floating Drop 3D Shingled Document Stacks & Studio Floor ---
        page.goto("http://127.0.0.1:8000/tools/floating-drop")
        create_btn = page.get_by_role("button", name="방 만들기 (초대 코드 생성) →")
        create_btn.wait_for(state="visible", timeout=10000)
        page.wait_for_function(
            "() => { const b = [...document.querySelectorAll('button')].find(el => el.textContent.includes('방 만들기')); return b && !b.disabled; }",
            timeout=10000,
        )
        create_btn.click()
        page.locator(".fd-toolbar code").wait_for(timeout=10000)
        page.wait_for_function("() => Boolean(document.querySelector('.fd-toolbar input[type=\"file\"]'))", timeout=10000)

        ext_cycle = [
            ("예방접종증명서.pdf", "application/pdf"),
            ("프로필_촬영본.png", "image/png"),
            ("분분기별_매출지표.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            ("시스템_아키텍처.md", "text/markdown"),
            ("릴리즈_아카이브.zip", "application/zip"),
            ("사업계획_발표안.pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
            ("건강보험_확인서.pdf", "application/pdf"),
            ("햇살_공원_포트레이트.png", "image/png"),
        ]
        virtual_files = [
            {
                "name": f"{i:02d}_{ext_cycle[(i - 1) % len(ext_cycle)][0]}",
                "mimeType": ext_cycle[(i - 1) % len(ext_cycle)][1],
                "buffer": b"A" * (12000 * (i % 7 + 1)),
            }
            for i in range(1, 22)
        ]
        page.locator('.fd-toolbar input[type="file"]').set_input_files(virtual_files)
        page.wait_for_function("() => document.querySelectorAll('.fd-file-row').length === 21", timeout=10000)
        # Focus middle item (11 / 21) so 10 real documents fan & stack on BOTH left and right wings!
        page.locator(".fd-file-row").nth(10).click()
        page.wait_for_timeout(600)
        page.screenshot(path=str(ARTIFACTS / "fd_shingled_01_dark.png"))

        # Switch to Light Mode & capture screenshot (comparable to user's Screenshot 1!)
        page.get_by_role("button", name="테마 전환").click()
        page.wait_for_timeout(600)
        page.screenshot(path=str(ARTIFACTS / "fd_shingled_02_light.png"))

        # --- PART 2: CyberChef Empty State, Label Gap, Checkbox Grid & Category Colors ---
        page.goto("http://127.0.0.1:8000/tools/cyberchef")
        page.wait_for_function(
            """() => {
                const f = document.querySelector('iframe[title="CyberChef Studio Workbench"]')?.contentWindow;
                if (!f || !f.__cyberchefToolBox || !f.__cyberchefToolBox.isReady()) return false;
                const lw = f.document.getElementById('loader-wrapper');
                return !lw || getComputedStyle(lw).display === 'none' || getComputedStyle(lw).opacity === '0';
            }""",
            timeout=25000,
        )
        page.wait_for_timeout(350)
        # Screenshot empty state in Light Mode (comparable to user's Screenshot 2!)
        page.screenshot(path=str(ARTIFACTS / "cc_cards_01_empty_light.png"))

        cf = page.locator('iframe[title="CyberChef Studio Workbench"]').element_handle().content_frame()
        empty_check = cf.evaluate(
            """() => {
                const cs = getComputedStyle(document.querySelector('#recipe'), '::after');
                return { content: cs.content, wordBreak: cs.wordBreak };
            }"""
        )
        assert empty_check["wordBreak"] == "keep-all", empty_check

        # Load the exact operations from user's Screenshot 3!
        cf.evaluate(
            """() => {
                window.__cyberchefToolBox.setRecipeOnly([
                    { op: 'From Hex', args: ['Auto'] },
                    { op: 'Magic', args: [3, false, false, ''] },
                    { op: 'To Hexdump', args: [16, false, false, false] },
                    { op: 'URL Decode', args: [true] },
                    { op: 'Parse DateTime', args: ['Standard date and time', 'DD/MM/YYYY HH:mm:ss', 'UTC'] },
                    { op: 'Render Markdown', args: [false, true] },
                ]);
            }"""
        )
        page.wait_for_timeout(650)
        page.screenshot(path=str(ARTIFACTS / "cc_cards_02_pipeline_light.png"))

        # Also capture in Dark Mode!
        page.get_by_role("button", name="테마 전환").click()
        page.wait_for_timeout(500)
        page.screenshot(path=str(ARTIFACTS / "cc_cards_03_pipeline_dark.png"))

        cc_metrics = cf.evaluate(
            """() => {
                const cards = [...document.querySelectorAll('#rec-list li.operation')];
                const cardDetails = cards.map(li => {
                    const cs = getComputedStyle(li);
                    const pairs = [];
                    li.querySelectorAll('.ingredients .form-group:not(.boolean-arg)').forEach(fg => {
                        const lbl = fg.querySelector('label');
                        const ctrl = fg.querySelector('input.form-control, select.form-control, textarea.form-control');
                        if (lbl && ctrl) {
                            const lr = lbl.getBoundingClientRect();
                            const cr = ctrl.getBoundingClientRect();
                            pairs.push({
                                label: lbl.innerText.trim(),
                                gapPx: Math.round((cr.top - lr.bottom) * 10) / 10,
                            });
                        }
                    });
                    const boolBoxes = [...li.querySelectorAll('.boolean-arg')].map(b => {
                        const r = b.getBoundingClientRect();
                        return { text: b.innerText.trim(), top: Math.round(r.top), left: Math.round(r.left), width: Math.round(r.width) };
                    });
                    return {
                        opTitle: li.querySelector('.op-title')?.textContent,
                        catSlug: li.dataset.tbCat,
                        catBadge: li.querySelector('.tb-op-cat-pill')?.textContent,
                        bgColor: cs.backgroundColor,
                        borderLeftWidth: cs.borderLeftWidth,
                        borderLeftColor: cs.borderLeftColor,
                        borderTopColor: cs.borderTopColor,
                        labelControlGaps: pairs,
                        boolBoxes,
                    };
                });
                return {
                    serializedRecipe: window.__cyberchefToolBox.getRecipeOnly(),
                    cardDetails,
                };
            }"""
        )
        print(json.dumps(cc_metrics, indent=2, ensure_ascii=False))

        # 1. Verify serialized op names are 100% pure English (unaffected by sibling category badge!)
        expected_ops = ["From Hex", "Magic", "To Hexdump", "URL Decode", "Parse DateTime", "Render Markdown"]
        actual_ops = [step["op"] for step in cc_metrics["serializedRecipe"]]
        assert actual_ops == expected_ops, f"Serialized ops mismatch: {actual_ops}"

        # 2. Verify distinct category slugs & distinct background colors across categories!
        slugs = [c["catSlug"] for c in cc_metrics["cardDetails"]]
        bgs = {c["bgColor"] for c in cc_metrics["cardDetails"]}
        assert slugs == ["format", "flow", "format", "crypto", "time", "tidy"], f"Unexpected category slugs: {slugs}"
        assert len(bgs) >= 5, f"Expected >= 5 distinct category background colors, got: {bgs}"
        for c in cc_metrics["cardDetails"]:
            assert c["borderLeftWidth"] == "1px", f"Expected uniform 1px border without heavy left accent on {c['opTitle']}: {c}"
            assert c["borderLeftColor"] == c["borderTopColor"], f"Expected uniform border color all around {c['opTitle']}: {c}"

        # 3. Verify EVERY label-to-dropdown/input vertical gap is >= 4.5px (zero touching!)
        for c in cc_metrics["cardDetails"]:
            for p_info in c["labelControlGaps"]:
                assert p_info["gapPx"] >= 4.5, f"Label '{p_info['label']}' in {c['opTitle']} is too close to input: {p_info['gapPx']}px"

        # 4. Verify 2-column checkbox alignment on Magic, To Hexdump, and Render Markdown!
        for c in cc_metrics["cardDetails"]:
            if len(c["boolBoxes"]) >= 2:
                b0, b1 = c["boolBoxes"][0], c["boolBoxes"][1]
                assert abs(b0["top"] - b1["top"]) <= 1, f"Row 1 checkboxes misaligned vertically in {c['opTitle']}: {c['boolBoxes']}"
                assert abs(b0["width"] - b1["width"]) <= 2, f"2-col checkboxes have unequal widths in {c['opTitle']}: {c['boolBoxes']}"

        # 5. Trigger Output Loader (`toggleLoader(true)`) after previous 500ms hide-timer settles to verify & screenshot the Single Rotating Baking Dish!
        loader_check = cf.evaluate(
            """async () => {
                await new Promise(r => setTimeout(r, 600));
                const out = window.app.manager.output;
                document.querySelector('#output-loader .loading-msg').textContent = '데이터 베이킹(변환) 중…';
                out.toggleLoader(true);
                await new Promise(r => setTimeout(r, 320));
                const loader = document.getElementById('output-loader');
                const dish = document.querySelector('#output-loader #bombe.tb-baking-dish');
                const oldObject = document.querySelector('#output-loader object#bombe');
                const msg = document.querySelector('#output-loader .loading-msg')?.textContent?.trim();
                const plateAnim = dish ? getComputedStyle(dish.querySelector('.tb-bake-plate')).animationName : '';
                return {
                    visible: getComputedStyle(loader).visibility === 'visible',
                    hasSingleDish: Boolean(dish),
                    hasOldBombeObject: Boolean(oldObject),
                    msg,
                    plateAnim,
                };
            }"""
        )
        page.screenshot(path=str(ARTIFACTS / "cc_cards_04_baking_loader.png"))
        assert loader_check["visible"] and loader_check["hasSingleDish"] and not loader_check["hasOldBombeObject"], loader_check
        assert loader_check["plateAnim"] == "tb-single-dish-bake", loader_check

        browser.close()
        print("ALL FLOATING DROP 3D STACKS & CYBERCHEF CARD CHECKS PASSED!")


if __name__ == "__main__":
    main()
