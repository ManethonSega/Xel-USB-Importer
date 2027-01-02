"""Small-screen settings routing and keyboard confirmation, generated app state."""
import os
from playwright.sync_api import sync_playwright,expect
from lab_r5_legacy import exercise,ORIGIN


def keyboard(page,app,output,method):
    page.set_viewport_size(dict(width=390,height=844))
    page.goto(ORIGIN+'/#home')
    menu=page.locator('#menu')
    menu.press('Enter')
    expect(menu).to_have_attribute('aria-expanded','true')
    page.keyboard.press('Escape')
    expect(menu).to_have_attribute('aria-expanded','false')
    expect(menu).to_be_focused()
    menu.press('Space')
    page.locator('#rail a[href="#preferences"]').press('Enter')
    expect(menu).to_have_attribute('aria-expanded','false')
    links=page.locator('#settings-menu a')
    expect(links).to_have_count(7)
    for i,heading in enumerate(('Storage pools','Folders','Device history','Performance',
                                'Transfer defaults','Diagnostics','Setup guide')):
        item=links.nth(i)
        expect(item).to_have_text(heading)
        item.press('Enter')
        expect(item).to_have_attribute('aria-current','page')
        expect(page.locator('#rail a[aria-current="page"]')).to_have_text('Settings')
        expect(page.locator('#settings-content > :visible')).to_have_count(1)
        assert page.url.endswith(item.get_attribute('href')),page.url
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),heading
    page.go_back()
    expect(links.nth(5)).to_have_attribute('aria-current','page')
    page.reload()
    expect(links.nth(5)).to_have_attribute('aria-current','page')
    expect(page.locator('[data-view="preferences"] h1')).to_be_focused()
    print('PASS',method,'mobile keyboard, Escape, seven settings, width, Back, reload, focus',flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,[keyboard])
        browser.close()
