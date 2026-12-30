"""CI smoke and visual checks with independent browser contexts and synthetic data."""

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / ".howl" / "frontend"


def check_logo(page):
    logo = page.locator(".wolf-logo:visible").first
    assert logo.evaluate("(element) => getComputedStyle(element).maskImage") != "none"
    image = Image.open(BytesIO(logo.screenshot())).convert("RGB")
    # Compare against the same box with its foreground temporarily removed.
    # The original artwork is a thin, antialiased outline at phone sizes.
    previous = logo.evaluate(
        "(element) => {const old = element.style.backgroundColor; "
        "element.style.backgroundColor = 'transparent'; return old;}"
    )
    try:
        blank = Image.open(BytesIO(logo.screenshot())).convert("RGB")
    finally:
        logo.evaluate("(element, color) => {element.style.backgroundColor = color;}", previous)
    assert image.size == blank.size
    differences = ImageChops.difference(image, blank).getcolors(
        maxcolors=image.width * image.height
    )
    assert differences is not None
    area = sum(n for n, rgb in differences if isinstance(rgb, tuple) and max(rgb) > 10)
    # Both a missing silhouette and an unmasked square are regressions.
    assert 0.01 < area / (image.width * image.height) < 0.9, ("logo", area, image.size)


def check_resize(page, width, height):
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_function(
        """() => {
            const shell = document.querySelector(".stage-shell");
            const canvas = shell?.querySelector("canvas");
            if (!canvas) return false;
            const style = getComputedStyle(shell);
            const expected = shell.clientWidth - parseFloat(style.paddingLeft)
                - parseFloat(style.paddingRight);
            const rect = canvas.getBoundingClientRect();
            const targetHeight = innerWidth <= 1024
                ? expected : Math.max(300, Math.min(720, innerHeight - 230));
            return Math.abs(rect.width - expected) <= 1
                && Math.abs(rect.height - targetHeight) <= 1
                && document.documentElement.scrollWidth <= innerWidth + 1
                && rect.left >= -1 && rect.right <= innerWidth + 1;
        }""",
        timeout=5000,
    )
    for selector in (".top-nav-bar", ".top-nav-right", ".sidebar", ".stage-shell"):
        box = page.locator(selector).bounding_box()
        assert box and box["x"] >= -1 and box["x"] + box["width"] <= width + 1, (
            width,
            selector,
            box,
        )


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
                # The full synthetic journey includes real playback and cut
                # animation timers. Individual fixture waits remain bounded.
                result.wait_for(timeout=60000)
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
                check_logo(page)
                if name == "desktop":
                    for target_width in (1280, 900, 320, width):
                        check_resize(page, target_width, height)
                assert not errors, errors
            finally:
                page.set_viewport_size({"width": width, "height": height})
                page.screenshot(path=OUT / f"{name}.png", full_page=True)
                page.close()
        browser.close()


if __name__ == "__main__":
    main()
