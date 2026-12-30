"""Capture actual portal markup with deterministic connectivity responses."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

folder = Path("docs/screenshots/run23g")
folder.mkdir(exist_ok=True, parents=True)
html = Path(__file__).with_name("portal.html").read_text()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("XEL_CHROMIUM"))
    for width in (1140,390):
        page = browser.new_page(viewport={"width":width, "height":760})
        page.route("https://xel.test/xel/",lambda route:route.fulfill(content_type="text/html",body=html))
        for ready, label in ((False,'starting'),(True,'ready')):
            page.unroute("https://xel.test/xel/ready")
            page.route("https://xel.test/xel/ready",lambda r:r.fulfill(
                status=200 if ready else 503,body="ready" if ready else "Waiting"))
            page.goto("https://xel.test/xel/",wait_until="networkidle")
            assert page.locator('#go').is_visible()==ready
            assert page.locator('#go').get_attribute('href')=='/'
            assert page.evaluate('document.body.scrollWidth <= window.innerWidth')
            if width>400 or ready:
                page.screenshot(path=str(folder/f"{label}-{width}.png"),full_page=True)
        page.close()
    browser.close()
print("PASS: starting and ready views, desktop and mobile")
