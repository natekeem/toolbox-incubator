"""Real-browser verification of:
1. 30-font Korean & English catalog + Digital PDF font name auto-detection (Batang, Malgun, Nanum, Calibri, Times, Arial, D2Coding)
2. Scanned PDF Canvas Pixel Typography Classifier (명조/Serif vs 고딕/Sans auto-detection on rasterized Korean certificate!)
3. On-screen OCR & processing loading modal (#busyOverlay) + auto-detected font toast (#toastBadge)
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

        # 1. Verify 30 Korean & English fonts + Digital Font Name Auto-Matching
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
                    arialReg: m({ rawName: 'MNBVCX+ArialMT', text: ' Quarterly Summary 2026' }),
                    courierCode: m({ rawName: 'Consolas', text: 'SELECT * FROM users;' }),
                };
            }"""
        )
        assert digital_checks["fontCount"] >= 36, digital_checks
        assert digital_checks["hcrBatang"] == "NotoSerifKR-Regular", digital_checks
        assert digital_checks["batangBold"] == "NotoSerifKR-Bold", digital_checks
        assert digital_checks["nanumMyeongjo"] == "GowunBatang-Regular", digital_checks
        assert digital_checks["malgunBold"] == "IBMPlexSansKR-Bold", digital_checks
        assert digital_checks["nanumGothic"] == "GothicA1-Regular", digital_checks
        assert digital_checks["d2coding"] == "NanumGothicCoding-Regular", digital_checks
        assert digital_checks["calibriItalic"] == "Carlito-Italic", digital_checks
        assert digital_checks["timesBold"] == "Tinos-Bold", digital_checks
        assert digital_checks["arialReg"] == "Arimo-Regular", digital_checks
        assert digital_checks["courierCode"] == "Courier", digital_checks

        # 2. Build a realistic scanned PDF containing BOTH 명조(Noto Serif KR / 바탕) AND 고딕(Malgun Gothic) rows!
        cf.evaluate(
            """async () => {
                const serifBytes = await (await fetch('./fonts/NotoSerifKR-Regular.ttf')).arrayBuffer();
                const serifFace = new FontFace('ScanCertSerif', serifBytes);
                await serifFace.load();
                document.fonts.add(serifFace);

                const c = document.createElement('canvas');
                c.width = 1200;
                c.height = 560;
                const g = c.getContext('2d');
                g.fillStyle = '#ffffff';
                g.fillRect(0, 0, c.width, c.height);

                // Row 1: Korean Government Certificate style 명조/바탕체
                g.fillStyle = '#111827';
                g.font = '34px "ScanCertSerif", serif';
                g.fillText('등록기준지   대구광역시 동구 율하동로19길 41', 90, 120);

                // Boxed Serif Table Row (like 가족관계증명서)
                g.strokeStyle = '#374151';
                g.lineWidth = 2;
                g.strokeRect(70, 170, 1060, 95);
                g.beginPath();
                for (const cx of [210, 520, 860]) { g.moveTo(cx, 170); g.lineTo(cx, 265); }
                g.stroke();

                g.font = '31px "ScanCertSerif", serif';
                g.fillText('본인', 110, 228);
                g.fillText('김명화', 310, 228);
                g.fillText('1986년 11월 06일', 560, 228);
                g.fillText('861106-1675523', 885, 228);

                // Row 3: Clean Sans-serif (Malgun Gothic)
                g.font = '31px "Malgun Gothic", Arial, sans-serif';
                g.fillText('안내사항: 사내 인사시스템 제출용 사본입니다', 90, 380);

                const blob = await new Promise(r => c.toBlob(r, 'image/png'));
                const arr = new Uint8Array(await blob.arrayBuffer());
                let bin = '';
                for (let i = 0; i < arr.length; i += 0x8000) bin += String.fromCharCode.apply(null, arr.subarray(i, i + 0x8000));
                const dataUrl = 'data:image/png;base64,' + btoa(bin);

                document.getElementById('emptyBlank').click();
                await new Promise(r => setTimeout(r, 350));
                window.__folioToolBox.addTextItem(0, { type: 'image', src: dataUrl, x: 20, y: 40, w: 560, h: 261 });
                const rasterBytes = await window.__folioToolBox.exportBytes();
                await window.__folioToolBox.openBytes(rasterBytes, 'scanned-certificate.pdf');
            }"""
        )
        frame_loc.locator(".page canvas[data-painted='1']").wait_for(timeout=15000)

        # Select [문구 수정] tool and click directly on the scanned 명조체 '1986년 11월 06일' cell!
        frame_loc.locator('[data-tool="edit"]').click()
        # Page coord of '1986년 11월 06일': image at (20, 40) scaled 560/1200 = 0.4667 -> x ≈ 20 + 640*0.4667 = 318, y ≈ 40 + 218*0.4667 = 142
        # Click on .layer at zoom=1.25 -> (318*1.25, 142*1.25) = (398, 177)
        layer_box = frame_loc.locator(".page .layer").first.bounding_box()
        assert layer_box is not None
        page.mouse.click(layer_box["x"] + 318 * 1.25, layer_box["y"] + 142 * 1.25)

        # Immediately verify #busyOverlay appears visibly on screen while OCR runs, and capture screenshot!
        frame_loc.locator("#busyOverlay:not([hidden])").wait_for(timeout=5000)
        page.wait_for_timeout(250)
        page.screenshot(path=str(ARTIFACTS / "07_pdf_write_busy_loading_modal.png"))

        # Wait until OCR completes, #busyOverlay hides, and inline editor opens with auto-detected Serif font!
        frame_loc.locator("#busyOverlay").wait_for(state="hidden", timeout=30000)
        frame_loc.locator(".item span[contenteditable]").first.wait_for(timeout=10000)
        page.wait_for_timeout(300)
        page.screenshot(path=str(ARTIFACTS / "08_pdf_write_auto_matched_serif_edit.png"))

        serif_edit_state = cf.evaluate(
            """() => {
                const sp = document.querySelector('.item span[contenteditable]');
                return {
                    selectedFont: document.getElementById('font').value,
                    text: sp?.innerText || '',
                    fontFamilyCss: sp?.style.fontFamily || '',
                    toastVisible: !document.getElementById('toastBadge').hidden,
                    toastText: document.getElementById('toastBadge').textContent,
                };
            }"""
        )

        # Now also click the Malgun Gothic sans-serif row (y ≈ 40 + 372*0.4667 = 213.6, x ≈ 20 + 240*0.4667 = 132)
        cf.evaluate("() => window.__folioToolBox.editAt(0, 140, 213)")
        page.wait_for_timeout(250)
        sans_edit_state = cf.evaluate(
            """() => ({
                selectedFont: document.getElementById('font').value,
                spans: Array.from(document.querySelectorAll('.item span[contenteditable]')).map(s => ({
                    text: s.innerText,
                    font: s.style.fontFamily,
                })),
            })"""
        )

        result = {
            "digital_font_auto_match": digital_checks,
            "scanned_serif_auto_match": serif_edit_state,
            "scanned_sans_auto_match": sans_edit_state,
        }
        print(json.dumps(result, indent=2, ensure_ascii=False))

        assert "NotoSerifKR" in serif_edit_state["selectedFont"], f"Expected Serif font for Batang scan, got {serif_edit_state}"
        assert "1986" in serif_edit_state["text"] and "본인" not in serif_edit_state["text"], (
            f"Expected isolated cell edit on '1986년 11월 06일', got {serif_edit_state}"
        )
        assert ("IBMPlexSansKR" in sans_edit_state["selectedFont"] or "NotoSansKR" in sans_edit_state["selectedFont"]), (
            f"Expected Sans font for Malgun Gothic scan, got {sans_edit_state}"
        )

        browser.close()


if __name__ == "__main__":
    main()
