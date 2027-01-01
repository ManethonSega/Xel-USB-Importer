"""Managed archive controls on disposable media. No host USB or NAS required."""
import os
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from test_r5_recovery import prepare, client, usb, ORIGIN
from xel_importer import raw_fixture, recovery_scan
from xel_importer.devices import SyntheticAdapter
from xel_importer.importer import ImportDenied


def until(read, ok, seconds=45):
    deadline = time.monotonic() + seconds
    while True:
        value = read()
        if ok(value):
            return value
        assert time.monotonic() < deadline, str(value)[:600]
        time.sleep(.1)


def open_image(page, key):
    page.goto(ORIGIN + '/archive?image=' + key + '#library-panel')
    expect(page.locator('#image-title')).not_to_be_empty(timeout=25000)


def submit(page, key, endpoint, expected=200):
    with page.expect_response(lambda r: endpoint in r.url and r.request.method=='POST') as event:
        page.locator('#' + key).click()
    response = event.value
    assert response.status == expected, (key,response.status,response.text()[:400])
    return response.json()


def checkpoint(page, app, output, method):
    engine = app.state.archives
    adapter = SyntheticAdapter(app.state.db)
    source, other = adapter.discover()
    entered, release = threading.Event(), threading.Event()
    real = adapter.read_raw

    def gate(*args):
        data = real(*args)
        if not entered.is_set():
            entered.set()
            assert release.wait(50)
        return data

    with patch.object(engine, 'adapter', adapter):
        adapter.approve(source.id, 1)
        key = engine.prepare(1, source.id, 'archive', [], 'Interrupted')
        with patch.object(adapter, 'read_raw', gate):
            engine.submit(key)
            try:
                assert entered.wait(10),engine.report(1,key)['detail']
                open_image(page,key)
                submit(page,'image-stop','/'+key+'/stop')
            finally:
                release.set()
            until(lambda: engine.image(1,key)['status'],lambda s:s=='interrupted')
        assert engine.report(1,key)['state']=='interrupted'
        assert (output/'Interrupted'/'disk.img').exists()
        print('PASS active checkpoint stop',method,flush=True)
        adapter.approve(other.id, 1)
        key = engine.prepare(1, other.id, 'archive', [], 'Retry', chain='metadata')
        with patch.object(engine,'continue_chain',side_effect=ImportDenied('Temporary destination failure')):
            engine.run_image(key)
        image = engine.image(1,key)
        assert image['status']=='complete' and not image['chain_job'],engine.report(1,key)['detail']
        assert 'review required' in image['chain_state']
        open_image(page,key)
        page.locator('#disk-tools summary').click()
        job = submit(page,'chain-continue','/'+key+'/continue-chain',202)['job']
        report = until(lambda:engine.report(1,job),lambda r:r['state'] in ('completed','failed','interrupted'))
        assert report['state']=='completed',report['detail']
        assert engine.image(1,key)['chain_job']==job
        expect(page.locator('#chain-continue')).to_be_hidden()
        expected = ('Deleted but still recoverable on '+other.medium+'\n').encode()
        found = list(output.glob('Retry-recovered-*/**/*OST.TXT'))
        assert len(found)==1 and found[0].read_bytes()==expected,found
        assert (output/'Retry'/'disk.img').read_bytes()==raw_fixture.whole_disk(other.medium)
        print('PASS retry chain, one recovery and exact bytes',method,flush=True)


def register(app, output, label, data):
    name = label+'.img'
    (output/name).write_bytes(data)
    engine=app.state.archives
    job, key=engine.queue_register(1,'archive',[],name,label,[],512)
    engine.run_catalog(job)
    assert engine.image(1,key)['status']=='registered'
    return key


