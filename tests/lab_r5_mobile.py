"""Mobile workspace buttons are created at runtime on both managed routes."""
import os

from playwright.sync_api import sync_playwright, expect
from lab_r5_legacy import ORIGIN, exercise


def menus(page, app, output, mode):
    page.set_viewport_size(dict(width=390,height=844))
    page.set_default_timeout(30000)
    for route,key in [('/#home','menu'),('/archive#library-panel','open-menu')]:
        if key=='menu':
            delayed=[]
            page.route(ORIGIN+'/api/usb',lambda r:delayed.append(r),times=1)
            with page.expect_request(ORIGIN+'/api/usb'):
                page.goto(ORIGIN+route)
            trigger=page.locator('#menu')
            try:
                trigger.click()
                page.keyboard.press('Escape')
                expect(trigger).to_be_focused()
            finally:
                delayed.pop().fallback()
            expect(page.locator('#overview .tiles')).to_be_visible(timeout=30000)
            expect(trigger).to_be_focused(timeout=2000)
            print('PASS Escape before the initial inventory',mode,flush=True)
            page.goto('about:blank')
        # Hold the first inventory response until a keyboard user has moved
        # off the initial link. Initial navigation must preserve that choice.
        pending = []
        page.route(ORIGIN+'/api/usb',lambda r: pending.append(r),times=1)
        with page.expect_request(ORIGIN+'/api/usb'):
            page.goto(ORIGIN+route)
        menu=page.locator('#'+key)
        rail=page.locator('#rail')
        target=rail.get_by_role('link',name='Connected drives' if key=='menu' else 'Deleted-file recovery')
        try:
            menu.click()
            expect(menu).to_have_attribute('aria-expanded','true')
            expect(rail.locator('a:focus')).to_have_count(1)
            page.keyboard.press('Tab')
            expect(target).to_be_focused()
        finally:
            pending.pop().fallback()
        expect(page.locator('#method')).not_to_be_empty(timeout=30000)
        expect(page.locator('#overview .tiles' if key=='menu' else '#library-panel')).to_be_visible(timeout=30000)
        expect(menu).to_have_attribute('aria-expanded','true')
        expect(target).to_be_focused()
        page.keyboard.press('Escape')
        expect(menu).to_be_focused()
        expect(menu).to_have_attribute('aria-expanded','false')
        print('PASS mobile menu retains keyboard focus across startup',mode,route,flush=True)
        menu.click()
        expect(menu).to_have_attribute('aria-expanded','true')
        expect(page.locator('#rail a:focus')).to_have_count(1)
        page.keyboard.press('Escape')
        expect(menu).to_be_focused()
        expect(menu).to_have_attribute('aria-expanded','false')
        menu.click()
        menu.click()
        expect(menu).to_have_attribute('aria-expanded','false')
        menu.click()
        page.locator('#rail').get_by_text('File explorer',exact=True).click()
        expect(page.locator('[data-view="browser"]')).to_be_visible(timeout=30000)
        expect(page.locator('#menu')).to_have_attribute('aria-expanded','false')
        page.goto(ORIGIN+route)
        expect(page.locator('#overview .tiles' if key=='menu' else '#library-panel')).to_be_visible(timeout=30000)
        page.locator('#running-link').click()
        expect(page.locator('[data-view="jobs"]')).to_be_visible(timeout=30000)
        assert page.url.endswith('#jobs')
        print('PASS mobile menu, Escape, File explorer and transfer link',mode,route,flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,[menus])
        browser.close()
