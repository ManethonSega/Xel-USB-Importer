"""Drill down into controls which need a failure or a particular deployment."""
import os
from unittest.mock import patch
from playwright.sync_api import sync_playwright,expect
import lab_r5_drive_actions as fixture
from lab_r5_legacy import register,until,ORIGIN
from xel_importer import managed_usb as usb, raw_fixture
from test_r5_recovery import DATA


def replay(client,output,method,service):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        page=browser.new_page(viewport=dict(width=1440,height=900))
        page.set_default_timeout(12000)
        writes=[]
        def serve(route):
            r=route.request
            result=client.request(r.method,r.url,content=r.post_data_buffer,
                     headers={'content-type':'application/json'} if r.post_data else {})
            if r.url.endswith('/api/performance'):
                if r.method=='POST':writes.append(r.method)
                values=result.json()
                if method!='D+':
                    values['vm']=dict(vcpus=1,cores=8,threads=2,memory=16384)
                return route.fulfill(json=values)
            route.fulfill(status=result.status_code,content_type=result.headers.get('content-type'),body=result.content)
        page.route(ORIGIN+'/**',serve)
        try:
            page.goto(ORIGIN+'/#preferences/limits')
            el=lambda k:page.locator('#'+k)
            expect(el('profile')).to_be_visible()
            if method=='D+':
                expect(el('vm-box')).not_to_be_visible()
            else:
                el('vm-box').locator('summary').click()
                el('vm-threads').fill('4')
                el('vm-reset').click()
                for key,value in [('vcpus','1'),('cores','8'),('threads','2'),('memory','16384')]:
                    expect(el('vm-'+key)).to_have_value(value)
            assert not writes
            print('PASS',method,'VM reset or absent D+ editor, simulated allocation, no changes sent',flush=True)
            data=raw_fixture.whole_disk('fixture-a')
            (output/'First').mkdir()
            page.goto(ORIGIN+'/#drives')
            el('drives').get_by_role('button',name='Create disk image',exact=True).first.click()
            el('copy-folders').get_by_text('First').click()
            el('copy-up').click()
            expect(el('copy-folders')).to_contain_text('First')
            el('copy-folder').fill('')
            el('engines').locator('[value=xel]').check()
            el('copy-start').click()
            expect(el('copy-dialog')).not_to_be_visible()
            until(lambda:client.get('/api/usb').json()['jobs'],lambda j:j and not j[0]['running'],35)
            jobs=client.get('/api/usb').json()['jobs']
            assert len(jobs)==1 and (output/'disk.img').is_file(),str(jobs[0])[:600]
            assert (output/'disk.img').read_bytes()==data and not list((output/'First').iterdir())
            print('PASS',method,service['live'],'Up, blank folder, one exact image',flush=True)
            key=register(client.app,output,'Failure',DATA.ljust(2**21,b'\0'))
            page.goto(ORIGIN+'/?recover='+key+'#recovery')
            expect(el('rs-source')).to_have_value(key)
            el('rs-tools').locator(':scope > summary').click()
            el('rs-manual').select_option('signature')
            el('rs-run').click()
            expect(el('rs-status')).to_contain_text('Search finished',timeout=20000)
            el('rs-all').click()
            el('rs-folder').fill('Retried')
            with patch.object(usb,'verified_file',side_effect=OSError(28,'No space left on device')) as fail:
                el('rs-recover').click()
                expect(el('rs-retry')).to_be_visible(timeout=20000)
                assert fail.call_count==1
            el('rs-retry').click()
            expect(el('rs-status')).to_contain_text('Recovery complete',timeout=20000)
            files=list((output/'Retried').rglob('*.pdf'))
            assert len(files)==1 and files[0].read_bytes()==DATA
            assert (output/'disk.img').read_bytes()==data
            print('PASS',method,service['live'],'injected full destination, Retry unfinished, one exact export',flush=True)
        except Exception:
            print(page.locator('body').inner_text()[-850:],flush=True)
            raise
        finally:
            page.unroute_all(behavior='wait')
            browser.close()


if __name__=='__main__':
    with patch.object(fixture,'browser',replay):
        for method,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
            fixture.DriveActions().exercise(method,provider)
