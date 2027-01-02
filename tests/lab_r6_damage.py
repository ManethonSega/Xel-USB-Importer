"""Generated channel, real app and browser. Mark one lost sector and retry another."""
import time
from lab_r6_engines import (os,patch,native_recovery,managed_rescue,standalone,fixture,Path,
                            raw_fixture,sync_playwright,expect,ORIGIN,until)
from xel_importer.devices import MediaReadError


def replay(client,output,mode,service):
    data=bytearray(raw_fixture.whole_disk('fixture-a'))
    transient=1024**2
    bad=3*1024**2+512
    data[transient:transient+512]=b'Q'*512
    data[bad:bad+512]=b'X'*512
    original=fixture.usb.channel
    attempts=[]
    def channel(item,active):
        obj=original(item,active)
        def read(p,n):
            if p<=transient<p+n:
                time.sleep(.025)
                if not attempts:
                    attempts.append('retry')
                    raise MediaReadError('temporary loss')
            if p<=bad<p+n:
                attempts.append('bad')
                raise MediaReadError('persistent loss')
            return bytes(data[p:p+n])
        obj.read=read
        return obj
    with patch.object(fixture.usb,'channel',side_effect=channel),sync_playwright() as pw:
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
            page.locator('#drives').get_by_role('button',name='Create disk image',exact=True).first.click()
            page.locator('#copy-folder').fill('')
            page.locator('#engines [value='+engine+']').check()
            page.locator('#copy-start').click()
            expect(page.locator('#copy-dialog')).not_to_be_visible()
            until(lambda:client.get('/api/usb').json()['jobs'],lambda j:j and not j[0]['running'],45)
            job,=client.get('/api/usb').json()['jobs']
            assert 'Partial image' in job['stage'] and job['engine']==engine,str(job)[:780]
            assert job['done']==len(data) and job['missing_bytes']==512
            assert 'retry' in attempts and attempts.count('bad')>1,attempts
            assert list(managed_rescue.ranges(output/'disk.map',len(data),True))==[
                (0,bad,'+'),(bad,512,'-'),(bad+512,len(data)-bad-512,'+')]
            expected=data.copy()
            expected[bad:bad+512]=bytes(512)
            assert (output/'disk.img').read_bytes()==expected
            print('PASS',mode,service['live'],engine,'temporary error recovered, permanent loss',bad,512,
                  'fault count',len(attempts),'exact map and file',job['stage'],flush=True)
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
