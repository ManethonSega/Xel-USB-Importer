"""Check historical archive rows separately from current USB transfer resume."""
import os
import time
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
from xel_importer import raw_fixture
from lab_r5_legacy import ORIGIN, SyntheticAdapter, exercise, until


def prior(page, app, output, mode):
    engine = app.state.archives
    adapter = SyntheticAdapter(app.state.db)
    source = adapter.discover()[0]
    with patch.object(engine, 'adapter', adapter):
        adapter.approve(source.id, 1)
        key = engine.prepare(1, source.id, 'archive', [], 'Prior')
        engine.submit(key,not_before=time.time()+3600)
        page.goto(ORIGIN+'/archive#history-panel')
        row=page.locator(f'#jobs [data-job-id="{key}"]')
        expect(row).to_be_visible(timeout=30000)
        if row.get_attribute('data-state')=='queued':
            row.get_by_role('button',name='Pause',exact=True).click()
            expect(row).to_have_attribute('data-state','interrupted',timeout=20000)
        resume=row.get_by_role('button',name='Resume',exact=True)
        retry=row.get_by_role('button',name='Retry in new folder',exact=True)
        if mode=='C':
            expect(resume).to_have_count(0)
            expect(retry).to_have_count(0)
        else:
            page.once("dialog",lambda d:d.dismiss())
            retry.click()
            assert not (output/'Retry').exists()
            with page.expect_response(lambda r:r.url.endswith('/'+key+'/resume')) as event:
                resume.click()
            # This synthetic history entry has no source in the archived
            # sample selector. A blank connection must not begin reading.
            assert not event.value.request.post_data_json['connection']
            assert event.value.status==403 and 'source' in event.value.json()['detail']
            assert engine.report(1,key)['state']=='interrupted'
            page.once("dialog",lambda d:d.accept("Retry"))
            with page.expect_response(lambda r:r.url.endswith('/'+key+'/retry')) as event:
                retry.click()
            assert event.value.status==202
            result=event.value.json()['job']
            assert result!=key
            until(lambda: engine.image(1,result)['status'],lambda s:s=='complete')
            assert (output/'Retry'/'disk.img').read_bytes()==raw_fixture.whole_disk(source.medium)
            assert engine.report(1,key)['state']=='interrupted'
        print('PASS historical archive',mode,'no sample controls' if mode=='C' else
              'empty connection refused, retry cancelled then verified in a new folder',flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,[prior])
        browser.close()
