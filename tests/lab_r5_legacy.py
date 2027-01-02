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
    with page.expect_response(lambda r: endpoint in r.url and r.request.method=='POST',timeout=75000 if key=='find-partition' else 12000) as event:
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
        page.locator("#image-close").click()
        page.locator("#image-library button").filter(has_text="Retry").click()
        expect(page.locator("#image-detail-panel")).to_be_visible()
        page.locator('#image-properties summary').click()
        page.locator('#image-linked-jobs button').filter(has_text='recovery').click()
        receipt=page.locator('#recovery-receipt')
        expect(receipt).to_contain_text('Recovery complete')
        expect(receipt).to_contain_text(found[0].relative_to(output).parts[0])
        receipt.get_by_role('button',name='Open recovery folder').click()
        expect(page.locator('#path')).to_be_visible()
        expect(page.locator('#path')).to_contain_text(found[0].relative_to(output).parts[0])
        print('PASS related recovery report and open recovery folder',method,flush=True)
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
    page.locator('#image-close').click()
    page.locator('#saved-only').check()
    expect(page.locator('#image-library')).to_contain_text('Signature')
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
    page.locator('#unearth-search').click()
    def el(k):return page.locator('#rs-'+k)
    expect(el('source')).to_have_value(key,timeout=30000)
    expect(el('manual')).to_have_value('unearth')
    expect(el('inspection')).to_be_checked()
    expect(el('references')).to_have_value('deleted.txt:'+str(len(text))+':'+hashlib.sha256(text).hexdigest())
    with page.expect_response(lambda r:r.url.endswith('/api/recovery') and
                               r.request.post_data_json.get('action')=='scan') as outgoing:
        el('run').click()
    payload=outgoing.value.request.post_data_json
    assert outgoing.value.ok and len(payload['references'])==1 and payload['inspection'] is True
    expect(el('status')).to_contain_text('Search finished',timeout=90000)
    expect(el('methods')).to_contain_text('Unearth volume-01 · Finished')
    el('all').click()
    expect(el('selected')).to_contain_text('1 selected')
    el('folder').fill('LinuxRecovered')
    el('recover').click()
    expect(el('status')).to_contain_text('Recovery complete',timeout=30000)
    def saved():
        return [p for p in (output/'LinuxRecovered').rglob('*') if p.is_file() and not p.name.startswith(".xel-")]
    paths=until(saved,bool,60)
    assert any(p.read_bytes()==text for p in paths), paths
    assert (output/'Linux.img').read_bytes()==data
    print('PASS ext4 options, named deleted candidate, exact recovery bytes',method,flush=True)


def ext4_workspace(page,app,output,method):
    """Check reference-assisted recovery from the single-page workflow."""
    import hashlib
    text=b'This document belongs to a generated test fixture only.\n'
    data=Path(os.environ['R5_EXT4_FIXTURE']).read_bytes()
    key=register(app,output,'LinuxWorkspace',data)
    page.goto(ORIGIN+'/?recover='+key+'#recovery')
    def el(k):return page.locator('#rs-'+k)
    expect(el('source')).to_have_value(key,timeout=30000)
    open_image(page,key)
    page.locator('#image-delete').click()
    page.locator('#cancel-image-delete').click()
    expect(page.locator('#confirm-image-delete')).not_to_be_visible()
    assert (output/'LinuxWorkspace.img').read_bytes()==data
    page.goto(ORIGIN+'/?recover='+key+'#recovery')
    expect(el('source')).to_have_value(key,timeout=30000)
    el('tools').locator(':scope > summary').click()
    el('manual').select_option('unearth')
    reference='deleted.txt:'+str(len(text))+':'+hashlib.sha256(text).hexdigest()
    el('references').fill(reference)
    el('inspection').check()
    with page.expect_response(lambda r:r.url.endswith('/api/recovery') and
                               r.request.post_data_json.get('action')=='scan') as outgoing:
        el('run').click()
    payload=outgoing.value.request.post_data_json
    assert outgoing.value.ok and payload['references']==[reference] and payload['inspection'] is True
    expect(el('status')).to_contain_text('Search finished',timeout=90000)
    expect(el('methods')).to_contain_text('Unearth volume-01 · Finished')
    el('all').click()
    expect(el('selected')).to_contain_text('1 selected')
    el('folder').fill('Recreated')
    el('recover').click()
    expect(el('status')).to_contain_text('Recovery complete',timeout=30000)
    files=[f for f in (output/'Recreated').rglob('*') if f.is_file()]
    assert len(files)==1 and files[0].read_bytes()==text,files
    assert (output/'LinuxWorkspace.img').read_bytes()==data
    assert page.url.endswith('#recovery')
    print('PASS single page Unearth, references, inspection, export, original',method,flush=True)