def signature(page, app, output, method):
    # 501 raw candidates deliberately cross both the 100-row UI and 500-row API pages.
    data=(raw_fixture.png()+raw_fixture.PDF*500).ljust(recovery_scan.STEP+512,b'\0')
    key=register(app,output,'Signature',data)
    open_image(page,key)
    entered,release=threading.Event(),threading.Event()
    real=recovery_scan.advance

    def gate(*args,**kwargs):
        entered.set()
        assert release.wait(50)
        return real(*args,**kwargs)

    with patch.object(recovery_scan,'advance',gate):
        try:
            submit(page,'signature-search','/search/start')
            assert entered.wait(10)
            submit(page,'scan-switch','/search/pause')
        finally:
            release.set()
        expect(page.locator('#scan-switch')).to_have_text('Resume search',timeout=30000)
        submit(page,'scan-switch','/search/start')
    expect(page.locator('#scan-state')).to_have_text('Signature search complete',timeout=75000)
    expect(page.locator('#scan-range')).to_contain_text('1 to 500 of 501')
    page.locator('#recovery-next').click()
    expect(page.locator('#recovery-page-label')).to_contain_text('Page 2')
    page.locator('#recovery-prev').click()
    expect(page.locator('#recovery-page-label')).to_contain_text('Page 1')
    page.locator('#scan-next').click()
    expect(page.locator('#scan-range')).to_contain_text('501 to 501')
    page.locator('#scan-prev').click()
    expect(page.locator('#scan-range')).to_contain_text('1 to 500')
    page.locator('#file-facets button').filter(has_text='Pictures').click()
    page.locator('#file-view').select_option('grid')
    page.locator('#load-thumbs').click()
    expect(page.locator('#thumbnail-note')).to_contain_text('1 of 1 previews loaded',timeout=20000)
    page.locator('#recovery-entries canvas').first.click()
    page.locator('#preview-file').click()
    expect(page.locator('#preview-picture')).to_be_visible(timeout=12000)
    page.reload()
    review=submit(page,'signature-search','/search/status')
    assert review['total']==501 and not review['running']
    print('PASS pause, resume, both pagers, thumbnails, picture preview and reopen',method,flush=True)


def destination(page,app,output,method):
    data=raw_fixture.whole_disk('fixture-a')
    key=register(app,output,'Destination',data)
    open_image(page,key)
    page.locator('#search-lost').click()
    expect(page.locator('#recovery-entries')).to_contain_text('OST.TXT',timeout=25000)
    page.locator('#select-shown').click()
    page.locator('#recovery-controls .choose-folder').click()
    page.locator('#mkdir input').fill('Restore')
    page.locator('#mkdir button').click()
    folder = page.locator('#folders button').filter(has_text='Restore')
    expect(folder).to_be_visible()
    page.locator('#folder-filter').fill('other')
    expect(folder).to_have_count(0)
    page.locator('#folder-filter').fill('Rest')
    page.locator('#tiles').click()
    expect(page.locator('#tiles')).to_have_attribute('aria-pressed','true')
    folder.click()
    expect(page.locator('#path')).to_contain_text('Restore')
    page.locator('#folder-back').click()
    expect(page.locator('#path')).not_to_contain_text('Restore')
    page.locator('#folder-forward').click()
    expect(page.locator('#path')).to_contain_text('Restore')
    page.locator('#up').click()
    expect(folder).to_be_visible()
    page.locator('#split').click()
    page.locator('#second-folders button').filter(has_text='Restore').click()
    expect(page.locator('#second-path')).to_contain_text('Restore')
    page.locator('#swap').click()
    expect(page.locator('#path')).to_contain_text('Restore')
    page.locator('#split').click()
    page.locator('#return-folder').click()
    expect(page.locator('#recovery-controls .chosen-path')).to_contain_text('Restore')
    page.locator('#schedule-box summary').click()
    page.locator('#recovery-schedule').fill('2031-02-01T10:00')
    page.locator('#recovery-schedule').fill('')
    page.locator('#recovery-name').fill('Case')
    page.locator('#recover-start').click()
    def saved():
        return list((output/'Restore'/'Case').rglob('*OST.TXT'))
    path=until(saved,bool,20)[0]
    assert path.read_bytes()==b'Deleted but still recoverable on fixture-a\n'
    assert (output/'Destination.img').read_bytes()==data
    print('PASS archive folder choice, schedule edit and metadata export',method,flush=True)


