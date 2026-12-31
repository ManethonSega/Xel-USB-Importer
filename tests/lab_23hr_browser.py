"""Browser journey with generated ISO media and simulated USB transport.
Use PYTHONPATH=. python tests/lab_23hr_browser.py <screenshot directory>.
Needs Chromium, the HTTPS browser test dependencies, GNU ddrescue, the
packaged rescue adapter and xel-fs-reader. Never enumerate host devices.
"""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import os, socket, subprocess, sys, tempfile, time, threading
import uvicorn
from playwright.sync_api import sync_playwright
from test_hybrid_iso import hybrid_iso, usb, QualificationReader, create_app, auth, PAYLOAD
from xel_importer import managed_rescue

def exercise(method, work, gallery, stack):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    origin = f'https://127.0.0.1:{port}'
    data = hybrid_iso()
    item = dict(connection='a' * 32, eligible=True, read_only=True, model='Hybrid ISO', sector=512, bytes=len(data), port='4', observation='e' * 64, medium='one')
    devices = [item]

    def channel(item, active):
        stream = object.__new__(QualificationReader)
        stream.record = SimpleNamespace(size=len(data), sector=512)
        if not devices:
            raise AssertionError('Image browser requested a disconnected source')
        stream.read = lambda start, n: data[start:start + n]
        stream.check = lambda: None
        stream.close = lambda: True
        return stream
    stack.enter_context(patch.object(usb, 'channel', channel))

    def status():
        return dict(state='docker-hotplug' if method == 'D+' else 'disposable-qualification', sources=devices)
    stack.enter_context(patch.object(usb.c_authority, 'admin_status', status))
    output = work / method
    output.mkdir()
    st = output.stat()
    app = create_app(work / ('state' + method), method, origin)
    with app.state.db.connect() as c:
        c.execute("INSERT INTO users VALUES (1,'xel',?)", (auth.password_hash('local-test-only'),))
        c.execute("INSERT INTO user_roles VALUES (1,'admin')")
        c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)", (str(output), st.st_dev, st.st_ino))
        c.execute("INSERT INTO root_grants VALUES(1,'archive')")
        c.execute('UPDATE import_settings SET min_free_bytes=0 WHERE id=1')
    config = uvicorn.Config(app, host='127.0.0.1', port=port, ssl_keyfile=str(work / 'test.key'), ssl_certfile=str(work / 'test.crt'), log_level='error')
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError('HTTPS test server stopped')
        time.sleep(0.1)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        page = browser.new_page(ignore_https_errors=True, viewport=dict(width=1280, height=950))
        page.set_default_timeout(25000)
        errors = []
        page.on('pageerror', lambda e: errors.append(e))
        page.on('dialog', lambda d: d.accept())
        try:
            page.goto(origin)
            page.locator('.repairUSB').first.wait_for()
            page.locator('#new-destination').fill('Album')
            page.locator('#add-destination button').click()
            page.locator('#path').get_by_text('Album', exact=False).or_(page.locator('#path').filter(has_text='Album')).first.wait_for()
            page.locator('#preferences').screenshot(path=gallery / (method[0] + '-settings.png'))
            page.locator('.repairUSB').first.click()
            page.locator('.repairUSB').first.filter(has_text='Connected').wait_for()
            print('PASS: new location and repair', flush=True)
            page.locator('#drives button').filter(has_text='Browse').first.click()
            page.locator('#files button').filter(has_text='DOCS').first.click()
            page.locator('#files').get_by_text('HELLO.TXT', exact=False).first.wait_for()
            page.locator('#browser').screenshot(path=gallery / (method[0] + '-hybrid-drive.png'))
            page.locator('#query').fill('HELLO')
            page.locator('#query').press('Enter')
            page.locator('#files').get_by_text('DOCS / HELLO', exact=False).first.wait_for()
            page.locator('#files').get_by_text('Preview', exact=True).first.click()
            page.locator('#files pre').wait_for()
            assert page.locator('#files pre').text_content().encode() == PAYLOAD
            page.get_by_text('Back to folder', exact=True).click()
            print('PASS: live search and preview', flush=True)
            page.locator('#files input[type=checkbox]').first.check()
            page.get_by_text('Copy selected').first.click()
            page.locator('#transfers').get_by_text('Verified', exact=True).first.wait_for()
            assert next((output / 'Album').rglob('HELLO.TXT')).read_bytes() == PAYLOAD
            page.locator('#engine').select_option('ddrescue')
            page.locator('#drives button').filter(has_text='Create disk image').first.click()
            page.get_by_text('Browse saved image').first.wait_for()
            img = next(output.rglob('disk.img'))
            assert img.read_bytes() == data
            devices.clear()
            page.goto(origin + '/archive#library-panel')
            page.locator('#image-library button').first.click()
            page.locator('#image-inspect:enabled').click()
            page.locator('#recovery-controls').wait_for()
            page.locator('#result-groups button').filter(has_text='DOCS').first.click()
            page.get_by_text('HELLO.TXT', exact=False).first.wait_for()
            page.locator('#image-detail-panel').screenshot(path=gallery / (method[0] + '-hybrid-image.png'))
            page.locator('#preview-file').click()
            page.locator('#preview-text').wait_for()
            assert PAYLOAD.strip().decode() in page.locator('#preview-text').text_content()
            print('PASS: disconnected image preview', flush=True)
            page.locator('#recovery-name').fill('Independent')
            page.locator('#recover-start').click()
            page.locator('#jobs li[data-state="completed"]').first.wait_for(timeout=60000)
            jobs = page.evaluate('fetch("/api/jobs").then(r=>r.json())')
            assert any(row["operation"] == "recovery" and row["state"] == "completed" for row in jobs), jobs
            assert next((output / 'Independent').rglob('HELLO.TXT')).read_bytes() == PAYLOAD
            print('PASS: selected directory entry, GNU image, disconnected browsing', flush=True)
        finally:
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
        for method in ('C', 'D+'):
            print(method, flush=True)
            with ExitStack() as stack:
                exercise(method, work, gallery, stack)
