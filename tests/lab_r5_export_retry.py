"""Stop after one published output, then click Retry and check the exact remainder."""
from pathlib import Path
import tempfile
import threading
import os
from unittest.mock import patch
from playwright.sync_api import sync_playwright,expect
from test_r5_recovery import DATA,prepare,register,client,usb


def exercise(pw,mode):
    with tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'),patch.object(usb,'inventory',return_value=[]):
        if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        app=prepare(Path(work),'C' if mode=='C' else 'D+')
        out=Path(work)/'output'
        other=DATA.replace(b'Test',b'Also')
        original=DATA.ljust(1024,b'\0')+other.ljust(1024,b'\0')
        img=out/'sample.img'
        img.write_bytes(original)
        with client(app) as c:
            key=register(app)
            b=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
            page=b.new_page(viewport=dict(width=1400,height=1000))
            def serve(route):
                req=route.request
                r=c.request(req.method,req.url,content=req.post_data_buffer,headers={'content-type':'application/json'} if req.post_data else {})
                route.fulfill(status=r.status_code,body=r.content,headers={'content-type':r.headers.get('content-type','')})
            page.route('https://testserver/**',serve)
            page.goto('https://testserver/?recover='+key+'#recovery')
            def el(k):return page.locator('#rs-'+k)
            expect(el('source')).to_have_value(key,timeout=20000)
            el('tools').locator(':scope > summary').click()
            el('manual').select_option('signature')
            el('run').click()
            expect(el('status')).to_contain_text('Search finished',timeout=20000)
            el('all').click()
            expect(el('selected')).to_contain_text('2 selected')
            el('folder').fill('Restore')
            expect(el('output')).to_contain_text('Restore')
            started=threading.Event()
            proceed=threading.Event()
            calls=[]
            save=usb.verified_file
            def pause(fd,name,*args,**kw):
                calls.append(name)
                if len(calls)==2:
                    started.set()
                    if not proceed.wait(45):raise TimeoutError()
                return save(fd,name,*args,**kw)
            dest=out/'Restore'
            try:
                with patch.object(usb,'verified_file',pause):
                    try:
                        el('recover').click()
                        expect(el('stop')).to_have_text('Stop export',timeout=20000)
                        assert started.wait(10)
                        first=dest/calls[0]
                        inode=first.stat().st_ino
                        with page.expect_response(lambda r:r.url.endswith('/api/recovery') and r.request.post_data_json.get('action')=='stop') as stop:
                            el('stop').click()
                        assert stop.value.ok
                    finally:proceed.set()
                    expect(el('retry')).to_be_visible(timeout=20000)
                    el('retry').click()
                    expect(el('status')).to_contain_text('Recovery complete',timeout=20000)
                    assert len(calls)==3 and calls[1]==calls[2] and calls[0]!=calls[1],calls
                    assert first.stat().st_ino==inode
                    assert {f.read_bytes() for f in dest.iterdir()}=={DATA,other}
                    assert img.read_bytes()==original and page.url.endswith('#recovery')
                    print('PASS',mode,'Stop export, retry second only, first inode unchanged, both files and source exact',flush=True)
            finally:
                page.unroute_all(behavior="wait")
                b.close()

if __name__=='__main__':
    with sync_playwright() as pw:
        for mode in ('C','D+','Combined'):exercise(pw,mode)
