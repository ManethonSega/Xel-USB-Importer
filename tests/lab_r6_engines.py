"""Disposable UI -> real imager -> registration -> live file -> deleted bytes.
The independent Unearth launch below exercises the Xel socket separately
from the confined container launcher, which is tested during packaging.
"""
import os
from pathlib import Path
import selectors
import subprocess
import tempfile
from unittest.mock import patch
from playwright.sync_api import sync_playwright,expect
from lab_r5_legacy import ORIGIN,until
import lab_r5_drive_actions as fixture
from xel_importer import native_recovery,managed_rescue,raw_fixture


def standalone(kind,data,mode,authorized,broker,**args):
    assert kind=='unearth' and mode=='ue_image'
    channel,child,size=broker
    sector,retry=args['scan_args'][-2:]
    with tempfile.TemporaryDirectory() as work,selectors.DefaultSelector() as sel:
        argv=['unearth','image','media','copy.img','--quiet','--sector-size',str(sector),
              '--retry-bad',str(retry),'--broker-size',str(size)]
        sel.register(channel.socket,selectors.EVENT_READ)
        with subprocess.Popen(argv,cwd=work,stdin=child,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as p:
            child.close()
            try:
                while sel.get_map():
                    assert authorized()
                    for _,events in sel.select(1):channel.ready(sel,events)
                assert p.wait(5)==0
            finally:
                if p.poll() is None:p.kill()
        return (Path(work)/'copy.img').read_bytes()


def replay(client,output,method,service):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        page=browser.new_page(viewport=dict(width=1536,height=1100))
        page.set_default_timeout(12000)
        def serve(route):
            r=route.request
            result=client.request(r.method,r.url,content=r.post_data_buffer,
                     headers={'content-type':'application/json'} if r.post_data else {})
            route.fulfill(status=result.status_code,content_type=result.headers.get('content-type'),body=result.content)
        page.route(ORIGIN+'/**',serve)
        try:
            page.goto(ORIGIN+'/#drives')
            el=lambda k:page.locator('#'+k)
            data=raw_fixture.whole_disk('fixture-a')
            el('drives').get_by_role('button',name='Create disk image',exact=True).first.click()
            el('copy-folder').fill('')
            el('engines').locator('[value='+engine+']').check()
            el('copy-start').click()
            expect(el('copy-dialog')).not_to_be_visible()
            until(lambda:client.get('/api/usb').json()['jobs'],lambda j:j and not j[0]['running'],45)
            jobs=client.get('/api/usb').json()['jobs']
            assert len(jobs)==1 and (output/'disk.img').is_file(),str(jobs[0])[:900]
            assert jobs[0]['engine']==engine and (output/'disk.img').read_bytes()==data
            key=jobs[0]['image']
            page.goto(ORIGIN+'/?image='+key+'#browser')
            el('files').get_by_text('DOCS',exact=True).first.click()
            expect(el('files')).to_contain_text('HELLO.TXT')
            page.goto(ORIGIN+'/?recover='+key+'#recovery')
            expect(el('rs-source')).to_have_value(key)
            page.locator('input[value=fast]').check()
            el('rs-scan').click()
            expect(el('rs-status')).to_contain_text('Search finished',timeout=30000)
            el('rs-view').select_option('list')
            expect(el('rs-files')).to_contain_text('OST.TXT')
            el('rs-files').locator('input').first.check()
            el('rs-folder').fill('Result')
            el('rs-recover').click()
            expect(el('rs-status')).to_contain_text('Recovery complete',timeout=30000)
            actual=[f.read_bytes() for f in (output/'Result').rglob('*') if f.is_file()]
            assert actual==[b'Deleted but still recoverable on fixture-a\n']
            assert (output/'disk.img').read_bytes()==data
            print('PASS',method,service['live'],engine,len(data),'source bytes, registered image, DOCS, HELLO.TXT, one exact deleted export',flush=True)
        except Exception:
            print(page.locator('body').inner_text()[-620:],flush=True)
            raise
        finally:
            page.unroute_all(behavior='wait')
            browser.close()


if __name__=='__main__':
    with (patch.object(fixture,'browser',replay),
          patch.object(native_recovery,'_execute',standalone),
          patch.object(managed_rescue,'ADAPTER',Path(os.environ['TEST_RESCUE_ADAPTER']).resolve())):
        for engine in ('xel','ddrescue','unearth'):
            for method,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
                fixture.DriveActions().exercise(method,provider)
