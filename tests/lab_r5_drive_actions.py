"""Drive a real Chromium page against FastAPI's HTTPS TestClient (generated media)."""
import os, sys
from xel_importer.raw_fixture import whole_disk
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from test_hybrid_iso import hybrid_iso, create_app, auth, usb, QualificationReader


def browser(client, output, method, service):
    folder=Path(os.environ['EXPLORER_GALLERY'])
    folder.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        app=pw.chromium.launch(executable_path=os.getenv("TEST_CHROMIUM"))
        page=app.new_page(viewport=dict(width=1440,height=900))
        page.set_default_timeout(40000)
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        def serve(route):
            request=route.request
            response=client.request(request.method,request.url,content=request.post_data_buffer,
                                    headers={"content-type":"application/json"} if request.post_data else {})
            headers={k:v for k,v in response.headers.items() if k not in ('content-encoding','content-length','transfer-encoding')}
            if response.status_code>=400:
                print(request.url,response.status_code,response.text[:120],flush=True)
            route.fulfill(status=response.status_code,headers=headers,body=response.content)
        page.route("https://testserver/**",serve)
        try:
            page.goto('https://testserver/#drives')
            def view(name):
                if name=='diagnostics':
                    view('preferences')
                    page.locator('#settings-menu a[href="#preferences/diagnostics"]').click()
                    return
                page.locator('#rail a[href="#'+name+'"]').click()
            def drive(name):
                page.locator('#drives').get_by_role('button',name=name,exact=True).first.click()
            expect(page.locator('#drives')).to_contain_text('Hybrid',timeout=30000)
            if service.get('live'):
                view('preferences')
                page.locator('#settings-menu a[href="#preferences/defaults"]').click()
                page.locator('#when').fill('2037-01-02T03:04')
                page.locator('#retries').fill('3')
                page.locator('#engine').select_option('ddrescue')
                view('drives')
                drive('Create disk image')
                expect(page.locator('#copy-when')).to_have_value('2037-01-02T03:04')
                expect(page.locator('#copy-retries')).to_have_value('3')
                expect(page.locator('#engines input[value=ddrescue]')).to_be_checked()
                page.locator('#copy-retries').fill('2')
                page.locator('#copy-when').fill('')
                page.locator('#copy-cancel').click()
                assert not list(output.iterdir())
                assert not client.get('/api/usb').json()['jobs']
                print('PASS defaults, engine, override and cancel',method,service['live'],flush=True)
                def el(key):return page.locator('#rs-'+key)
                for title,mode in [('Find deleted files','fast'),('Recover deleted files','advanced')]:
                    drive(title)
                    expect(el('source')).to_have_value('usb:'+'a'*32)
                    expect(page.locator('input[value='+mode+']')).to_be_checked()
                    el('scan').click()
                    expect(el('status')).to_contain_text('Search finished',timeout=45000)
                    el('view').select_option('list')
                    expect(el('files')).to_contain_text('OST.TXT')
                    el('filter').fill('OST.TXT')
                    el('files').locator('input').first.check()
                    el('files').get_by_text('Preview',exact=True).first.click()
                    expect(el('text')).to_contain_text('Deleted but still recoverable on fixture-a')
                    el('close').click()
                    el('folder').fill(mode)
                    el('recover').click()
                    expect(el('status')).to_contain_text('Recovery complete',timeout=30000)
                    assert page.url.endswith('#recovery')
                    actual=[f.read_bytes() for f in (output/mode).rglob('*') if f.is_file()]
                    assert actual==[b'Deleted but still recoverable on fixture-a\n'],actual
                    assert not errors,errors
                    print('PASS',method,service['live'],mode,'drive to preview and verified export',flush=True)
                    view('drives')
                return
            page.locator('#refresh').click()
            if method=='Combined':
                for i in [2,1,0]:
                    page.locator('#source-filters button').nth(i).click()
                    expect(page.locator('#source-filters button').nth(i)).to_have_attribute('aria-pressed','true',timeout=15000)
            for provider in (['D+','C'] if method=='Combined' else [method]):
                service['offline']=provider
                page.locator('#refresh').click()
                if method=='Combined':
                    again=page.locator('#source-filters').get_by_role('button',name='Reconnect '+('Card' if provider=='C' else 'Standard USB'))
                    again.click()
                    expect(page.locator('#error')).to_contain_text('Still reconnecting')
                    if provider=='D+':expect(page.locator('#drives')).to_contain_text('Hybrid')
                    service['offline']=None
                    page.locator('#refresh').click()
                    expect(again).to_have_count(0)
                else:
                    expect(page.locator('#health')).to_contain_text('Reconnecting')
                    service['offline']=None
                    page.locator('.repairUSB:visible').click()
                expect(page.locator('#drives')).to_contain_text('Hybrid',timeout=20000)
            view('preferences')
            page.locator('#preferences .repairUSB').click()
            if method!='C':
                for enabled in (False,True):
                    with page.expect_response(lambda r:r.url.endswith('/api/usb') and r.request.method=='POST' and r.request.post_data_json.get('action')=='helper') as response:
                        page.locator('#helper').click()
                    assert response.value.ok and service['enabled']==enabled
                    expect(page.locator('#helper')).to_be_checked(checked=enabled,timeout=12000)
            view('drives')
            copy=page.locator('#drives').get_by_role('button',name='Copy all files',exact=True)
            try:
                output.chmod(0)
                page.locator('#refresh').click()
                expect(copy).to_be_disabled(timeout=15000)
                expect(page.locator('#drives')).to_contain_text('Choose storage')
                assert not client.get('/api/usb').json()['destinations'][0]['free']
            finally:output.chmod(0o700)
            page.locator('#refresh').click()
            expect(copy).to_be_enabled(timeout=15000)
            print('PASS provider failure, repair and actual destination denial',method,flush=True)
            for title,mode in [('Find deleted files','fast'),('Recover deleted files','advanced')]:
                drive(title)
                expect(page.locator('#rs-source')).to_have_value('usb:'+'a'*32,timeout=20000)
                expect(page.locator('input[value='+mode+']')).to_be_checked()
                assert page.url.endswith('#recovery')
                view('drives')
            for title in ['Copy all files','Create disk image','Image first, then recover']:
                drive(title)
                page.locator('#copy-cancel').click()
                assert not list(output.iterdir())
            drive('Browse')
            page.locator('#files').get_by_text('DOCS',exact=True).click()
            expect(page.locator('#files')).to_contain_text('HELLO.TXT',timeout=15000)
            page.locator('#close').click()
            view('jobs')
            for item in page.locator('#filters button').all():item.click()
            for workspace,button in [('reports','export'),('diagnostics','support')]:
                view(workspace)
                with page.expect_download() as info:page.locator('#'+button).click()
                assert info.value.path().stat().st_size>0
            view('drives')
            page.once('dialog',lambda dialog:dialog.accept('Renamed'))
            drive('Edit label')
            expect(page.locator('#drives')).to_contain_text('Renamed',timeout=20000)
            drive('Block')
            drive('Unblock')
            drive('Reopen')
            drive('Release drive')
            expect(page.locator('#drives')).to_contain_text('Released',timeout=20000)
            assert not list(output.iterdir())
            assert not errors,errors
            print('PASS USB shortcuts, cancel, download, drive controls',method,flush=True)
        except Exception:
            print(page.locator('body').inner_text()[:1000],errors,flush=True)
            page.screenshot(path=folder/(method+'-fail.png'))
            raise
        finally:
            app.close()