def prior_import(page,app,output,method):
    # Generate a historical managed import. Reproduce the persisted handoff
    # state without asking the lab to reconnect an actual USB device.
    from xel_importer.auto_resume import waiting
    adapter=SyntheticAdapter(app.state.db)
    source=adapter.discover()[0]
    adapter.approve(source.id,1)
    with patch.object(app.state.imports,'adapter',adapter):
        j=app.state.imports.prepare(1,source.id,'archive',[],'Previous',None)
        app.state.jobs.submit(j,not_before=time.time()+3600)
        with app.state.db.connect() as db:
            db.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,?)",
                       (j,'reviewed-import','Historical import',time.time()))
        page.goto(ORIGIN+'/archive#history-panel')
        row=page.locator('#jobs [data-job-id="'+j+'"]')
        def press(name):
            with page.expect_response(lambda r:r.url.endswith('/'+j+'/action')) as event:
                row.get_by_role('button',name=name,exact=True).click()
            assert event.value.ok,event.value.text()
        press('Stop and keep files')
        with app.state.db.connect() as db:
            assert db.execute('SELECT state FROM jobs WHERE id=?',(j,)).fetchone()[0]=='interrupted'
            db.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,?)",
                       (j,'resume-ready','Simulated earlier disconnect',time.time()))
            assert waiting(db,j)
        page.reload()
        press('Stop automatic continuation')
        with app.state.db.connect() as db:
            assert not waiting(db,j)
        expect(row.get_by_role('button',name='Stop automatic continuation')).to_have_count(0)
        # Retained job, with a second page of synthetic skipped entries.
        import json
        with app.state.db.connect() as db:
            db.executemany("INSERT INTO import_entries(job_id,path,kind,bytes,status) VALUES(?,?,'file',0,'skipped')",
                           ((j,json.dumps([f'page-{i:04}.txt'])) for i in range(1025)))
        row.get_by_role('button',name='View report').click()
        expect(page.locator('#report-panel')).to_be_visible()
        entries=page.locator('#report-entries')
        expect(entries).to_contain_text('page-0000.txt',timeout=20000)
        entries.get_by_text('Next report page',exact=True).click()
        expect(entries).to_contain_text('page-1024.txt',timeout=20000)
        expect(entries).not_to_contain_text('page-0000.txt')
        entries.get_by_text('Previous report page',exact=True).click()
        expect(entries).to_contain_text('page-0000.txt',timeout=20000)
        expect(entries).not_to_contain_text('page-1024.txt')
        print('PASS retained report page 1, page 2 and back',method,flush=True)
        page.locator('#close-report').click()
        expect(page.locator('#history-panel')).to_be_visible()
        print('PASS historical managed import, stop, disable continuation, open and close report',method,flush=True)


def queue_over_https(browser,method,settings):
    # Chromium sends <a download> requests outside Playwright's page route.
    # Run the real ASGI app on loopback to inspect the downloaded bytes.
    import socket
    import subprocess
    import uvicorn
    with socket.socket() as sock, tempfile.TemporaryDirectory() as work:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
        origin=f'https://127.0.0.1:{port}'
        base=Path(work)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-subj','/CN=localhost','-keyout',str(base/'test.key'),'-out',str(base/'test.crt')],
                        check=True,stderr=subprocess.PIPE)
        with (patch.dict(os.environ,settings),patch('test_r5_recovery.ORIGIN',origin),
              patch.object(usb.c_authority,'admin_status',return_value=dict(
                  state='docker-hotplug' if method!='C' else 'disposable-qualification',sources=[])),
              patch.object(usb,'inventory',return_value=[])):
            app=prepare(base,'C' if method=='C' else 'D+')
            server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,
                    ssl_keyfile=str(base/'test.key'),ssl_certfile=str(base/'test.crt'),log_level='error'))
            thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
            thread.start()
            page=browser.new_page(ignore_https_errors=True)
            errors=[]
            page.on('pageerror',lambda e: errors.append(str(e)))
            try:
                until(lambda:server.started,bool,15)
                archive_queue(page,app,base/'output',method,origin)
                assert not errors,errors
            finally:
                page.close()
                server.should_exit=True
                thread.join(20)
                assert not thread.is_alive()


