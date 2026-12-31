"""Use a fresh browser with the installed services, no scripted API replies."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright


def capture(method, address, step):
    evidence = Path(os.environ["GITHUB_WORKSPACE"]) / "installed"
    evidence.mkdir(exist_ok=True)
    label=method if method=="Combined" else method[0]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome",args=["--no-proxy-server"])
        for width in ((1280,) if step=="transfer" else (1280,390)):
            page = browser.new_page(ignore_https_errors=True, viewport=dict(width=width,height=890))
            page.set_default_timeout(25000)
            view = {"sources":"#drives","browser": "#drives", "library": "archive#library-panel", "transfer": "#jobs"}[step]
            page.goto("https://"+address+":8765/"+view)
            try:
                if step=='sources':
                    page.locator('#source-filters').get_by_role('button',name='Card').click()
                    page.wait_for_function("() => document.querySelectorAll('#drives article').length===2")
                    page.locator('#source-filters').get_by_role('button',name='All').click()
                    page.wait_for_function("() => document.querySelectorAll('#drives article').length===4")
                elif step=='transfer':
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
                    assert method in page.locator('#method').text_content()
                    assert page.locator('#browser').is_visible()
                    for unrelated in ('#drives', '#transfers', '#preferences'):
                        assert not page.locator(unrelated).is_visible(), unrelated
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            finally:
                page.evaluate("window.scrollTo(0,0)")
                page.screenshot(path=str(evidence/f'{label}-{step}-{width}.png'),full_page=True)
                page.close()
        browser.close()
    print('PASS: installed interface',method,step)
