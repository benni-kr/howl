"""CI smoke and visual checks with independent browser contexts and synthetic data."""

from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / ".howl" / "frontend"


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        for name, width, height in [("desktop", 1440, 1000), ("narrow", 390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            # Playwright stores metadata on the callback. A built-in list method
            # cannot carry it. Bind each page's log when registering the handler.
            page.on("pageerror", lambda error, log=errors: log.append(error))

            # Serve only an in-memory fixture under a test origin. No live requests.
            def route(request):
                if request.request.url == "https://howl.test/":
                    request.fulfill(path=OUT / "browser.html", content_type="text/html")
                else:
                    request.abort()

            page.route("**/*", route)
            try:
                page.goto("https://howl.test/")
                result = page.locator("output[data-status]")
                result.wait_for(timeout=30000)
                print(name, result.inner_text())
                assert result.get_attribute("data-status") == "PASS", (result.inner_text(), errors)
                canvas = page.locator(".stage-shell canvas")
                box = canvas.bounding_box()
                assert box and 0 <= box["x"] and box["x"] + box["width"] <= width + 1
                image = Image.open(BytesIO(canvas.screenshot())).convert("RGB")
                # A blank WebGL surface can have the correct size. Verify that both
                # checkerboard colours fill substantial regions after undo and redo.
                pixels = image.getcolors(maxcolors=image.width * image.height)
                assert pixels is not None
                for color in [(192, 132, 252), (107, 33, 168)]:
                    area = sum(
                        n
                        for n, rgb in pixels
                        if isinstance(rgb, tuple)
                        and max(abs(x - y) for x, y in zip(rgb, color, strict=True)) <= 5
                    )
                    assert area > image.width * image.height * 0.02, (name, color, area)
                assert not errors, errors
            finally:
                page.screenshot(path=OUT / f"{name}.png", full_page=True)
                page.close()
        browser.close()


if __name__ == "__main__":
    main()
