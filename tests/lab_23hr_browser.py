"""Browser journey with generated ISO media and simulated USB transport.
Use PYTHONPATH=. python tests/lab_23hr_browser.py <screenshot directory>.
Append --r3-only to run just the image, stop and shared history checks.
Needs Chromium, the HTTPS browser test dependencies, GNU ddrescue, the
packaged rescue adapter and xel-fs-reader. Never enumerate host devices.
"""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import hashlib, hmac, json, os, socket, subprocess, sys, tempfile, time, threading
import uvicorn
from playwright.sync_api import sync_playwright, expect, Error as PlaywrightError
from test_hybrid_iso import hybrid_iso, usb, QualificationReader, create_app, auth, PAYLOAD
from xel_importer import managed_rescue

def exercise(method, work, gallery, stack):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    origin = f'https://127.0.0.1:{port}'
    data = hybrid_iso()
    if '--chain' in sys.argv:
        from xel_importer.raw_fixture import whole_disk
        data = whole_disk('fixture-a')
    elif '--r3-only' in sys.argv:
        data += b''.join(bytes([n])*1024**2 for n in range(1,5))
    item = dict(connection='a' * 32, eligible=True, read_only=True, model='Hybrid ISO', sector=512, bytes=len(data), port='4', observation='e' * 64, medium='one')
    devices = [item]
    # The small ISO copy can finish between two UI refreshes. Hold the
    # actual worker at a progress update, without fabricating any counts.
    written, proceed = threading.Event(), threading.Event()
    hold_image, lost_receipt = threading.Event(), threading.Event()
    meter = usb.meter

    def observe(row, stage, count, total):
        meter(row, stage, count, total)
        if stage == 'Creating disk image' and total==5*1024**2 and count<2*1024**2:
            return
        if count and (row.get("action") == "copy" or hold_image.is_set()) and not written.is_set():
            written.set()
            if not proceed.wait(90):
                raise TimeoutError("Live transfer was never observed")

    stack.enter_context(patch.object(usb, "meter", observe))

    def channel(item, active):
        stream = object.__new__(QualificationReader)
        stream.record = SimpleNamespace(size=len(data), sector=512)
        if not devices:
            raise AssertionError('Image browser requested a disconnected source')
        stream.read = lambda start, n: data[start:start + n]
        stream.check = lambda: None
        stream.close = lambda: not lost_receipt.is_set()
        return stream
    stack.enter_context(patch.object(usb, 'channel', channel))

    def status():
        return dict(state='docker-hotplug' if method == 'D+' else 'disposable-qualification', sources=devices)
    stack.enter_context(patch.object(usb.c_authority, 'admin_status', status))
    output = work / method
    output.mkdir()
    trial = work / ('Trial-' + method)
    trial.mkdir()
    st = output.stat()
    if method == 'Combined':
        stack.enter_context(patch.dict(os.environ,XEL_COMBINED='[4,4]'))
        item['provider'] = 'C'
        stack.enter_context(patch.object(usb, 'combined_status', side_effect=lambda: dict(
            sources=devices,providers={'C':'ready','D+':'ready'},enabled=True,errors=[])))
    app = create_app(work / ('state' + method), 'D+' if method=='Combined' else method, origin)
    with app.state.db.connect() as c:
        c.execute("INSERT INTO users VALUES (1,'xel',?)", (auth.password_hash('local-test-only'),))
        c.execute("INSERT INTO user_roles VALUES (1,'admin')")
        c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)", (str(output), st.st_dev, st.st_ino))
        c.execute("INSERT INTO root_grants VALUES(1,'archive')")
        st2 = trial.stat()
        c.execute("INSERT INTO roots VALUES('trial','Trial',?,'demo',NULL,?,?)", (str(trial), st2.st_dev, st2.st_ino))
        c.execute("INSERT INTO root_grants VALUES(1,'trial')")
        c.execute('UPDATE import_settings SET min_free_bytes=0 WHERE id=1')
    config = uvicorn.Config(app, host='127.0.0.1', port=port, ssl_keyfile=str(work / 'test.key'), ssl_certfile=str(work / 'test.crt'), log_level='error')
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError('HTTPS test server stopped')
        time.sleep(0.1)
    # Runtime bindings only. These are independent temporary directories, not
    # claims about SMB grants or on-host provisioning (tested separately).
    stack.enter_context(patch.dict(os.environ, XEL_LOCATION='/mnt/apps-pool/Xel', XEL_EXTRA='[]'))
    key = (work/'test.key').read_bytes()

    def publish(pools, **extra):
        # Exercise the real metadata endpoint using only the ephemeral TLS key.
        body = json.dumps(dict(pools=pools, time=int(time.time()), message='', **extra)).encode()
        headers = {'Origin':origin, 'Content-Type':'application/json', 'X-Xel-Request':'1',
                   'X-Xel-Inventory':hmac.digest(key,body,'sha256').hex()}
        read_bytes = Path.read_bytes
        def read_key(path):
            return key if path == Path('/tls/server.key') else read_bytes(path)
        with patch.object(Path,'read_bytes',read_key):
            reply = page.request.post(origin+'/api/storage-sync', data=body, headers=headers)
        assert reply.ok, reply.text()
        return reply.json()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        page = browser.new_page(ignore_https_errors=True, viewport=dict(width=1440, height=900))
        page.set_default_timeout(50000)
        errors = []
        page.on('pageerror', lambda e: errors.append(e))
        page.on('dialog', lambda d: d.accept())
        def snap(label):
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), label
            page.screenshot(path=gallery / (method + '-' + label + '.png'), animations='disabled')

        def go(view):
            if view in ('limits','devices','diagnostics','guide','destination'):
                go('preferences')
                sub='folders' if view=='destination' else view
                page.locator(f'#settings-menu a[href="#preferences/{sub}"]').click()
                expect(page.locator('[data-view="preferences"]')).to_be_visible()
                return
            if view in ('import','imaging'):
                expect(page.locator(f'#rail a[href="#{view}"]')).to_have_count(0)
                page.evaluate('v=>location.hash=v',view)
                page.wait_for_url('**/#drives')
                return
            if page.locator('#menu').is_visible():
                page.locator('#menu').click()
            page.locator(f'#rail a[href="#{view}"]').click()
            page.locator(f'[data-view="{view}"]').wait_for()
            expect(page.locator('[data-view]:visible')).to_have_count(1)

        def usb_jobs():
            return page.evaluate('fetch("/api/usb").then(r=>r.json()).then(data=>data.jobs)')

        def image_and_history():
            nonlocal browser,page
            # Use real form submission, including the browser's own validation.
            dest = trial / 'sega tries'
            dest.mkdir()
            devices[:] = [item]
            page.goto(origin + '/#drives')
            cards = page.locator('#transfers article')
            jobs = page.locator('[data-view="jobs"]')
            field = page.locator('#copy-folder')

            def open_image(folder):
                page.locator('#drives').get_by_role('button', name='Create disk image', exact=True).click()
                page.locator('#copy-pool').select_option('trial')
                page.locator('#copy-folders').get_by_text(dest.name, exact=True).click()
                expect(page.locator('#copy-path')).to_have_text('/mnt/Trial/Xel/sega tries')
                page.locator('#engines input[value="xel"]').check()
                field.fill(folder)

            if '--chain' in sys.argv:
                original=app.state.archives.prepare_recovery
                if '--retry-chain' in sys.argv:
                    def fault(*args,**kwargs):
                        raise OSError('Temporary recovery startup failure')
                    stack.enter_context(patch.object(app.state.archives,'prepare_recovery',side_effect=fault))
                page.locator('#drives').get_by_role('button',name='Image first, then recover',exact=True).click()
                page.locator('#copy-pool').select_option('trial')
                page.locator('#copy-folders').get_by_text(dest.name,exact=True).click()
                field.fill('Capture')
                if '--offline-chain' in sys.argv:
                    hold_image.set()
                page.locator('#copy-start').click()
                if '--offline-chain' in sys.argv:
                    assert written.wait(30)
                    browser.close()
                    assert not browser.is_connected()
                    assert not (dest/'Capture'/'disk.img').exists()
                    proceed.set()
                    limit=time.monotonic()+120
                    while not list((dest/'Capture-recovered').rglob('*.TXT')):
                        assert time.monotonic()<limit,app.state.usb.history
                        time.sleep(.1)
                    assert (dest/'Capture'/'disk.img').read_bytes()==data
                    assert next((dest/'Capture-recovered').rglob('*.TXT')).read_bytes()==b'Deleted but still recoverable on fixture-a\n'
                    browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
                    page=browser.new_page(ignore_https_errors=True)
                    page.goto(origin)
                    expect(page.locator('#overview')).to_contain_text('Jobs on TrueNAS')
                    print('PASS image and chained export before new browser',method,flush=True)
                if '--retry-chain' in sys.argv:
                    retry=page.get_by_role('button',name='Retry recovery from saved image',exact=True)
                    expect(retry).to_be_visible(timeout=50000)
                    assert (dest/'Capture'/'disk.img').read_bytes()==data
                    published=(dest/'Capture'/'disk.img').stat()
                    app.state.archives.prepare_recovery=original
                    retry.click()
                    expect(retry).to_have_count(0)
                    assert (dest/'Capture'/'disk.img').stat().st_mtime_ns==published.st_mtime_ns
                limit = time.monotonic() + 55
                while True:
                    rows = page.request.get(origin + '/api/jobs').json()
                    found = [j for j in rows if j['operation']=='recovery']
                    if found and found[0]['state'] in ('completed','failed','interrupted','cancelled','partial'):
                        break
                    assert time.monotonic() < limit, str(rows)[:500]
                    time.sleep(.2)
                assert len(found)==1 and found[0]['state']=='completed',str(found)[:600]
                assert (dest/'Capture'/'disk.img').read_bytes()==data
                files=[p for p in (dest/'Capture-recovered').rglob('*') if p.is_file()]
                assert any(f.read_bytes()==b'Deleted but still recoverable on fixture-a\n' for f in files), files
                print('PASS image first and recovery',method,[f.name for f in files][:8],flush=True)
                return

            if '--revoke' in sys.argv:
                open_image('Revoke')
                hold_image.set()
                written.clear()
                proceed.clear()
                try:
                    page.locator('#copy-start').click()
                    assert written.wait(30)
                    go('drives')
                    with page.expect_response(lambda r:r.url.endswith('/api/usb') and
                                              r.request.method=='POST' and r.request.post_data_json['action']=='revoke') as result:
                        page.locator('#drives').get_by_role('button',name='Revoke access').click()
                    assert result.value.ok
                finally:
                    hold_image.clear()
                    proceed.set()
                go('jobs')
                revoked=cards.filter(has_text='/sega tries/Revoke')
                expect(revoked).to_contain_text('Stopped',timeout=30000)
                expect(revoked.get_by_role('button',name='Resume')).to_have_count(0)
                assert not (dest/'Revoke'/'disk.img').exists()
                assert usb_jobs()[0]['revoked']
                print('PASS active revocation, no publication and no automatic restart',method,flush=True)
                return
            if '--queue' in sys.argv:
                # A held preview fills the single available transfer slot.
                # Exercise the actual queue, with no fabricated progress.
                with app.state.db.connect() as c:
                    c.execute('UPDATE performance SET slots=1 WHERE id=1')
                with app.state.jobs.large_preview('fixture'):
                    open_image('Queue')
                    page.locator('#copy-start').click()
                    queued=cards.filter(has_text='/sega tries/Queue')
                    expect(queued).to_be_visible(timeout=30000)
                    go("home")
                    page.get_by_role("button", name="View transfer", exact=True).first.click()
                    expect(queued).to_be_visible(timeout=30000)
                    assert len(usb_jobs()) == 1
                    queued.get_by_role('button',name='Move first').click()
                    with app.state.usb.lock:
                        assert list(app.state.usb.waiting.values())[0][0]==-1
                    queued.get_by_role('button',name='Pause').click()
                    expect(queued).to_contain_text('Paused',timeout=20000)
                    assert not (dest/'Queue'/'disk.img').exists()
                queued.get_by_role('button',name='Resume').click()
                expect(queued).to_contain_text('Verified. Ready to browse.',timeout=40000)
                assert (dest/'Queue'/'disk.img').read_bytes()==data
                queued.locator('.stage-times summary').click()
                expect(queued).to_contain_text('Reading back the output')
                print('PASS queued Move first, Pause, Resume, timings and exact output',method,flush=True)
                return
            open_image('')
            expect(page.locator('#final-path')).to_contain_text('/mnt/Trial/Xel/sega tries/disk.img')
            snap('blank-image-folder')
            page.locator('#copy-start').click()
            assert not field.evaluate('n => n.validity.valueMissing'), field.evaluate('n => n.validationMessage')
            expect(page.locator('#copy-dialog')).not_to_be_visible()
            expect(page.locator('#copy-folder-label')).to_contain_text('New image folder (optional)')
            image = cards.filter(has_text='/mnt/Trial/Xel/sega tries/disk.img')
            browse = image.get_by_role('link', name='Browse saved image')
            browse.wait_for()
            assert (dest / 'disk.img').read_bytes() == data
            assert (dest / 'disk.map').is_file()
            devices.clear()
            browse.click()
            page.locator('#files').get_by_text('DOCS', exact=True).click()
            expect(page.locator('#files')).to_contain_text('HELLO.TXT')
            assert page.url.endswith('#browser')
            go('jobs')
            image.get_by_role('link', name='Image details').click()
            page.locator('#image-inspect:enabled').click()
            page.locator('#result-groups button').filter(has_text='DOCS').first.click()
            page.locator('#recovery-entries').get_by_text('HELLO.TXT', exact=False).first.wait_for()
            page.locator('#select-shown').click()
            page.locator('#recovery-name').fill('FromTrial')
            with page.expect_response(lambda r: r.url.endswith('/recover') and r.request.method == 'POST') as recovery:
                page.locator('#recover-start').click()
            assert recovery.value.ok, recovery.value.text()
            recovery_id = recovery.value.json()['job']
            page.locator(f'#jobs li[data-job-id="{recovery_id}"][data-state="completed"]').wait_for(timeout=60000)
            assert next((output / 'FromTrial').rglob('HELLO.TXT')).read_bytes() == PAYLOAD
            print('PASS: R3-20 blank folder, exact nested Trial image and disconnected browsing', flush=True)

            devices.append(item)
            page.goto(origin + '/#drives')
            for name, state in [('Confirmed', 'Stopped, drive released'),
                                ('Unconfirmed', 'Stopped, checking drive release')]:
                open_image(name)
                written.clear()
                proceed.clear()
                hold_image.set()
                if name == 'Unconfirmed':
                    lost_receipt.set()
                stopped = cards.filter(has_text=f'/sega tries/{name}/disk.img')
                try:
                    page.locator('#copy-start').click()
                    assert written.wait(30), 'Image worker did not report progress'
                    expect(stopped).to_be_visible()
                    expect(stopped.get_by_text('Remove from history', exact=True)).to_have_count(0)
                    with page.expect_response(lambda r: r.url.endswith('/api/usb') and
                                              r.request.method == 'POST' and
                                              r.request.post_data_json.get('action') == 'stop') as stop:
                        stopped.get_by_role('button', name='Stop', exact=True).click()
                    assert stop.value.ok, stop.value.text()
                    expect(stopped).to_contain_text('Stopping')
                finally:
                    proceed.set()
                    hold_image.clear()
                expect(stopped).to_contain_text(state, timeout=10000)
                for stale in ('Creating disk image', 'Verifying image', ' remaining'):
                    expect(stopped).not_to_contain_text(stale)
                assert any(f.stat().st_size for f in (dest / name).glob('*.partial'))
                snap('stopped-' + name.lower())
                if name == 'Confirmed':
                    go('drives')
            print('PASS: R3-21 stopped image, confirmed and unconfirmed release, retained partials', flush=True)

            # Compare both USB and archive cards, including rows outside a filter.
            archive = page.locator(f'#transfers article[data-job="{recovery_id}"]')
            archive.wait_for()
            before = cards.count()
            keep = {f:f.read_bytes() for root in (output, trial) for f in root.rglob('*') if f.is_file()}
            undo = page.get_by_role('button', name='Undo', exact=True)
            stopped.get_by_role('button', name='Remove from history', exact=True).click()
            expect(stopped).to_have_count(0)
            expect(cards).to_have_count(before - 1)
            undo.click()
            expect(stopped).to_be_visible()
            expect(cards).to_have_count(before)
            image.get_by_role('checkbox').check()
            archive.get_by_role('checkbox').check()
            expect(page.locator('#entry-count')).to_contain_text('2 selected')
            jobs.get_by_role('button', name='Remove selected').click()
            expect(cards).to_have_count(before - 2)
            expect(image).to_have_count(0)
            expect(archive).to_have_count(0)
            undo.click()
            expect(cards).to_have_count(before)
            expect(archive).to_be_visible()
            page.locator('#filters').get_by_text('Scheduled', exact=True).click()
            expect(cards).to_have_count(0)
            expect(page.locator('#entry-count')).to_contain_text(f'{before} removable')
            jobs.get_by_role('button', name='Clear all history').click()
            expect(page.locator('#history-result')).to_contain_text(f'{before} removed')
            page.locator('#filters').get_by_text('All', exact=True).click()
            expect(cards).to_have_count(0)
            snap('history-cleared')
            other = browser.new_page(ignore_https_errors=True)
            try:
                other.goto(origin + '/#jobs')
                expect(other.locator('[data-view="jobs"]')).to_be_visible(timeout=30000)
                expect(other.locator('#entry-count')).to_contain_text('0 removable')
                expect(other.locator('#transfers article')).to_have_count(0)
                expect(other.locator('#summary')).to_contain_text('Hybrid ISO')
                expect(other.locator('#seen')).to_contain_text('Hybrid ISO')
                other.locator('#rail a[href="#drives"]').click()
                expect(other.locator('[data-view="drives"]')).to_contain_text('Check drive release')
                report = other.request.get(origin + '/api/archive-jobs/' + recovery_id)
                assert report.ok and report.json()['state'] == 'completed'
                for path, content in keep.items():
                    assert path.read_bytes() == content, path
                undo.click()
                expect(cards).to_have_count(before)
                other.goto(origin + '/#jobs')
                expect(other.locator('#transfers article')).to_have_count(before, timeout=10000)
            finally:
                other.close()
            print('PASS: R3-19 individual, selected and filtered clear all, undo, shared state and files', flush=True)
            lost_receipt.clear()
            restored=cards.filter(has_text='/sega tries/Confirmed/disk.img')
            old=next((dest/'Confirmed').glob('*.partial')).stat()
            written.clear()
            proceed.clear()
            hold_image.set()
            try:
                restored.get_by_role('button',name='Resume',exact=True).click()
                assert written.wait(30)
                expect(restored).to_contain_text('Checking saved image bytes')
                if old.st_size < len(data):
                    saved = restored.get_by_role('progressbar',name='Saved image data')
                    expect(saved).to_have_attribute('value',str(old.st_size))
                    expect(saved).to_have_attribute('max',str(len(data)))
                    expect(restored).to_contain_text(f'{100*old.st_size/len(data):.1f}%')
                restored.evaluate("el=>el.scrollIntoView({block:'center'})")
                snap('checking-saved')
            finally:
                hold_image.clear()
                proceed.set()
            expect(restored).to_contain_text('Verified. Ready to browse.',timeout=40000)
            final=dest/'Confirmed'/'disk.img'
            assert final.stat().st_ino==old.st_ino and final.read_bytes()==data
            print('PASS: R4 resumed stopped image in place and verified original bytes',flush=True)

        try:
            if '--pool-toggle' in sys.argv:
                os.environ['XEL_EXTRA']=json.dumps([dict(id='trial',location='/mnt/Trial/Xel')])
                page.goto(origin+'/#preferences/pools')
                pools=page.locator('#pools')
                for target, label in [('trial','/mnt/Trial/Xel'),('archive','/mnt/apps-pool/Xel')]:
                    line=pools.locator('.line').filter(has_text=label)
                    line.get_by_role('button',name='Use for new transfers').click(timeout=30000)
                    expect(line.get_by_text('Selected',exact=True)).to_be_visible(timeout=20000)
                    expect(page.locator('#path')).to_contain_text(label,timeout=20000)
                    assert page.evaluate('localStorage.getItem("xel-root")')==target
                    page.reload()
                    expect(line.get_by_text('Selected',exact=True)).to_be_visible(timeout=20000)
                    expect(page.locator('#path')).to_contain_text(label,timeout=20000)
                    assert not usb_jobs()
                print('PASS both pool defaults persisted without starting a transfer',method,flush=True)
                return
            if '--r3-only' in sys.argv:
                os.environ['XEL_EXTRA']=json.dumps([dict(id='trial',location='/mnt/Trial/Xel')])
                image_and_history()
                return
            page.goto(origin)
            expect(page.locator('#method')).to_contain_text(method)
            expect(page.locator('#overview')).to_contain_text('/mnt/apps-pool/Xel')
            expect(page.locator('[data-view="home"]')).to_be_visible()
            page.locator('#serverbar strong').click()
            snap('dashboard')
            for view in ('browser','devices','reports','limits','diagnostics','guide','import','imaging','recovery','jobs'):
                go(view)
                if view == 'browser':
                    page.locator('#browser').wait_for()
                    for unrelated in ('#drives','#transfers','#preferences','#limits'):
                        assert not page.locator(unrelated).is_visible(), unrelated
                    assert 'Hybrid ISO' in page.locator('#browser').inner_text()
                snap(view)
            pools = [dict(name='apps-pool',location='/mnt/apps-pool/Xel',status='ONLINE'),
                     dict(name='Trial',location='/mnt/Trial/Xel',status='ONLINE')]
            assert not publish(pools)
            go('preferences')
            reconnect = page.locator('#inventory button').filter(has_text='Reconnect Trial')
            reconnect.wait_for()
            expect(page.locator('#destinations option[value="trial"]')).to_have_count(0)
            pools.append(dict(name='Studio',location='',status='ONLINE'))
            assert not publish(pools)
            expect(page.locator('#inventory')).to_contain_text('Studio',timeout=15000)
            snap('reconnect')
            assert not publish(pools), 'Automatic discovery must not provision any pool'
            if '--provision' in sys.argv:
                with page.expect_response(lambda r:r.url.endswith('/api/storage-pools') and r.request.method=='POST') as sent:
                    page.locator('#inventory').get_by_role('button',name='Set up Studio').click()
                assert sent.value.ok
                requested = publish(pools)
                assert requested['pool']=='Studio'
                assert not publish(pools,finished=requested['id'])
                assert not usb_jobs()
                expect(page.locator('[data-view="preferences"]')).to_be_visible()
                print('PASS explicit setup targets only Studio, independent of automatic discovery',method,flush=True)
                return
            with page.expect_response(lambda r:r.url.endswith('/api/storage-pools') and r.request.method=='POST') as connecting:
                reconnect.click()
            assert connecting.value.ok,connecting.value.text()
            intent = publish(pools)
            assert intent['pool'] == 'Trial'
            os.environ['XEL_EXTRA']=json.dumps([dict(id='trial',location='/mnt/Trial/Xel')])
            assert not publish(pools, finished=intent['id'])
            expect(page.locator('#pools')).to_contain_text('/mnt/Trial/Xel', timeout=15000)
            page.reload()
            expect(page.locator('#pools')).to_contain_text('/mnt/Trial/Xel')
            expect(page.locator('#choose-pool option[value="trial"]')).to_have_count(1)
            page.locator('#choose-pool').select_option('archive')
            page.locator('#new-destination').fill('Album')
            page.locator('#add-destination button').click()
            expect(page.locator('#path')).to_contain_text('Album')
            go('destination')
            expect(page.locator('#destinations')).to_have_value('archive')
            expect(page.locator('#destinations option[value="trial"]')).to_contain_text('Trial')
            snap('destination')
            go('preferences')
            snap('settings')
            go('drives')
            page.locator('.repairUSB:visible').first.click()
            page.locator('.repairUSB:visible').first.filter(has_text='Connected').wait_for()
            print('PASS: independent workspaces, new location and repair', flush=True)
            snap('drives')
            page.locator('#drives button').filter(has_text='Copy all files').first.click()
            expect(page.locator('#copy-dialog')).to_contain_text('Hybrid ISO')
            expect(page.locator('#final-path')).to_contain_text('/mnt/apps-pool/Xel/Album/')
            page.locator('#copy-up').click()
            page.locator('#copy-folders button').filter(has_text='Album').click()
            expect(page.locator('#copy-path')).to_contain_text('/mnt/apps-pool/Xel/Album')
            page.keyboard.press('Escape')
            assert not usb_jobs() and not list((output/'Album').iterdir())
            page.locator('#drives button').filter(has_text='Browse').first.click()
            page.locator('#files button').filter(has_text='DOCS').first.click()
            page.locator('#files').get_by_text('HELLO.TXT', exact=False).first.wait_for()
            snap('hybrid-drive')
            page.go_back()
            page.locator('#files button').filter(has_text='DOCS').first.wait_for()
            page.go_forward()
            page.locator('#files').get_by_text('HELLO.TXT', exact=False).first.wait_for()
            page.reload()
            page.locator('#files').get_by_text('HELLO.TXT', exact=False).first.wait_for()
            page.locator('#query').fill('HELLO')
            page.locator('#query').press('Enter')
            page.locator('#files').get_by_text('DOCS / HELLO', exact=False).first.wait_for()
            page.locator('#files').get_by_text('Preview', exact=True).first.click()
            page.locator('#files pre').wait_for()
            assert page.locator('#files pre').text_content().encode() == PAYLOAD
            page.get_by_text('Back to folder', exact=True).click()
            print('PASS: live search and preview', flush=True)
            picker = page.locator('#copy-dialog')
            check = page.locator('#files input[type=checkbox]').first
            check.focus()
            page.keyboard.press('Space')
            expect(check).to_be_checked()
            page.reload()
            expect(check).to_be_checked()
            expect(page.locator('#files')).to_contain_text('Copy selected (1)')
            page.locator('#files').get_by_text('Copy selected').first.click()
            picker.wait_for()
            expect(picker).to_contain_text('HELLO.TXT')
            expect(page.locator('#copy-source')).to_contain_text(str(len(PAYLOAD))+' B')
            page.locator('#copy-pool').select_option('trial')
            page.locator('#copy-folder').fill('NeverCreated')
            page.locator('#copy-cancel').click()
            expect(check).to_be_checked()
            assert not usb_jobs() and not list(trial.iterdir()) and not list((output/'Album').iterdir())
            go('jobs')
            page.locator('#filters').get_by_text('Scheduled',exact=True).click()
            page.reload()
            expect(page.locator('#filters [aria-pressed=true]')).to_have_text('Scheduled')
            go('browser')
            expect(check).to_be_checked()
            page.locator('#rail .mode').click()
            expect(page.locator('html')).to_have_attribute('data-theme','dark')
            page.set_viewport_size(dict(width=390, height=844))
            page.locator('#menu').click()
            expect(page.locator('#menu')).to_have_attribute('aria-expanded','true')
            page.keyboard.press('Escape')
            expect(page.locator('#menu')).to_be_focused()
            check.scroll_into_view_if_needed()
            snap('mobile-files')
            page.locator('#files').get_by_text('Copy selected').first.click()
            page.locator('#copy-pool').select_option('trial')
            page.locator('#copy-folder').fill('Album')
            snap('mobile-copy')
            expect(page.locator('#final-path')).to_contain_text('/mnt/Trial/Xel/Album')
            page.set_viewport_size(dict(width=1440, height=900))
            snap('copy')
            page.set_viewport_size(dict(width=390, height=844))
            expect(page.locator('#copy-start')).to_be_enabled()
            page.locator('#copy-start').focus()
            page.keyboard.press('Enter')
            try:
                assert written.wait(30), 'Copy worker did not report progress'
                current = page.locator('#transfers article').filter(has_text='HELLO.TXT')
                current.wait_for()
                expect(current).to_contain_text('/mnt/Trial/Xel')
                expect(current.locator('progress')).to_have_count(2)
                assert all(n == len(PAYLOAD) for n in current.locator('progress').evaluate_all('(bars)=>bars.map(b=>b.value)'))
                snap('mobile-transfer')
                page.set_viewport_size(dict(width=1024, height=768))
                snap('tablet')
                page.set_viewport_size(dict(width=1440, height=900))
                snap('copying')
                go('destination')
                expect(page.locator('#destinations')).to_have_value('archive')
                page.locator('#destinations').select_option('trial')
                expect(page.locator('#path')).to_contain_text('/mnt/Trial/Xel')
                page.locator('#destinations').select_option('archive')
                expect(page.locator('#path')).to_contain_text('/mnt/apps-pool/Xel')
                go('jobs')
                expect(current).to_contain_text('/mnt/Trial/Xel')
            finally:
                proceed.set()
            page.locator('#transfers').get_by_text('Verified', exact=True).first.wait_for()
            expect(page.locator('#transfers')).to_contain_text('HELLO.TXT')
            expect(page.locator('#transfers')).to_contain_text('/mnt/Trial/Xel')
            job, = usb_jobs()
            assert job['source_path'].endswith('/DOCS/HELLO.TXT') and job['output_path']=='HELLO.TXT'
            assert job['folder']=='Album' and job['root']=='trial'
            assert (trial/'Album'/'HELLO.TXT').read_bytes() == PAYLOAD
            report = page.request.get(origin+'/api/usb/report/'+job['job']).json()
            assert report['path']==['HELLO.TXT'] and report['source'][-2:]==['DOCS','HELLO.TXT']
            assert report['sha256']==hashlib.sha256(PAYLOAD).hexdigest()
            assert not list((output/'Album').iterdir()) and not (trial/'NeverCreated').exists()
            expect(page.locator('#destinations')).to_have_value('archive')
            snap('verified')
            page.locator('#rail .mode').click()
            expect(page.locator('html')).to_have_attribute('data-theme','light')
            print('PASS: cancel, keyboard, phone layout, one selected copy to Trial and no fallback', flush=True)
            go('preferences')
            page.locator('#settings-menu a[href="#preferences/defaults"]').click()
            page.locator('#engine').select_option('ddrescue')
            go('drives')
            page.locator('#drives button').filter(has_text='Create disk image').first.click()
            picker.wait_for()
            expect(page.locator('#copy-pool')).to_have_value('archive')
            expect(page.locator('#engines input[value="ddrescue"]')).to_be_checked()
            snap('image-settings')
            page.locator('#copy-start').click()
            page.get_by_text('Browse saved image').first.wait_for()
            img = next(output.rglob('disk.img'))
            assert img.read_bytes() == data and (img.parent/'disk.map').exists()
            devices.clear()
            page.goto(origin + '/archive#library-panel')
            page.locator('#image-library button').first.wait_for()
            page.locator('#serverbar strong').click()
            snap('library')
            page.locator('#image-library button').first.click()
            page.locator('#image-inspect:enabled').click()
            page.locator('#recovery-controls').wait_for()
            page.set_viewport_size(dict(width=390, height=844))
            page.locator('#result-groups button').filter(has_text='DOCS').first.click()
            entry = page.locator('#recovery-entries').get_by_text('HELLO.TXT',exact=False).first
            entry.wait_for()
            entry.scroll_into_view_if_needed()
            snap('mobile-image')
            page.set_viewport_size(dict(width=1440, height=900))
            page.locator('#select-shown').click()
            expect(page.locator('#review-choice')).to_contain_text('(1)')
            page.go_back()
            expect(page.locator('#result-title')).not_to_contain_text('DOCS')
            page.go_forward()
            expect(page.locator('#result-title')).to_contain_text('DOCS')
            expect(page.locator('#review-choice')).to_contain_text('(1)')
            page.reload()
            page.locator("#recovery-controls").wait_for()
            expect(page.locator('#result-title')).to_contain_text('DOCS')
            expect(page.locator('#review-choice')).to_contain_text('(1)')
            print('PASS: Back, Forward and reload restored saved image folder and selection',flush=True)
            page.locator('#preview-file').click()
            page.locator('#preview-text').wait_for()
            assert PAYLOAD.strip().decode() in page.locator('#preview-text').text_content()
            snap('hybrid-image')
            print('PASS: disconnected image preview', flush=True)
            page.locator('#recovery-name').fill('Independent')
            page.locator('#recover-start').click()
            page.locator('#jobs li[data-state="completed"]').first.wait_for(timeout=60000)
            jobs = page.evaluate('fetch("/api/jobs").then(r=>r.json())')
            assert any(row["operation"] == "recovery" and row["state"] == "completed" for row in jobs), jobs
            assert next((output / 'Independent').rglob('HELLO.TXT')).read_bytes() == PAYLOAD
            print('PASS: selected directory entry, GNU image, disconnected browsing', flush=True)
            # Unlisting and deletion are exercised on this generated file only.
            sibling = img.parent/'recovered'
            sibling.mkdir()
            (sibling/'keep.txt').write_bytes(PAYLOAD)
            keep = {f:f.read_bytes() for root in (output,trial) for f in root.rglob('*') if f.is_file() and f != img}
            page.goto(origin + '/archive#library-panel')
            page.locator('#image-library button').first.click()
            page.locator('#image-remove').click()
            expect(page.locator('#image-library button')).to_have_count(0)
            page.reload()
            page.locator('#removed-images summary').click()
            page.locator('#removed-list button').filter(has_text='Restore listing').first.click()
            page.locator('#image-library button').first.click()
            assert img.read_bytes() == data
            page.locator('#image-delete').click()
            page.locator('#confirm-image-delete').wait_for()
            expect(page.locator('#delete-path')).to_contain_text('/mnt/apps-pool/Xel/'+img.relative_to(output).as_posix())
            expect(page.locator('#delete-label')).to_contain_text('1.00 MiB')
            snap('delete-image-only')
            page.keyboard.press('Escape')
            assert img.read_bytes() == data
            page.locator('#image-delete').click()
            # Same inode, same length, changed content must survive.
            replacement=bytes([data[0]^1])+data[1:]
            img.write_bytes(replacement)
            page.locator('#confirm-image-delete').click()
            expect(page.locator('#delete-error')).to_contain_text('changed')
            assert img.read_bytes()==replacement
            img.write_bytes(data)
            page.locator('#confirm-image-delete').click()
            expect(page.locator('#image-library button')).to_have_count(0)
            assert not img.exists()
            for f,expected in keep.items():
                assert f.read_bytes()==expected, f
            print('PASS: remove, restore, cancel and delete image only, recovered bytes and map preserved', flush=True)
            image_and_history()
        except Exception:
            try:
                page.screenshot(path=gallery / (method + '-failure.png'), full_page=True)
                print(page.locator('body').inner_text()[-1600:], flush=True)
            except PlaywrightError as error:
                print('Browser diagnostics unavailable:', error, flush=True)
            raise
        finally:
            proceed.set()
            browser.close()
            server.should_exit = True
            thread.join(10)
            assert not errors, errors
if __name__ == '__main__':
    gallery = Path(sys.argv[1])
    gallery.mkdir(parents=True, exist_ok=True)
    if os.getenv('TEST_ADAPTER'):
        managed_rescue.ADAPTER = Path(os.environ['TEST_ADAPTER'])
    os.environ['XEL_MANAGED_USB'] = '1'
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1', '-subj', '/CN=localhost', '-keyout', str(work / 'test.key'), '-out', str(work / 'test.crt')], check=True, stderr=subprocess.PIPE)
        for method in os.environ.get('LAB_MODES','C,D+,Combined').split(','):
            print(method, flush=True)
            with ExitStack() as stack:
                exercise(method, work, gallery, stack)
