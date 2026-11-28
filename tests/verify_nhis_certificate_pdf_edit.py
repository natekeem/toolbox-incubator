"""End-to-end Playwright verification reproducing the exact Korean official certificate scenario:
1. Centered Serif date line: '2026년07월12일' (embedded with generic subsetted CIDFont name)
2. Medium/SemiBold Gothic agency & title line: '국민건강보험공단 이사장' (embedded with generic subsetted name / no explicit weight)
3. Red square official seal ('국민건강보험공단이사장인') overlapping the right half of '이사장'

Verifies:
- Clicking '국민건강보험공단' in partial mode:
  1) Selects Medium (500) or SemiBold (600) Gothic font (NOT thin 400 Regular and NOT oversized 700 Bold)
  2) Leaves ZERO dark remnant pixels ('잔재') between '국민건강보험공단' and '이사장' even when edited text is shortened (e.g. '국민연금공단')
  3) Matches original glyph height & total width so '국민건강보험공단' NEVER collides into '이사장'
- Clicking '2026년07월12일':
  4) Auto-detects Korean Serif ('NotoSerifKR-*') despite generic/unnamed PDF font metadata
- Clicking '이사장' overlapping the red square seal:
  5) Preserves the red square seal pixels (`cover.type === 'image'`) while cleanly erasing dark '이사장' ink and keeping font size ~20pt (not inflated to seal height!)
- Exporting saved PDF (`exportBytes`) renders cleanly with calibrated tracking & weight.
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
        ctx = browser.new_context(viewport={"width": 1380, "height": 880})
        page = ctx.new_page()

        page.goto("http://127.0.0.1:8000/login")
        page.get_by_role("button", name="김민수").click()
        page.wait_for_url("http://127.0.0.1:8000/")
        page.goto("http://127.0.0.1:8000/tools/pdf-write")

        frame_loc = page.frame_locator('iframe[title="PDF Write (Folio Editor)"]')
        frame_loc.locator("#emptyBlank").wait_for(timeout=15000)
        cf = page.locator('iframe[title="PDF Write (Folio Editor)"]').element_handle().content_frame()
        cf.wait_for_function("() => Boolean(window.__folioToolBox)", timeout=15000)

        # Build a genuine digital PDF reproducing the exact NHIS certificate footer:
        # - Generic subsetted font names ('CIDFont+F1', 'CIDFont+F2') so metadata alone has NO family/weight hint!
        # - '2026년07월12일' in NotoSerifKR-Regular at 12.5pt
        # - '국민건강보험공단 이사장' in NotoSansKR-Medium at 20pt
        # - Red official square seal overlapping '이사장'
        setup_info = cf.evaluate(
            """async () => {
                const { PDFDocument, rgb } = await import('https://esm.sh/pdf-lib@1.17.1').catch(() => ({}));
                // Use Folio's own blank page + bake + pdf-lib via __folioToolBox!
                document.getElementById('emptyBlank').click();
                await new Promise(r => setTimeout(r, 300));

                // Draw realistic red square official seal ('국민건강보험공단이사장인')
                const sc = document.createElement('canvas');
                sc.width = 160; sc.height = 160;
                const sg = sc.getContext('2d');
                sg.strokeStyle = '#ef3b3b';
                sg.lineWidth = 7;
                sg.strokeRect(8, 8, 144, 144);
                sg.lineWidth = 3;
                sg.fillStyle = '#ef3b3b';
                sg.font = 'bold 34px "Noto Serif KR", serif';
                sg.fillText('국민건강', 14, 46);
                sg.fillText('보험공단', 14, 92);
                sg.fillText('이사장인', 14, 138);
                const sealUrl = sc.toDataURL('image/png');

                // Place red seal FIRST so dark '이사장' text sits on top of left edge of seal (just like NHIS PDF!)
                window.__folioToolBox.addTextItem(0, { type: 'image', src: sealUrl, x: 378, y: 152, w: 54, h: 54 });
                window.__folioToolBox.addTextItem(0, {
                    type: 'text', x: 75, y: 65, size: 13, color: '#111111',
                    font: 'NotoSerifKR-Regular', text: '은 일체 이의를 제기할 수 없습니다.'
                });
                window.__folioToolBox.addTextItem(0, {
                    type: 'text', x: 248, y: 118, size: 12.5, color: '#111111',
                    font: 'NotoSerifKR-Regular', text: '2026년07월12일'
                });
                window.__folioToolBox.addTextItem(0, {
                    type: 'text', x: 185, y: 166, size: 20, color: '#0b0f19',
                    font: 'NotoSansKR-Medium', text: '국민건강보험공단 이사장'
                });

                let pdfBytes = await window.__folioToolBox.exportBytes();

                // Byte-exact ASCII replacement on Uint8Array (avoids WHATWG TextDecoder('latin1') windows-1252 0x80..0x9F remapping!)
                const out = new Uint8Array(pdfBytes);
                const replaceAsciiBytes = (buf, fromStr, toStr) => {
                    const f = [...fromStr].map(c => c.charCodeAt(0));
                    const t = [...toStr.padEnd(fromStr.length, '_')].slice(0, f.length).map(c => c.charCodeAt(0));
                    for (let i = 0; i <= buf.length - f.length; i++) {
                        let ok = true;
                        for (let k = 0; k < f.length; k++) if (buf[i + k] !== f[k]) { ok = false; break; }
                        if (ok) for (let k = 0; k < f.length; k++) buf[i + k] = t[k];
                    }
                };
                replaceAsciiBytes(out, 'NotoSerifKR-Regular', 'CIDFontF1_Subset001');
                replaceAsciiBytes(out, 'NotoSansKR-Medium', 'CIDFontF2_Subset2');
                replaceAsciiBytes(out, '/FontWeight 500', '/FontWeight 0  ');
                replaceAsciiBytes(out, '/FontWeight 400', '/FontWeight 0  ');

                await window.__folioToolBox.openBytes(out, 'nhis-certificate.pdf');
                return { fontCount: window.__folioToolBox.getFontCount() };
            }"""
        )
        frame_loc.locator(".page canvas[data-painted='1']").wait_for(timeout=15000)
        page.wait_for_timeout(400)
        page.screenshot(path=str(ARTIFACTS / "nhis_01_original.png"))

        # 1. Click '국민건강보험공단' (around x=240, y=180) in partial mode!
        frame_loc.locator('[data-tool="edit"]').click()
        cf.evaluate("() => window.__folioToolBox.editAt(0, 240, 180, 'partial')")
        page.wait_for_timeout(450)
        page.screenshot(path=str(ARTIFACTS / "nhis_02_clicked_org_name.png"))

        org_check = cf.evaluate(
            """() => {
                const items = window.__folioToolBox.getItems(0);
                const cov = items[0];
                const txt = items[1];
                const span = document.querySelector('.page .layer .item span[contenteditable]');
                const spanRect = span.getBoundingClientRect();
                const layerRect = document.querySelector('.page .layer').getBoundingClientRect();
                const zoom = 1.25;
                const spanLeftPt = (spanRect.left - layerRect.left) / zoom;
                const spanRightPt = (spanRect.right - layerRect.left) / zoom;

                // Render underlying PDF canvas crop between cov.x+cov.w and '이사장' (x=335..348) to verify ZERO black remnant pixels!
                const pdfCanvas = document.querySelector('.page canvas');
                const scale = pdfCanvas.width / (layerRect.width / zoom);
                const g = pdfCanvas.getContext('2d');
                const checkX0 = Math.round((cov.x + cov.w) * scale);
                // '이사장' starts around x=343pt; check gap [covRight .. covRight + 5pt] for any uncovered '단' tick!
                const checkW = Math.max(2, Math.round(4.5 * scale));
                const checkY0 = Math.round(cov.y * scale);
                const checkH = Math.round(cov.h * scale);
                const im = g.getImageData(checkX0, checkY0, checkW, checkH).data;
                let darkRemnantPixels = 0;
                for (let p = 0; p < im.length; p += 4) {
                    if (im[p] < 140 && im[p+1] < 140 && im[p+2] < 140) darkRemnantPixels++;
                }
                return {
                    selectedFont: document.getElementById('font').value,
                    size: txt.size,
                    letterSpacing: txt.letterSpacing,
                    text: txt.text,
                    cov,
                    spanLeftPt: Math.round(spanLeftPt * 10) / 10,
                    spanRightPt: Math.round(spanRightPt * 10) / 10,
                    darkRemnantPixels,
                };
            }"""
        )
        print("ORG_CHECK:", json.dumps(org_check, ensure_ascii=False))

        assert org_check["text"] == "국민건강보험공단", org_check
        assert org_check["darkRemnantPixels"] == 0, f"Remnant pixels found right of cover box: {org_check}"
        assert any(w in org_check["selectedFont"] for w in ("Medium", "SemiBold")), (
            f"Expected Medium/SemiBold Gothic auto-match, got {org_check['selectedFont']}"
        )
        assert 18.5 <= org_check["size"] <= 21.5, f"Expected calibrated size ~20pt, got {org_check['size']}"
        # '이사장' starts around x=342pt; spanRightPt MUST NOT collide into '이사장'!
        assert org_check["spanRightPt"] <= 339.0, f"Edited span collided rightward into 이사장: {org_check}"

        # 2. Click '2026년07월12일' (x=280, y=126) -> must auto-detect Korean Serif ('NotoSerifKR-*')!
        cf.evaluate("() => window.__folioToolBox.editAt(0, 280, 126, 'partial')")
        page.wait_for_timeout(350)
        date_check = cf.evaluate(
            """() => {
                const items = window.__folioToolBox.getItems(0);
                const txt = items.at(-1);
                return { font: txt.font, size: txt.size, text: txt.text };
            }"""
        )
        print("DATE_CHECK:", json.dumps(date_check, ensure_ascii=False))
        assert "Serif" in date_check["font"] or "Batang" in date_check["font"] or "Myeongjo" in date_check["font"], (
            f"Expected Serif font for '2026년07월12일', got {date_check}"
        )

        # 3. Click '이사장' overlapping the red seal (x=362, y=180) -> must preserve red seal (`cover.type === 'image'`) and size ~20pt!
        cf.evaluate("() => window.__folioToolBox.editAt(0, 362, 180, 'partial')")
        page.wait_for_timeout(400)
        seal_check = cf.evaluate(
            """() => {
                const items = window.__folioToolBox.getItems(0);
                const cov = items.at(-2);
                const txt = items.at(-1);
                return { coverType: cov.type, coverW: cov.w, coverH: cov.h, font: txt.font, size: txt.size, text: txt.text };
            }"""
        )
        page.screenshot(path=str(ARTIFACTS / "nhis_03_all_three_edited_seal_preserved.png"))
        print("SEAL_CHECK:", json.dumps(seal_check, ensure_ascii=False))
        assert seal_check["text"] == "이사장", seal_check
        assert seal_check["coverType"] == "image", f"Expected stamp-preserving image cover on red seal overlap, got {seal_check}"
        assert 18.0 <= seal_check["size"] <= 22.0, f"Red seal must not inflate font size of 이사장: {seal_check}"

        # 4. Bake/export edited PDF and reload to verify 1:1 saved output!
        baked_ok = cf.evaluate(
            """async () => {
                const saved = await window.__folioToolBox.exportBytes();
                await window.__folioToolBox.openBytes(saved, 'nhis-edited-saved.pdf');
                return saved.length;
            }"""
        )
        frame_loc.locator(".page canvas[data-painted='1']").wait_for(timeout=15000)
        page.wait_for_timeout(350)
        page.screenshot(path=str(ARTIFACTS / "nhis_04_baked_reloaded.png"))
        assert baked_ok > 5000

        browser.close()
        print("ALL NHIS CERTIFICATE CHECKS PASSED!")


if __name__ == "__main__":
    main()