class DriveActions(unittest.TestCase):
    def exercise(self, method, live=None):
        data = whole_disk('fixture-a') if live else hybrid_iso()
        device = dict(connection='a'*32, eligible=True, read_only=True, model='Hybrid',
                      sector=512, bytes=len(data), port='4', observation='e'*64, medium='one')
        devices = [device]
        reads = []
        service = dict(enabled=True,offline=None,live=live)
        def admin(**options):
            service.update(options)
            if service['offline'] and method!='Combined':raise ConnectionRefusedError()
            return dict(state='docker-hotplug' if method != 'C' else 'disposable-qualification',
                        enabled=service['enabled'],sources=devices if service['enabled'] else [])
        def providers():
            missing=service['offline']
            return dict(enabled=service['enabled'],sources=[] if missing=='C' else devices,
                        providers={k:('offline' if k==missing else 'ready') for k in ['C','D+']},
                        errors=['Disconnected'] if missing else [])

        def channel(item, active):
            stream = object.__new__(QualificationReader)
            stream.record = SimpleNamespace(size=len(data), sector=512)

            def read(start, n):
                reads.append((start, n))
                return data[start:start+n]
            stream.read = read
            stream.check = lambda: self.assertTrue(active())
            stream.close = lambda: True
            return stream

        origin = 'https://testserver'
        with (tempfile.TemporaryDirectory() as work,
              patch.dict(os.environ, XEL_MANAGED_USB='1'),
              patch.object(usb.c_authority, 'admin_status',side_effect=admin),
              patch.object(usb, 'channel', side_effect=channel)):
            output = Path(work)/'output'
            output.mkdir()
            st = output.stat()
            app = create_app(Path(work)/'state', 'C' if method == 'C' else 'D+', origin)
            with app.state.db.connect() as c:
                c.execute("INSERT INTO users VALUES (1,'xel',?)", (auth.password_hash('fixture-login'),))
                c.execute("INSERT INTO user_roles VALUES (1,'admin')")
                c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",
                          (str(output), st.st_dev, st.st_ino))
                c.execute("INSERT INTO root_grants VALUES(1,'archive')")
                c.execute('UPDATE import_settings SET min_free_bytes=0 WHERE id=1')
            headers = {'origin': origin, 'x-xel-request': '1'}
            if method == 'Combined':
                os.environ['XEL_COMBINED'] = '[2, 4]'
                device['provider'] = live or 'C'
            with (TestClient(app, base_url=origin, headers=headers) as client,
                  patch.object(usb,'combined_status',side_effect=providers)):
                browser(client,output,method,service)

if __name__=="__main__":
    for method in ("C","D+","Combined"):
        if '--live' in sys.argv:
            for provider in (['C','D+'] if method=='Combined' else [method]):
                DriveActions().exercise(method,provider)
        else:DriveActions().exercise(method)