def native_buttons(page, app, output, method):
    data = raw_fixture.whole_disk('fixture-b')
    broken = bytes(512)+data[512:]
    key=register(app,output,'Lost',broken)
    open_image(page,key)
    submit(page,'find-partition','/discover')
    expect(page.locator('#recovery-controls')).to_be_visible(timeout=30000)
    page.locator("#recovery-entries").get_by_role("button",name="DOCS").click()
    expect(page.locator('#recovery-entries')).to_contain_text('HELLO.TXT',timeout=20000)
    assert (output/'Lost.img').read_bytes()==broken
    print('PASS missing FAT16 volume, contents, unchanged image',method,flush=True)
    for name in ('whole','free'):
        key=register(app,output,name,data)
        open_image(page,key)
        if name=='whole':
            real = recovery_scan.photo_windows
            entered,release=threading.Event(),threading.Event()
            def gate(*args,**kwargs):
                entered.set()
                assert release.wait(50)
                return real(*args,**kwargs)
            with patch.object(recovery_scan,'photo_windows',gate):
                try:
                    submit(page,'photorec-whole','/search/start-native-whole')
                    assert entered.wait(10)
                    submit(page,'scan-switch','/search/pause')
                finally:
                    release.set()
                expect(page.locator('#scan-switch')).to_have_text('Restart search',timeout=30000)
            submit(page,'scan-switch','/search/start-native-whole')
        else:
            submit(page,'photorec-free','/search/start-native-free')
        expect(page.locator('#scan-state')).to_contain_text('PhotoRec candidate search complete',timeout=75000)
        results=submit(page,'signature-search','/search/status')
        assert results['native_mode']==name and any(x['bytes']==len(raw_fixture.png()) for x in results['entries'])
        assert (output/(name+'.img')).read_bytes()==data
        print('PASS PhotoRec',name,method,flush=True)


def ext4_buttons(page,app,output,method):
    # Image produced by the lab with debugfs from the fixed text below.
    import hashlib
    text=b'This document belongs to a generated test fixture only.\n'
    data=Path(os.environ['R5_EXT4_FIXTURE']).read_bytes()
    key=register(app,output,'Linux',data)
    open_image(page,key)
    page.locator('#unearth-options summary').click()
    page.locator('#unearth-references').fill('deleted.txt:'+str(len(text))+':'+hashlib.sha256(text).hexdigest())
    page.locator('#unearth-inspection').check()
    submit(page,'unearth-search','/search/start-unearth')
    expect(page.locator('#scan-state')).to_have_text('Unearth candidate search complete',timeout=75000)
    records=submit(page,'signature-search','/search/status')
    assert records['unearth_reference_count']==1 and records['unearth_inspection']
    assert len(records['entries'])==1, str(records)[:600]
    page.locator('#select-shown').click()
    page.locator('#recovery-name').fill('LinuxRecovered')
    page.locator('#recover-start').click()
    def saved():
        return [p for p in (output/'LinuxRecovered').rglob('*') if p.is_file() and not p.name.startswith(".xel-")]
    paths=until(saved,bool,60)
    assert any(p.read_bytes()==text for p in paths), paths
    assert (output/'Linux.img').read_bytes()==data
    print('PASS ext4 options, named deleted candidate, exact recovery bytes',method,flush=True)


