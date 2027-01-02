"""Reopen the real Transfers view twice against a repeated synthetic progress response."""
from pathlib import Path
import os
import tempfile
import time
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from test_r5_recovery import prepare, client, usb

GIB = 1024**3


def exercise(browser, method, provider):
    with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ, XEL_MANAGED_USB='1'),
          patch.object(usb.c_authority, 'admin_status', return_value=dict(
              state='docker-hotplug' if method!='C' else 'disposable-qualification', sources=[])),
          patch.object(usb, 'inventory', return_value=[])):
        if method=='Combined':
            os.environ['XEL_COMBINED']='[4,4]'
        app=prepare(Path(work),'C' if method=='C' else 'D+')
        phase='Creating disk image'
        row=dict(job='a'*32, provider=provider, model='Test disk', action='image',
                 running=True, phase=phase, stage=phase, file_count=1, file_number=1,
                 current_file='disk.img', started=time.time()-680, updated=time.time(),
                 total=round(931.5*GIB), done=round(369.6*GIB), reused=99*GIB,
                 phase_total=round(832.5*GIB), phase_done=round(270.6*GIB),
                 speed=80000000, average=70000000, elapsed=680, engine='unearth')
        with client(app) as c:
            def route(r):
                req=r.request
                reply=c.request(req.method, req.url,content=req.post_data_buffer,
                    headers={'content-type':'application/json'} if req.post_data else {})
                if req.url.split('?')[0].endswith('/api/usb') and req.method=='GET':
                    payload=reply.json()
                    payload['jobs']=[row]
                    return r.fulfill(json=payload)
                r.fulfill(status=reply.status_code, content_type=reply.headers.get('content-type'),body=reply.content)
            for width in (1440,390):
                page=browser.new_page(viewport=dict(width=width,height=890))
                try:
                    errors=[]
                    page.on('pageerror',lambda e: errors.append(str(e)))
                    page.route('https://testserver/**',route)
                    page.goto('https://testserver/#jobs')
                    card=page.locator('#transfers article[data-job]')
                    expect(card).to_be_visible(timeout=10000)
                    for attempt in range(2):
                        expect(card.locator('progress')).to_have_count(1)
                        expect(card).to_contain_text('369.6 GiB / 931.5 GiB · 39.7%')
                        expect(card).to_contain_text('99.0 GiB reused')
                        meter=card.locator('progress')
                        assert int(meter.get_attribute('value'))==row['done']
                        if not attempt:
                            row['updated']=time.time()
                            page.reload()
                    assert not errors,errors
                    print('PASS',method,provider,width,'replayed and reconnected, one meter, 39.7%, 99.0 GiB reused')
                finally:
                    page.unroute_all(behavior='wait')
                    page.close()


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
            exercise(browser,method,provider)
        browser.close()
