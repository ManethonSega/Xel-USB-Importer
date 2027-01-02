"""Drive a real Chromium page against FastAPI's HTTPS TestClient (generated media)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

from test_r5_recovery import prepare, register, client as web, DATA, usb
from unittest.mock import patch
import tempfile


def browser(client, image, output, method):
    folder=Path(os.environ['RECOVERY_GALLERY'])
    folder.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        app=pw.chromium.launch(executable_path=os.getenv("TEST_CHROMIUM"))
        page=app.new_page(viewport=dict(width=1440,height=900))
        page.set_default_timeout(60000)
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        delayed=False
        def serve(route):
            nonlocal delayed
            request=route.request
            if request.url.endswith("/api/usb") and not delayed:
                delayed=True
                page.wait_for_timeout(2400)  # Hold the first inventory beyond one background poll.
            response=client.request(request.method,request.url,content=request.post_data_buffer,
                                    headers={"content-type":"application/json"} if request.post_data else {})
            headers={k:v for k,v in response.headers.items() if k not in ('content-encoding','content-length','transfer-encoding')}
            if response.status_code>=400:
                print(request.url,response.status_code,response.text[:120],flush=True)
            route.fulfill(status=response.status_code,headers=headers,body=response.content)
        page.route("https://testserver/**",serve)
        try:
            page.goto("https://testserver/?recover="+image+"#recovery")
            def el(k):
                return page.locator('#rs-'+k)
            expect(el('source')).to_have_value(image,timeout=30000)
            assert delayed
            from xel_importer import recovery_workspace as rw
            import threading
            with patch.object(rw,'PAGE',1):
                page.locator('input[value=fast]').check()
                el('scan').click()
                expect(el('status')).to_contain_text('Search finished', timeout=60000)
                group=el('files').locator('.folder-head button[aria-expanded]').first
                group.click()
                expect(group).to_have_attribute('aria-expanded','false')
                expect(el('files').locator('input').first).to_be_hidden()
                group.click()
                expect(el('files').locator('input').first).to_be_visible()
                el('view').select_option('list')
                el('files').get_by_text('· Select folder',exact=False).first.click()
                expect(el('selected')).to_contain_text('1 selected')
                el('clear').click()
                expect(el('selected')).to_contain_text('0 selected')
                el('view').select_option('folders')
                el('files').get_by_text('Select folder',exact=False).first.click()
                expect(el('selected')).to_contain_text('1 selected')
                el('filter').fill('not-in-fixture')
                expect(el('files')).to_contain_text('No matching files.', timeout=15000)
                expect(el('selected')).to_contain_text('1 selected')
                el('filter').fill('')
                el('recent').click()
                el('load').click()
                expect(el('note')).to_contain_text('Scan reopened.',timeout=15000)
                el('tools').locator(':scope > summary').click()
                for kind in ('partition','free','unearth','photorec','signature'):
                    el('manual').select_option(kind)
                    assert el('help').text_content()
                if os.getenv('R5_NATIVE_BUTTONS'):
                    # The normal fixture still has an intact MBR. Discovery must
                    # refuse to reinterpret it. Unearth must inspect FAT16 when installed.
                    for kind,expected in [('partition','0 independently readable FAT16 candidates'),('unearth','Unearth volume-01 · Finished' if rw.unearth_recovery.available() else 'The installed Unearth engine is unavailable.'),
                                          ('photorec','PhotoRec · Finished'),('free','FAT16 free space · Finished')]:
                        el('manual').select_option(kind)
                        with page.expect_response(lambda r:r.url.endswith('/api/recovery') and
                                                  r.request.post_data_json.get('action')=='scan') as resp:
                            el('run').click()
                        assert resp.value.ok and resp.value.request.post_data_json['mode']==kind
                        expect(el('methods')).to_contain_text(expected,timeout=60000)
                        expect(el('run')).to_be_enabled(timeout=60000)
                        if kind in ('photorec','free'):
                            expect(el('count')).to_contain_text('(2)' if kind=='photorec' else '(3)')
                        assert page.url.endswith('#recovery')
                        print('PASS manual method',method,kind,flush=True)
                    el('manual').select_option('signature')
                    if os.getenv('R5_MANUAL_ONLY'):
                        assert not errors,errors
                        return
                gate=threading.Event()
                original=rw.scan.advance
                def hold(*a,**kw):
                    assert gate.wait(90)
                    return original(*a,**kw)
                with patch.object(rw.scan,'advance',hold):
                    el('run').click()
                    expect(el('status')).to_contain_text('Reading image data',timeout=40000)
                    try:
                        with page.expect_response(lambda r:r.url.endswith('/api/recovery') and
                                                  r.request.post_data_json.get('action')=='stop') as stopped:
                            el('stop').click()
                        assert stopped.value.ok
                    finally:
                        gate.set()
                    expect(el('status')).to_contain_text('Stopped',timeout=40000)
                el('resume').click()
                expect(el('status')).to_contain_text('Search finished',timeout=30000)
                el('next').click()
                expect(el('page')).to_contain_text('Page 2',timeout=15000)
                el('prev').click()
                expect(el('page')).to_contain_text('Page 1',timeout=15000)
                el('folder').fill('Reports')
                el('create').click()
                expect(el('path')).to_contain_text('Reports',timeout=10000)
                el('up').click()
                el('folders').get_by_text('Reports',exact=False).click()
                expect(el('path')).to_contain_text('Reports',timeout=10000)
                assert not list((output/'Reports').iterdir())
                assert page.url.endswith('#recovery')
                assert not errors,errors
                print('PASS additional controls',method,flush=True)
                from lab_r5_archive import inspect, retry_index
                inspect(page,image,method)
                retry_index(page,client,image,method)
                assert not errors,errors
        except Exception:
            print(page.locator('body').inner_text()[:1500],errors,flush=True)
            page.screenshot(path=folder/(method+'-fail.png'))
            raise
        finally:
            page.unroute_all(behavior="wait")
            app.close()


if __name__=="__main__":
    for method in ('C','D+','Combined'):
        with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'),
              patch.object(usb.c_authority,'admin_status',return_value=dict(
                  state='docker-hotplug' if method!='C' else 'disposable-qualification',sources=[])),
              patch.object(usb,'inventory',return_value=[])):
            if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
            app=prepare(Path(work),'C' if method=='C' else 'D+')
            from xel_importer.raw_fixture import whole_disk
            (Path(work)/'output'/'sample.img').write_bytes(whole_disk('fixture-a'))
            with web(app) as c:
                browser(c,register(app),Path(work)/'output',method)
