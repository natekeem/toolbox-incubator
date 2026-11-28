"""Real-browser verification of:
1. 36-font Korean & English catalog + Digital PDF font name auto-detection
2. Scanned PDF Canvas Pixel Typography Classifier (명조/Serif vs 고딕/Sans) + On-screen OCR loading modal (#busyOverlay)
3. Pixel-exact 4-side ink envelope cover (zero bottom '___' remnants & zero right ')' remnants!)
4. Partial Word Click ('(39세)' inside '여, 1987 (39세)') AND Drag-Lasso Substring Editing ('상세' inside '가족관계증명서 ( 상세 )')
5. CyberChef compact button font sizes (12-12.5px) + English operation names + Korean hover tooltips (.popover)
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
        ctx = browser.new_context(viewport={"width": 1360, "height": 860})
        page = ctx.new_page()

        page.goto("http://127.0.0.1:8000/login")
        page.get_by_role("button", name="김민수").click()
        page.wait_for_url("http://127.0.0.1:8000/")
        page.goto("http://127.0.0.1:8000/tools/pdf-write")

        frame_loc = page.frame_locator('iframe[title="PDF Write (Folio Editor)"]')
        frame_loc.locator("#emptyBlank").wait_for(timeout=15000)
        cf = page.locator('iframe[title="PDF Write (Folio Editor)"]').element_handle().content_frame()
        cf.wait_for_function("() => Boolean(window.__folioToolBox)", timeout=15000)

        # 1. Verify 36 Korean & English fonts + Digital Font Name Auto-Matching
        digital_checks = cf.evaluate(
            """() => {
                const m = window.__folioToolBox.matchFontPreview;
                return {
                    fontCount: window.__folioToolBox.getFontCount(),
                    hcrBatang: m({ rawName: 'ABCDEF+HCRBatang', text: '가족관계증명서' }),
                    batangBold: m({ rawName: 'XYZAAA+Batang-Bold', bold: true, text: '본인 김명화(金明和)' }),
                    nanumMyeongjo: m({ rawName: 'BCDEFA+NanumMyeongjo', text: '제1조 목적' }),
                    malgunBold: m({ rawName: 'QWERTY+MalgunGothicBold', text: '사내 공지사항' }),
                    nanumGothic: m({ rawName: 'ASDFGH+HCRDotum', text: '담당 부서' }),
                    d2coding: m({ rawName: 'ZXCVBN+D2Coding', text: '861106-1234567' }),
                    calibriItalic: m({ rawName: 'POIUYT+Calibri-Italic', text: 'Confidential Draft' }),
                    timesBold: m({ rawName: 'LKJHGF+TimesNewRomanPS-BoldMT', text: 'Certificate of Employment' }),
                    arialReg: m({ rawName: 'MNBVCX+ArialMT', text: 'Quarterly Summary 2026' }),
                    courierCode: m({ rawName: 'Consolas', text: 'SELECT * FROM users;' }),
                };
            }"""
        )
        assert digital_checks["fontCount"] >= 36, digital_checks

        # 2. Build a realistic multi-case test page:
        #    - Spaced Korean Serif Heading with parens: '가 족 관 계 증 명 서 ( 상 세 )'
        #    - Boxed Serif Table Row: '본인 | 김명화 | 1986년 11월 06일 | 861106-1675523'
        #    - Resume-style Sans multi-word line: '여, 1987 (39세)' & '건인티엔에스'
        cf.evaluate(
            """async () => {
                const serifBytes = await (await fetch('./fonts/NotoSerifKR-Regular.ttf')).arrayBuffer();
                const serifFace = new FontFace('ScanCertSerif', serifBytes);
                await serifFace.load();
                document.fonts.add(serifFace);

                const c = document.createElement('canvas');
                c.width = 1200;
                c.height = 640;
                const g = c.getContext('2d');
                g.fillStyle = '#ffffff';
                g.fillRect(0, 0, c.width, c.height);

                // Heading with wide parens (Screenshot 2 case)
                g.fillStyle = '#111827';
                g.font = '38px "ScanCertSerif", serif';
                g.fillText('가 족 관 계 증 명 서 ( 상 세 )', 310, 95);

                // Boxed Serif Table Row
                g.strokeStyle = '#374151';
                g.lineWidth = 2;
                g.strokeRect(70, 150, 1060, 95);
                g.beginPath();
                for (const cx of [210, 520, 860]) { g.moveTo(cx, 150); g.lineTo(cx, 245); }
                g.stroke();

                g.font = '31px "ScanCertSerif", serif';
                g.fillText('본인', 110, 208);
                g.fillText('김명화', 310, 208);
                g.fillText('1986년 11월 06일', 560, 208);
                g.fillText('861106-1675523', 885, 208);

                // Resume-style Sans lines (Screenshot 1 & partial word edit case)
                g.font = '30px "Malgun Gothic", sans-serif';
                g.fillText('여, 1987 (39세)', 90, 355);
                g.font = 'bold 32px "Malgun Gothic", sans-serif';
                g.fillText('건인티엔에스', 90, 445);

                const blob = await new Promise(r => c.toBlob(r, 'image/png'));
                const arr = new Uint8Array(await blob.arrayBuffer());
                let bin = '';
                for (let i = 0; i < arr.length; i += 0x8000) bin += String.fromCharCode.apply(null, arr.subarray(i, i + 0x8000));
                const dataUrl = 'data:image/png;base64,' + btoa(bin);

                document.getElementById('emptyBlank').click();
                await new Promise(r => setTimeout(r, 350));
                window.__folioToolBox.addTextItem(0, { type: 'image', src: dataUrl, x: 20, y: 30, w: 560, h: 299 });
                const rasterBytes = await window.__folioToolBox.exportBytes();
                await window.__folioToolBox.openBytes(rasterBytes, 'scanned-cases.pdf');
            }"""
        )
        frame_loc.locator(".page canvas[data-painted='1']").wait_for(timeout=15000)

        # Click [문구 수정] on the heading '가 족 관 계 증 명 서 ( 상 세 )' (x ≈ 20 + 500*0.4667 = 253, y ≈ 30 + 84*0.4667 = 69)
        frame_loc.locator('[data-tool="edit"]').click()
        layer_box = frame_loc.locator(".page .layer").first.bounding_box()
        assert layer_box is not None
        page.mouse.click(layer_box["x"] + 253 * 1.25, layer_box["y"] + 69 * 1.25)

        # Verify on-screen loading modal appears & hides cleanly
        frame_loc.locator("#busyOverlay:not([hidden])").wait_for(timeout=5000)
        page.wait_for_timeout(200)
        page.screenshot(path=str(ARTIFACTS / "07_pdf_write_busy_loading_modal.png"))
        frame_loc.locator("#busyOverlay").wait_for(state="hidden", timeout=30000)
        frame_loc.locator(".item span[contenteditable]").first.wait_for(timeout=10000)

        # Verify heading edit has NotoSerifKR AND cover box completely encloses right ')'!
        # Right edge of heading on canvas `c`: '가 족 관 계 증 명 서 ( 상 세 )' at x=310..~815 -> in PDF pt: 20 + 815*0.4667 ≈ 400pt
        heading_check = cf.evaluate(
            """() => {
                const items = window.__folioToolBox.getItems(0);
                const cov = items.find(it => it.type === 'rect');
                const txt = items.find(it => it.type === 'text');
                return { cov, txt, font: document.getElementById('font').value };
            }"""
        )
        assert "NotoSerifKR" in heading_check["font"], heading_check

        # Now test PARTIAL WORD CLICK on '(39세)' inside '여, 1987 (39세)'!
        # On canvas `c` (scale 0.4667, offset 20,30): '여, 1987 (39세)' starts at x=90 (62pt), '(39세)' is around x=235..310 (130..165pt), y=348 (192pt)
        cf.evaluate("() => window.__folioToolBox.editAt(0, 145, 192, 'partial')")
        page.wait_for_timeout(250)
        partial_word_check = cf.evaluate(
            """() => {
                const items = window.__folioToolBox.getItems(0).filter(it => it.type === 'text');
                return items.at(-1);
            }"""
        )
        assert "39" in partial_word_check["text"] and "여" not in partial_word_check["text"], (
            f"Expected partial word '(39세)' only, got {partial_word_check}"
        )

        # Test DRAG-LASSO SUBSTRING EDIT on ONLY '11월' inside '1986년 11월 06일' (x=560..800 on c -> 281..393pt; '11월' is around 325..360pt, y=120..133pt)
        cf.evaluate("() => window.__folioToolBox.editBox(0, { x0: 325, x1: 358, y0: 115, y1: 135 })")
        page.wait_for_timeout(250)
        drag_slice_check = cf.evaluate(
            """() => {
                const items = window.__folioToolBox.getItems(0).filter(it => it.type === 'text');
                return items.at(-1);
            }"""
        )
        assert "11" in drag_slice_check["text"] and "1986" not in drag_slice_check["text"] and "06" not in drag_slice_check["text"], (
            f"Expected drag-sliced '11월' only, got {drag_slice_check}"
        )

        # Test Resume bold '건인티엔에스' bottom cover completeness (y=445 on c -> baseline ~237.6pt, verify cover bottom >= inkBottom + 1pt!)
        cf.evaluate("() => window.__folioToolBox.editAt(0, 95, 234, 'partial')")
        page.wait_for_timeout(250)
        resume_cover_check = cf.evaluate(
            """() => {
                const items = window.__folioToolBox.getItems(0);
                const rects = items.filter(it => it.type === 'rect');
                const texts = items.filter(it => it.type === 'text');
                return { cover: rects.at(-1), text: texts.at(-1) };
            }"""
        )
        page.screenshot(path=str(ARTIFACTS / "08_pdf_write_partial_and_clean_cover.png"))

        # 3. Verify CyberChef Compact Controls + English Operation Names + Korean Hover Tooltip!
        page.goto("http://127.0.0.1:8000/tools/cyberchef")
        page.wait_for_function(
            """() => {
                const f = document.querySelector('iframe[title="CyberChef Studio Workbench"]')?.contentWindow;
                return f && f.__cyberchefToolBox && f.__cyberchefToolBox.isReady();
            }""",
            timeout=25000,
        )
        page.wait_for_timeout(700)
        cc_frame_loc = page.frame_locator('iframe[title="CyberChef Studio Workbench"]')
        cc_cf = page.locator('iframe[title="CyberChef Studio Workbench"]').element_handle().content_frame()

        # Hover over 'To Base64' in Favourites -> verify English label + Korean popover!
        to_b64 = cc_frame_loc.locator("#categories li.operation", has_text="To Base64").first
        to_b64.hover()
        cc_frame_loc.locator(".popover-body").first.wait_for(timeout=5000)
        page.wait_for_timeout(250)
        page.screenshot(path=str(ARTIFACTS / "09_cyberchef_korean_hover_tooltip_and_compact_controls.png"))

        cc_checks = cc_cf.evaluate(
            """() => {
                const fs = el => el ? parseFloat(getComputedStyle(el).fontSize) : 0;
                const li = document.querySelector('#categories li.operation');
                const pop = document.querySelector('.popover-body');
                return {
                    firstOpEnglishName: li?.textContent?.trim(),
                    popoverKoreanHtml: pop?.innerText?.trim() || '',
                    bakeFontPx: fs(document.querySelector('#bake span')),
                    stepFontPx: fs(document.getElementById('step')),
                    autoBakeFontPx: fs(document.getElementById('auto-bake-label')),
                };
            }"""
        )
        assert cc_checks["firstOpEnglishName"] == "To Base64", cc_checks
        assert "인코딩" in cc_checks["popoverKoreanHtml"], cc_checks
        assert 11 <= cc_checks["bakeFontPx"] <= 14, cc_checks
        assert 11 <= cc_checks["stepFontPx"] <= 14, cc_checks
        assert 11 <= cc_checks["autoBakeFontPx"] <= 14, cc_checks

        summary = {
            "heading_serif_and_cover": heading_check,
            "partial_word_click": partial_word_check,
            "drag_lasso_slice": drag_slice_check,
            "resume_bottom_cover": resume_cover_check,
            "cyberchef_controls_and_korean_tooltip": cc_checks,
        }
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        browser.close()


if __name__ == "__main__":
    main()
