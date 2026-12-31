"""Use a fresh browser with the installed services, no scripted API replies."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright


def capture(method, address, step):
    evidence = Path(os.environ["GITHUB_WORKSPACE"]) / "installed"
    evidence.mkdir(exist_ok=True)
    label=method[0]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome",args=["--no-proxy-server"])
        for width in ((1280,) if step=="transfer" else (1280,390)):
            page = browser.new_page(ignore_https_errors=True, viewport=dict(width=width,height=890))
            page.set_default_timeout(25000)
            page.goto("https://"+address+":8765/"+("archive#library-panel" if step=="library" else ""))
            try:
                if step=='transfer':
                    page.wait_for_function('''() => [...document.querySelectorAll('#transfers article')].some(card => card.textContent.includes('Creating disk image') && card.textContent.includes('MB/s now') && card.textContent.includes('remaining') && card.querySelector('progress')?.value > 0)''')
                elif step=='library':
                    page.locator('#image-library button').first.click()
                    page.locator('#image-inspect:enabled').wait_for()
                    page.locator('#image-inspect').click()
                    page.locator("#recovery-controls").wait_for()
                    page.locator("#result-groups button").filter(has_text="DOCS").first.click()
                    page.get_by_text("HELLO.TXT",exact=False).first.wait_for()
                else:
                    page.locator('#drives button').filter(has_text='Browse').first.click()
                    page.locator('#files input[type=checkbox]').first.wait_for()
                    page.locator("#files button").filter(has_text="DOCS").first.click()
                    page.locator("#files").get_by_text("HELLO.TXT",exact=False).first.wait_for()
                    assert method in page.locator('#method').inner_text()
            finally:
                page.evaluate("window.scrollTo(0,0)")
                page.screenshot(path=str(evidence/f'{label}-{step}-{width}.png'),full_page=True)
                page.close()
        browser.close()
    print('PASS: installed interface',method,step)