def archive_queue(page,app,output,method,origin):
    data=raw_fixture.whole_disk('fixture-a')
    key=register(app,output,'Queued',data)
    engine=app.state.archives
    ids=[]
    for name in ('Early','Late'):
        j=engine.prepare_recovery(1,key,'archive',[],name,'metadata')
        app.state.jobs.submit(j,not_before=time.time()+3600)
        ids.append(j)
    def order():
        with app.state.db.connect() as db:
            return [r[0] for r in db.execute("SELECT job_id FROM job_controls WHERE job_id IN (?,?) ORDER BY queue_order",ids)]
    page.goto(origin+'/archive#history-panel')
    def item(j):
        return page.locator('#jobs [data-job-id="'+j+'"]')
    def action(j,name):
        with page.expect_response(lambda r:r.url.endswith('/'+j+'/action')) as event:
            item(j).get_by_role('button',name=name,exact=True).click()
        assert event.value.ok,event.value.text()
    assert order()==ids
    action(ids[0],'Move last')
    assert order()==ids[::-1]
    action(ids[0],'Move first')
    assert order()==ids
    action(ids[0],'Pause')
    assert engine.report(1,ids[0])['state']=='interrupted'
    page.once('dialog',lambda dialog:dialog.dismiss())
    item(ids[1]).get_by_role('button',name='Cancel').click()
    assert engine.report(1,ids[1])['state']=='queued'
    page.once('dialog',lambda dialog:dialog.accept())
    action(ids[1],'Cancel')
    assert engine.report(1,ids[1])['state']=='cancelled'
    page.once('dialog',lambda dialog:dialog.accept('Restarted'))
    with page.expect_response(lambda r:r.url.endswith('/'+ids[0]+'/retry')) as event:
        item(ids[0]).get_by_role('button',name='Restart scan').click()
    assert event.value.ok,event.value.text()
    new=event.value.json()['job']
    report=until(lambda:engine.report(1,new),lambda r:r['state'] in ('completed','failed','interrupted'))
    assert report['state']=='completed',report['detail']
    assert next((output/'Restarted').rglob('*OST.TXT')).read_bytes()==b'Deleted but still recoverable on fixture-a\n'
    assert (output/'Queued.img').read_bytes()==data
    for fmt in ('JSON','CSV','TEXT'):
        with page.expect_download() as dl:
            item(new).get_by_role('link',name=fmt+' report').click()
        assert dl.value.path().stat().st_size>0
    print('PASS archive order, pause, cancel, restart, exact export and three report downloads',method,flush=True)


def outage(page,app,output,method):
    # Close the previous page's job poller before intercepting the initial load.
    page.goto('about:blank')
    page.route("**/api/jobs",lambda r:r.fulfill(status=503,json={"detail":"Temporary outage"}),times=1)
    page.goto(ORIGIN+'/archive#library-panel')
    expect(page.locator('#load-failed')).to_be_visible(timeout=12000)
    page.locator('#dismiss').click()
    expect(page.locator('#feedback')).to_be_hidden()
    page.locator('#try-again').click()
    expect(page.locator('#library-panel')).to_be_visible()
    expect(page.locator('#load-failed')).to_be_hidden()
    print('PASS temporary outage, dismiss and reload archive',method,flush=True)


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
    listing.locator('button').filter(has_text='Legacy').click()
    expect(page.locator('#image-title')).to_contain_text('Legacy')
    page.locator('#recovery-theme').click()
    expect(page.locator('html')).to_have_attribute('data-theme','dark')
    expect(page.locator('#recovery-theme')).to_have_text('Light mode',timeout=2000)
    expect(page.locator('#recovery-theme')).to_have_attribute('aria-pressed','true')
    page.reload()
    expect(page.locator('#rail .mode')).to_be_visible(timeout=30000)
    expect(page.locator('#recovery-theme')).to_have_text('Light mode')
    if os.getenv('R5_THEME_GALLERY'):
        expect(page.locator('#image-title')).to_contain_text('Legacy')
        page.screenshot(path=Path(os.environ['R5_THEME_GALLERY'])/(method.replace('+','')+'-library-dark.png'))
    page.locator('#rail .mode').click()
    expect(page.locator('html')).to_have_attribute('data-theme','light')
    expect(page.locator('#recovery-theme')).to_have_text('Dark mode')
    expect(page.locator('#recovery-theme')).to_have_attribute('aria-pressed','false')
    page.locator('#image-close').click()
    expect(listing).to_be_visible()
    listing.locator('button').filter(has_text='Legacy').click()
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
    if archive_queue in tests:
        queue_over_https(browser,method,settings)
        tests=[test for test in tests if test is not archive_queue]
        if not tests:
            return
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
    suites = [checkpoint, signature, destination, library, outage, archive_queue, prior_import]
    if os.getenv('R5_NATIVE_BUTTONS')=='1':
        suites.append(native_buttons)
    if os.getenv('R5_EXT4_FIXTURE'):
        suites.extend([ext4_buttons,ext4_workspace])
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,suites)
        browser.close()


if __name__=='__main__':
    main()
