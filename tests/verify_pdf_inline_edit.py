"""Verify selection, in-place typing and saved glyphs through the PDF Write iframe."""
import os
import base64
from pathlib import Path

from playwright.sync_api import sync_playwright

from verify_font_match_and_loading import find_browser


def main():
    base = os.environ.get("TOOLBOX_TEST_URL", "http://127.0.0.1:8000")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=find_browser())
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.on("pageerror", lambda exc: print("Browser error:", exc))
        page.goto(base + "/login")
        page.get_by_role("button", name="User 1").click()
        page.wait_for_url(base + "/")
        page.goto(base + "/tools/pdf-write")
        iframe = page.locator('iframe[title="PDF Write (Folio Editor)"]')
        f = iframe.element_handle().content_frame()
        f.wait_for_function("() => Boolean(window.__folioToolBox)")
        f.locator("#emptyBlank").click()
        canvas = f.locator(".page canvas[data-painted]")
        canvas.wait_for()
        f.evaluate("""async () => {
          const api = window.__folioToolBox;
          const blank = await api.exportBytes();
          const seed = async (ko, en) => {
            await api.openBytes(blank, 'blank.pdf');
            api.addTextItem(0, {x:48, y:42, size:17.25, color:'#111111',
              font:'GowunBatang-Bold', text:ko});
            api.addTextItem(0, {x:48, y:92, size:15.5, color:'#111111',
              font:'Carlito-BoldItalic', text:en});
            return api.exportBytes();
          };
          window.original = await seed('한글 원문. 다음 문장.', 'Edit this. One more.');
          window.reference = await seed('글한 원문. 다음 문장.', 'Edit this. One more.');
          await api.openBytes(window.original, 'inline-test.pdf');
        }""")
        canvas.wait_for()
        layer = f.locator(".page .layer")
        hover = layer.locator(".edit-hover")
        editor = f.locator(".source-draft [contenteditable]")
        items = "() => window.__folioToolBox.getItems(0)"
        selection = "() => getSelection().toString()"

        def point(x, y):
            bounds = layer.bounding_box()
            scale = bounds["width"] / 612
            return bounds["x"] + x * scale, bounds["y"] + y * scale

        def click(x, y):
            page.mouse.click(*point(x, y))
            editor.wait_for()

        def preview(x, y):
            page.mouse.move(*point(x, y))
            hover.wait_for()
            return hover.bounding_box()

        # Discover text immediately after open, with no mutation or edit focus.
        assert f.evaluate("() => window.__folioToolBox.getState().tool") == "select"
        word = preview(58, 50)
        assert word["x"] <= point(58, 50)[0] < word["x"] + word["width"] < point(98, 50)[0]
        assert not f.evaluate(items) and f.locator("#undo").is_disabled()
        assert not f.locator("[contenteditable]:focus").count()
        if output_dir := os.environ.get("TOOLBOX_TEST_ARTIFACTS"):
            folder = Path(output_dir)
            folder.mkdir(parents=True, exist_ok=True)
            x, y = point(34, 27)
            page.screenshot(path=str(folder / "hover-preview.png"), clip={"x": x, "y": y, "width": 290, "height": 124})
        page.mouse.move(*point(110, 50))
        f.wait_for_function("left => parseFloat(document.querySelector('.edit-hover')?.style.left) > left", arg=word["width"] + 48)
        page.mouse.move(*point(300, 190))
        hover.wait_for(state="hidden")
        preview(58, 50)
        page.mouse.down()
        page.mouse.move(*point(78, 50), steps=8)
        hover.wait_for(state="hidden")
        page.mouse.up()
        assert f.evaluate(selection).strip() and not f.evaluate(items)

        f.locator('[data-tool="whiteout"]').click()
        page.mouse.move(*point(58, 50))
        f.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        assert not hover.count()
        f.locator('[data-tool="edit"]').click()
        assert preview(58, 50) == word
        click(58, 50)
        hover.wait_for(state="hidden")
        assert f.evaluate(selection) == "한글"
        assert f.evaluate(items) == [] and f.locator("#undo").is_disabled()
        assert editor.evaluate("s => getComputedStyle(s).color") == "rgba(0, 0, 0, 0)"
        assert "원본" in f.locator("#font option:checked").inner_text()
        assert float(f.locator("#size").input_value()) == 17.25
        # A save while text is selected must retain every source pixel.
        f.evaluate("""async () => {
          window.originalRaster = document.querySelector('.page canvas').toDataURL();
          await window.__folioToolBox.openBytes(await window.__folioToolBox.exportBytes(), 'noop.pdf');
        }""")
        canvas.wait_for()
        assert canvas.evaluate("c => c.toDataURL() === window.originalRaster")

        f.locator("#editScope").select_option("sentence")
        sentence = preview(110, 51)
        assert abs(sentence["x"] - word["x"]) < 1 and sentence["width"] > word["width"]
        click(110, 51)
        assert f.evaluate(selection) == "한글 원문."
        page.mouse.move(*point(48.5, 51))
        page.mouse.down()
        page.mouse.move(*point(79.5, 51), steps=8)
        page.mouse.up()
        assert f.evaluate(selection) == "한글" and not f.evaluate(items), (
            f.evaluate(selection), editor.bounding_box(), point(48.5, 51), point(79.5, 51)
        )
        click(70, 99)
        assert f.evaluate(selection) == "Edit this."
        assert "Carlito-BoldItalic" in f.locator("#font option:checked").inner_text()
        f.locator("#editScope").select_option("line")
        whole_line = preview(70, 99)
        click(70, 99)
        assert f.evaluate(selection) == "Edit this. One more."
        assert abs(editor.bounding_box()["width"] - whole_line["width"]) < 3
        page.keyboard.press("Escape")
        assert f.locator(".source-draft").count() == 0 and not f.evaluate(items)

        # A horizontal right-to-left drag at non-default zoom overrides the click scope.
        korean_line = preview(82, 50)
        f.locator("#zoomIn").click()
        f.locator('[data-tool="edit"]').click()
        zoomed = preview(82, 50)
        assert abs(zoomed["width"] - korean_line["width"] * 1.2) < 1
        page.mouse.move(*point(82, 50))
        page.mouse.down()
        page.mouse.move(*point(48, 50), steps=8)
        assert f.locator(".edit-lasso").bounding_box()["height"] >= 12
        assert not hover.count()
        page.mouse.up()
        editor.wait_for()
        assert f.evaluate(selection) == "한글"
        page.keyboard.insert_text("글한")
        assert f.locator(".source-draft").count() == 0
        assert f.evaluate(items)[-1]["text"] == "글한"
        before_move = f.evaluate(items)[-1]
        grip = f.locator(".text-item.sel .text-grip").bounding_box()
        gx, gy = grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2
        page.mouse.move(gx, gy)
        page.mouse.down()
        page.mouse.move(gx + 15, gy + 12, steps=4)
        page.mouse.up()
        moved = f.evaluate(items)[-1]
        assert abs(moved["x"] - before_move["x"] - 10) < 0.1
        assert abs(moved["y"] - before_move["y"] - 8) < 0.1
        f.locator("#undo").click()
        f.evaluate("async () => { window.edited = await window.__folioToolBox.exportBytes() }")
        f.locator("#undo").click()
        assert not f.evaluate(items)
        f.locator("#redo").click()
        assert f.evaluate(items)[-1]["text"] == "글한"

        # Compare a reopened saved edit to a fresh reference set in the original face.
        f.evaluate("() => window.__folioToolBox.openBytes(window.reference, 'reference.pdf')")
        canvas.wait_for()
        f.evaluate("""() => {
          const c = document.querySelector('.page canvas');
          window.refPixels = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
        }""")
        f.evaluate("() => window.__folioToolBox.openBytes(window.edited, 'saved.pdf')")
        canvas.wait_for()
        diff = canvas.evaluate("""c => {
          const data = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
          let changed = 0, different = 0, ink = 0;
          for (let j = 0; j < data.length; j += 4) {
            if (window.refPixels[j] < 180) ink++;
            const delta = Math.max(...[0, 1, 2].map(k => Math.abs(window.refPixels[j+k] - data[j+k])));
            if (delta > 0) different++;
            if (delta > 36) changed++;
          }
          return {changed, different, ink};
        }""")
        assert diff["ink"] > 300 and diff["changed"] < diff["ink"] * 0.06, diff

        # Replace an English word with both a source glyph and a new Korean glyph.
        f.locator("#editScope").select_option("partial")
        click(58, 50)
        assert f.evaluate(selection) == "글한"
        click(58, 99)
        assert f.evaluate(selection) == "Edit"
        page.keyboard.insert_text("E봄")
        assert "원본 서체에 없는 글자" in f.locator("#status").inner_text()
        f.evaluate("""async () => {
          window.mixed = await window.__folioToolBox.exportBytes();
          await window.__folioToolBox.openBytes(window.mixed, 'mixed.pdf');
        }""")
        canvas.wait_for()
        f.wait_for_function("() => document.querySelector('.textLayer')?.textContent.includes('봄')")
        assert "E봄" in f.locator(".textLayer").inner_text().replace("\n", "").replace(" ", "")
        if output_dir:
            for name in ("edited", "reference", "mixed"):
                data = f.evaluate("key => window[key].toBase64()", name)
                (folder / (name + ".pdf")).write_bytes(base64.b64decode(data))
        print("Hover, click, drag, scopes, undo, original and fallback glyphs verified.", diff)
        browser.close()


if __name__ == "__main__":
    main()