def library(page,app,output,method):
    data=raw_fixture.whole_disk('fixture-b')
    (output/'sample.img').write_bytes(data)
    page.goto(ORIGIN+'/archive#library-panel')
    page.locator('#register-box summary').click()
    page.locator('#register-file').fill('sample.img')
    page.locator('#register-sector').select_option('4096')
    page.locator('#register-sector').select_option('512')
    page.locator('#register-label').fill('Legacy')
    page.locator('#register-tags').fill('old, second')
    key=submit(page,'register-image','/register-job',202)['image']
    until(lambda:app.state.archives.image(1,key)['status'],lambda s:s=='registered')
    page.goto(ORIGIN+'/archive#library-panel')
    listing=page.locator('#image-library')
    page.locator('#library-query').fill('absent')
    page.locator('#library-search').click()
    expect(listing).to_contain_text('No matches')
    page.locator('#library-query').fill('second')
    page.locator('#library-refresh').click()
    expect(listing).to_contain_text('Legacy')
    page.locator('#saved-only').check()
    expect(listing).to_contain_text('No saved searches match')
    page.locator('#saved-only').uncheck()
    listing.locator('button').click()
    expect(page.locator('#image-title')).to_contain_text('Legacy')
    page.locator('#recovery-theme').click()
    expect(page.locator('html')).to_have_attribute('data-theme','dark')
    expect(page.locator('#recovery-theme')).to_have_text('Light mode',timeout=2000)
    expect(page.locator('#recovery-theme')).to_have_attribute('aria-pressed','true')
    page.reload()
    expect(page.locator('#recovery-theme')).to_have_text('Light mode')
    page.locator('#rail .mode').click()
    expect(page.locator('html')).to_have_attribute('data-theme','light')
    expect(page.locator('#recovery-theme')).to_have_text('Dark mode')
    expect(page.locator('#recovery-theme')).to_have_attribute('aria-pressed','false')
    page.locator('#image-close').click()
    expect(listing).to_be_visible()
    listing.locator('button').click()
    page.locator('#open-explorer').click()
    expect(page.locator('#files')).to_contain_text('DOCS',timeout=30000)
    assert page.url.endswith('#browser')
    open_image(page,key)
    page.locator('#open-recovery').click()
    expect(page.locator('#rs-source')).to_have_value(key,timeout=20000)
    assert page.url.endswith('#recovery')
    print('PASS registration, tag search, refresh, saved filter, theme and shortcuts',method,flush=True)
    open_image(page,key)
    page.locator('#image-inspect').click()
    expect(page.locator('#recovery-controls')).to_be_visible(timeout=20000)
    page.locator('#recovery-mode').select_option('deep')
    for field in ('free-only','sig-png','sig-pdf'):
        page.locator('#'+field).uncheck()
    expect(page.locator('#recover-start')).to_be_disabled()
    page.locator('#sig-png').check()
    page.locator('#free-only').check()
    page.locator('#recovery-name').fill('Deep')
    page.locator('#recover-start').click()
    def saved():
        return [p for p in (output/'Deep').rglob('*') if p.is_file() and not p.name.startswith(".xel-")]
    paths=until(saved,bool,25)
    assert any(p.read_bytes()==raw_fixture.png() for p in paths), paths
    assert (output/'sample.img').read_bytes()==data
    print('PASS retained fixture signature controls and PNG export',method,flush=True)


def exercise(browser, method, tests):
    settings={'XEL_MANAGED_USB':'1'}
    if method=='Combined':
        settings['XEL_COMBINED']='[4,4]'
    with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ,settings),
          patch.object(usb.c_authority,'admin_status',return_value=dict(
              state='docker-hotplug' if method!='C' else 'disposable-qualification',sources=[])),
          patch.object(usb,'inventory',return_value=[])):
        app=prepare(Path(work),'C' if method=='C' else 'D+')
        output=Path(work)/'output'
        with client(app) as c:
            page=browser.new_page(viewport=dict(width=1440,height=900))
            page.set_default_timeout(12000)
            errors=[]
            page.on('pageerror',lambda e: errors.append(str(e)))
            def serve(route):
                req=route.request
                r=c.request(req.method,req.url,content=req.post_data_buffer,
                            headers={'content-type':'application/json'} if req.post_data else {})
                headers={k:v for k,v in r.headers.items() if k not in ('content-encoding','content-length','transfer-encoding')}
                if r.status_code>=400:
                    print(req.url,r.status_code,r.text[:175],flush=True)
                route.fulfill(status=r.status_code,headers=headers,body=r.content)
            page.route(ORIGIN+'/**',serve)
            try:
                for test in tests:
                    test(page,app,output,method)
                assert not errors,errors
            except Exception:
                print(page.locator('body').inner_text()[-650:],errors,flush=True)
                raise
            finally:
                page.unroute_all(behavior='wait')
                page.close()


def main():
    suites = [checkpoint, signature, destination, library]
    if os.getenv('R5_NATIVE_BUTTONS')=='1':
        suites.append(native_buttons)
    if os.getenv('R5_EXT4_FIXTURE'):
        suites.append(ext4_buttons)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,suites)
        browser.close()


if __name__=='__main__':
    main()
