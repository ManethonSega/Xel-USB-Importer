"""Follow every dashboard tile and both conditional archive links on disposable media."""
import os
import threading
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from lab_r5_legacy import ORIGIN, SyntheticAdapter, exercise, until


def dashboard(page, app, output, mode):
    page.set_default_timeout(30000)
    overview = page.locator('#overview')
    for href, target in [('#drives','[data-view="drives"]'),('#jobs','[data-view="jobs"]'),
                         ('#browser','#tree'),('/archive#library-panel','#library-panel')]:
        page.goto(ORIGIN+'/#home')
        overview.locator(f'a[href="{href}"]').click()
        expect(page.locator(target)).to_be_visible()
        assert page.url.endswith(href)
    print('PASS dashboard tiles and destination link',mode,flush=True)
    engine = app.state.archives
    adapter = SyntheticAdapter(app.state.db)
    source = next(iter(adapter.discover()))
    entered, release = threading.Event(), threading.Event()
    real = adapter.read_raw

    def gate(*args):
        data = real(*args)
        if not entered.is_set():
            entered.set()
            assert release.wait(100)
        return data

    with patch.object(engine, 'adapter', adapter):
        adapter.approve(source.id, 1)
        key = engine.prepare(1, source.id, 'archive', [], 'Dashboard')
        with patch.object(adapter, 'read_raw', gate):
            engine.submit(key)
            try:
                assert entered.wait(10)
                page.goto(ORIGIN+'/#home')
                overview.locator('a[href="/archive#history-panel"]').click()
                expect(page.locator('#history-panel')).to_be_visible()
                page.goto(ORIGIN+'/#jobs')
                page.locator(f'#transfers [data-job="{key}"]').get_by_text('Job controls and report').click()
                expect(page.locator('#history-panel')).to_be_visible()
                assert engine.report(1,key)['state']=='running'
            finally:
                release.set()
            until(lambda: engine.image(1,key)['status'],lambda s:s=='complete')
        assert (output/'Dashboard'/'disk.img').is_file()
        print('PASS running archive report links and completion',mode,flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,[dashboard])
        browser.close()
