"""Check historical archive rows separately from current USB transfer resume."""
import os
import time
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
from xel_importer import raw_fixture
from lab_r5_legacy import ORIGIN, SyntheticAdapter, exercise, until


def resume_partial(page, engine, adapter, source, output):
    adapter.approve(source.id, 1)
    key = engine.prepare(1, source.id, 'archive', [], 'Partial', retries=1)
    read = adapter.read_raw

    def interrupt(connection, lease, offset, length):
        if offset:
            raise OSError('Interrupted after first range')
        return read(connection, lease, offset, length)

    with patch.object(adapter, 'read_raw', interrupt):
        engine.submit(key)
        until(lambda: engine.image(1, key)['status'], lambda s: s == 'interrupted')
    expected = raw_fixture.whole_disk(source.medium)
    image = output/'Partial'/'disk.img'
    saved_map = output/'Partial'/'disk.map'
    retained = image.stat().st_ino, saved_map.stat().st_ino
    before = image.read_bytes()
    assert before[:raw_fixture.CHUNK] == expected[:raw_fixture.CHUNK] and before != expected

    page.reload()
    row = page.locator(f'#jobs [data-job-id="{key}"]')
    expect(row).to_have_attribute('data-state', 'interrupted', timeout=30000)
    resume = row.get_by_role('button', name='Resume', exact=True)
    adapter.approve(source.id, 1)
    with patch.object(adapter, 'read_raw', wraps=read) as reads:
        with page.expect_response(lambda r: r.url.endswith('/'+key+'/resume')) as event:
            resume.click()
        response = event.value
        assert not response.request.post_data_json['connection']
        assert response.status == 202, (response.status, response.text())
        assert response.json()['job'] == key
        until(lambda: engine.image(1, key)['status'], lambda s: s == 'complete')
        assert engine.image(1,key)['retries']==1
        assert reads.call_args_list[0].args[2] == raw_fixture.CHUNK
        assert all(call.args[0] == source.id and call.args[2] >= raw_fixture.CHUNK
                   for call in reads.call_args_list)
    assert retained == (image.stat().st_ino, saved_map.stat().st_ino)
    assert image.read_bytes() == expected
    assert engine.report(1, key)['state'] == 'completed'
    expect(row).to_have_attribute('data-state', 'completed', timeout=30000)
    expect(resume).to_have_count(0)


def prior(page, app, output, mode):
    engine = app.state.archives
    adapter = SyntheticAdapter(app.state.db)
    other, source = adapter.discover()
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
            adapter.approve(other.id, 1)
            # An explicit mismatched connection must not fall back to the
            # authorized original, even when both fixtures are available.
            endpoint = ORIGIN+'/api/images/'+key+'/resume'
            page.route(endpoint, lambda r: r.fallback(post_data={
                **r.request.post_data_json, 'connection':other.id}), times=1)
            with page.expect_response(endpoint) as event:
                resume.click()
            assert event.value.status == 409 and 'identity' in event.value.json()['detail']
            assert engine.report(1,key)['state']=='interrupted'
            adapter.revoke(source.id, 1)
            with page.expect_response(lambda r:r.url.endswith('/'+key+'/resume')) as event:
                resume.click()
            # A blank selector must never restore a withdrawn permission.
            assert not event.value.request.post_data_json['connection']
            assert event.value.status==403 and 'source' in event.value.json()['detail'].lower()
            assert engine.report(1,key)['state']=='interrupted'
            assert not (output/'Prior').exists()
            adapter.approve(source.id, 1)
            page.once("dialog",lambda d:d.accept("Retry"))
            with page.expect_response(lambda r:r.url.endswith('/'+key+'/retry')) as event:
                retry.click()
            assert event.value.status==202
            result=event.value.json()['job']
            assert result!=key
            until(lambda: engine.image(1,result)['status'],lambda s:s=='complete')
            assert (output/'Retry'/'disk.img').read_bytes()==raw_fixture.whole_disk(source.medium)
            assert engine.report(1,key)['state']=='interrupted'
            resume_partial(page,engine,adapter,source,output)
        print('PASS historical archive',mode,'no sample controls' if mode=='C' else
              'wrong and revoked sources refused, retry cancelled then verified, partial resumed in place',flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,[prior])
        browser.close()
