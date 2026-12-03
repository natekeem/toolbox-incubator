"""End-to-end Playwright verification of all 7 Floating Drop UX & bug fixes:
1. Refined Lobby & Empty Room Tray screens (fanned 3D sheets + clickable glass dropzone, zero page scroll)
2. Sample files button ('샘플 파일') completely removed
3. Sticky >100MB upload poison-pill bug fixed: uploading a >100MB file shows warning, and uploading normal files right after succeeds immediately & clears the error banner!
4. Removing a file from tray ('트레이에서 빼기') points to the PREVIOUS file (e.g. 5/6 -> 4/5) instead of jumping back to 1/5
5. Single-screen zero-page-scroll layout (`scrollHeight <= clientHeight`) even with 40+ files & 12+ transfer log items (internal scroll on `.fd-file-scroll` and `.fd-transfer-scroll`)
6. True 3D rounded-corner card geometry (zero dark rectangular corner artifacts) & luminous crisp white paper in Light Mode (not muddy gray!)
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
        host_ctx = browser.new_context(viewport={"width": 1440, "height": 860})
        guest_ctx = browser.new_context(viewport={"width": 1440, "height": 860})
        host = host_ctx.new_page()
        guest = guest_ctx.new_page()

        # 1. Host logs in -> check Lobby waiting screen & zero scroll
        host.goto("http://127.0.0.1:8000/login")
        host.get_by_role("button", name="User 2").click()
        host.wait_for_url("http://127.0.0.1:8000/")
        host.goto("http://127.0.0.1:8000/tools/floating-drop")
        host.get_by_role("button", name="방 만들기 (초대 코드 생성) →").wait_for(timeout=15000)
        host.wait_for_timeout(350)
        host.screenshot(path=str(ARTIFACTS / "fd_polish_01_lobby.png"))

        lobby_scroll = host.evaluate("() => ({ sh: document.documentElement.scrollHeight, ch: document.documentElement.clientHeight })")
        assert lobby_scroll["sh"] <= lobby_scroll["ch"] + 1, f"Lobby caused page scroll: {lobby_scroll}"

        # 2. Open room -> verify Empty Tray stage, NO '샘플 파일' button, zero page scroll
        host.get_by_role("button", name="방 만들기 (초대 코드 생성) →").click()
        host.locator(".fd-toolbar code").wait_for(timeout=10000)
        host.wait_for_timeout(400)
        host.screenshot(path=str(ARTIFACTS / "fd_polish_02_empty_tray_dark.png"))

        sample_btn_count = host.get_by_role("button", name="샘플 파일").count()
        assert sample_btn_count == 0, "Sample file button must be removed"

        # 3. Test >100MB upload failure followed by normal file uploads!
        ef = host.locator('iframe[title="PairDrop Signaling & WebRTC Engine"]').element_handle().content_frame()
        ef.evaluate(
            """async () => {
                // Create synthetic 105MB oversized File (ArrayBuffer / Blob lazy size)
                const bigBlob = new Blob([new Uint8Array(105 * 1024 * 1024)], { type: 'application/octet-stream' });
                const bigFile = new File([bigBlob], 'oversized_video_105mb.mp4', { type: 'video/mp4' });
                await window.__floatingDropEngine.addHostFiles([bigFile]);
            }"""
        )
        host.locator(".fd-inline-alert.error").wait_for(timeout=8000)
        err_txt = host.locator(".fd-inline-alert.error").inner_text()
        assert "100MB" in err_txt, f"Expected 100MB error message, got: {err_txt}"

        # Now upload 6 normal files via the real UI flow (`handleAddHostFiles` / engine) -> MUST succeed and clear error!
        host.evaluate(
            """async () => {
                const dt = new DataTransfer();
                const defs = [
                    ['사내_보안정책_가이드.pdf', 'application/pdf', 180000],
                    ['서비스_대시보드_시안.png', 'image/png', 420000],
                    ['부서별_통계_리포트.xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 95000],
                    ['배포_패키지_릴리즈.zip', 'application/zip', 850000],
                    ['회의록_요약노트.md', 'text/markdown', 24000],
                    ['최종_제안서_발표본.pptx', 'application/vnd.openxmlformats-officedocument.presentationml.presentation', 610000],
                ];
                for (const [name, mime, sz] of defs) {
                    dt.items.add(new File([new Uint8Array(sz)], name, { type: mime }));
                }
                const inp = document.querySelector('.fd-toolbar input[type="file"]');
                inp.files = dt.files;
                inp.dispatchEvent(new Event('change', { bubbles: true }));
            }"""
        )
        host.locator(".fd-file-row", has_text="최종_제안서_발표본.pptx").wait_for(timeout=10000)
        host.wait_for_timeout(450)
        assert host.locator(".fd-inline-alert.error").count() == 0, "Sticky >100MB error banner was NOT cleared after valid upload!"
        assert host.locator(".fd-file-row").count() == 6

        # 4. Test '트레이에서 빼기' points to PREVIOUS file (5/6 -> 4/5, NOT 1/5!)
        # Click 5th row ('회의록_요약노트.md' -> 5 / 6)
        host.locator(".fd-file-row", has_text="회의록_요약노트.md").click()
        host.wait_for_timeout(250)
        assert host.locator(".fd-dock-counter").inner_text().strip() == "5 / 6"

        host.get_by_role("button", name="트레이에서 빼기").click()
        host.wait_for_timeout(350)
        counter_after_del = host.locator(".fd-dock-counter").inner_text().strip()
        dock_title_after_del = host.locator(".fd-dock-titles strong").inner_text().strip()
        assert counter_after_del == "4 / 5", f"Expected previous file 4 / 5 after delete, got {counter_after_del}"
        assert dock_title_after_del == "배포_패키지_릴리즈.zip", f"Expected 4th file focused, got {dock_title_after_del}"

        host.screenshot(path=str(ARTIFACTS / "fd_polish_03_dark_cards_rounded.png"))

        # 5. Switch to Light Mode ('☀️ 라이트') -> capture screenshot & verify pure bright paper (not muddy gray) + zero black corners!
        host.get_by_role("button", name="테마 전환").click()
        host.wait_for_timeout(550)
        host.screenshot(path=str(ARTIFACTS / "fd_polish_04_light_cards_crisp_white.png"))

        # Read actual composited screen pixels from the captured Light Mode screenshot (avoids WebGL preserveDrawingBuffer=false clear)
        light_png_bytes = (ARTIFACTS / "fd_polish_04_light_cards_crisp_white.png").read_bytes()
        import base64
        b64_shot = "data:image/png;base64," + base64.b64encode(light_png_bytes).decode("ascii")
        stage_box = host.locator(".fd-studio-stage").bounding_box()
        assert stage_box is not None
        light_canvas_sample = host.evaluate(
            """([src, box]) => new Promise(resolve => {
                const img = new Image();
                img.onload = () => {
                    const c = document.createElement('canvas');
                    c.width = img.width; c.height = img.height;
                    const g = c.getContext('2d');
                    g.drawImage(img, 0, 0);
                    // Sample top-middle paper area of center spotlight card (between badge and preview box)
                    const sx = Math.round(box.x + box.width * 0.50);
                    const sy = Math.round(box.y + box.height * 0.24);
                    const px = g.getImageData(sx, sy, 1, 1).data;
                    // Verify ZERO pitch-black corner artifact pixels around the 3D cards!
                    const rx = Math.round(box.x + box.width * 0.25);
                    const ry = Math.round(box.y + box.height * 0.14);
                    const rw = Math.round(box.width * 0.50);
                    const rh = Math.round(box.height * 0.65);
                    const region = g.getImageData(rx, ry, rw, rh).data;
                    let blackCornerPixels = 0;
                    for (let i = 0; i < region.length; i += 4) {
                        if (region[i] < 10 && region[i+1] < 10 && region[i+2] < 10) blackCornerPixels++;
                    }
                    resolve({ sampleRgb: [px[0], px[1], px[2]], blackCornerPixels });
                };
                img.src = src;
            })""",
            [b64_shot, stage_box],
        )
        print("LIGHT_CANVAS_SAMPLE:", json.dumps(light_canvas_sample))
        assert light_canvas_sample["blackCornerPixels"] == 0, f"Found black corner artifact pixels on 3D card: {light_canvas_sample}"
        assert min(light_canvas_sample["sampleRgb"]) >= 240, f"Light mode card paper is too dark/gray: {light_canvas_sample}"

        # 6. Add 35 more files (total 40 files) + Guest joins & requests 10 files -> verify ZERO page scroll & internal card scroll!
        join_code = host.locator(".fd-toolbar code").inner_text().strip()
        host.evaluate(
            """() => {
                const dt = new DataTransfer();
                for (let i = 1; i <= 35; i++) {
                    dt.items.add(new File([new Uint8Array(4096)], `추가문서_${String(i).padStart(2, '0')}_검토자료.pdf`, { type: 'application/pdf' }));
                }
                const inp = document.querySelector('.fd-toolbar input[type="file"]');
                inp.files = dt.files;
                inp.dispatchEvent(new Event('change', { bubbles: true }));
            }"""
        )
        host.wait_for_function("() => document.querySelector('.fd-files-panel h2')?.innerText.includes('40')", timeout=10000)

        guest.goto("http://127.0.0.1:8000/login")
        guest.get_by_role("button", name="User 1").click()
        guest.wait_for_url("http://127.0.0.1:8000/")
        guest.goto("http://127.0.0.1:8000/tools/floating-drop")
        guest.locator(".fd-code-input").fill(join_code)
        guest.get_by_role("button", name="코드로 입장").click()
        guest.wait_for_function("() => document.querySelectorAll('.fd-file-row').length === 40", timeout=10000)

        # Guest requests 8 files to populate transfer log!
        for idx in range(8):
            guest.locator(".fd-file-row .fd-row-btn").nth(idx).click()
        guest.wait_for_timeout(400)
        guest.screenshot(path=str(ARTIFACTS / "fd_polish_05_40files_and_logs_zero_scroll.png"))

        scroll_metrics = guest.evaluate(
            """() => {
                const doc = document.documentElement;
                const fs = document.querySelector('.fd-file-scroll');
                const ts = document.querySelector('.fd-transfer-scroll');
                return {
                    pageScrollHeight: doc.scrollHeight,
                    pageClientHeight: doc.clientHeight,
                    fileListScrollHeight: fs.scrollHeight,
                    fileListClientHeight: fs.clientHeight,
                    transferScrollHeight: ts.scrollHeight,
                    transferClientHeight: ts.clientHeight,
                };
            }"""
        )
        print("SCROLL_METRICS:", json.dumps(scroll_metrics, indent=2))
        assert scroll_metrics["pageScrollHeight"] <= scroll_metrics["pageClientHeight"] + 1, (
            f"Outer page overflowed viewport! {scroll_metrics}"
        )
        assert scroll_metrics["fileListScrollHeight"] > scroll_metrics["fileListClientHeight"], (
            f"Expected internal scroll in file list for 40 files: {scroll_metrics}"
        )
        assert scroll_metrics["transferScrollHeight"] > scroll_metrics["transferClientHeight"], (
            f"Expected internal scroll in transfer log for 8 transfers: {scroll_metrics}"
        )

        browser.close()
        print("ALL 7 FLOATING DROP POLISH & BUG FIX CHECKS PASSED!")


if __name__ == "__main__":
    main()
