"""Drive a real Chromium page against FastAPI's HTTPS TestClient (generated media)."""
import re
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
        page=app.new_page(viewport=dict(width=1440,height=1140))
        page.set_default_timeout(20000)
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        delayed=False
        outage=False
        wait_preview=False
        held=[]
        request_count=0
        def serve(route):
            nonlocal delayed, request_count
            request=route.request
            if outage and request.url.endswith('/api/usb') and request.method=='GET':
                route.abort()
                return
            if wait_preview and request.url.endswith('/api/recovery') and request.post_data_json['action']=='preview':
                request_count+=1
                if request_count==2:
                    held.append(route)
                    return
                route.fulfill(status=409,json=dict(detail="Waiting for a free preview slot."))
                return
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
            page.goto("https://testserver/?recover="+image+"&method=unearth#recovery")
            def el(k):
                return page.locator('#rs-'+k)
            expect(el('source')).to_have_value(image,timeout=30000)
            expect(el("manual")).to_have_value("unearth")
            expect(el("references")).to_be_visible()
            el("tools").locator(":scope > summary").click()
            assert delayed
            page.locator('input[value=advanced]').check()
            el('scan').click()
            expect(el('status')).to_contain_text('Search finished', timeout=30000)
            expect(el('files')).to_contain_text('.pdf')
            expect(el('status')).to_contain_text('100.0%')
            expect(el('types').locator('button')).to_have_count(6)
            import hashlib
            digest=hashlib.sha256(DATA).hexdigest()
            lines=[f'other/{i}:70001:'+('0'*64) for i in range(70)]
            lines.extend(f'{name}:{len(DATA)}:{digest}' for name in ('Fotos/Übung','older/notes.pdf'))
            el('match').locator('summary').click()
            el('manifest').set_input_files({'name':'files.txt','mimeType':'text/plain','buffer':'\n'.join(lines).encode()})
            el('compare').click()
            expect(el('matches')).to_contain_text('72 references checked')
            expect(el('files')).to_contain_text('Multiple matching names')
            expect(el('files')).to_contain_text('Fotos/Übung')
            el('match').locator('summary').click()
            for category in ('Audio','Pictures','Video','Archives','Other files'):
                tile=el('types').locator(f'button[data-kind="{category}"]')
                tile.click()
                expect(tile).to_have_attribute('aria-pressed','true',timeout=20000)
                expect(el('files')).to_contain_text('No matching files')
                el('types-reset').click()
                expect(el('files')).to_contain_text('.pdf',timeout=20000)
                expect(tile).to_have_attribute('aria-pressed','false')
            el('types').get_by_text('Documents').click()
            expect(el('files')).to_contain_text('.pdf')
            el('filter').fill('.pdf')
            el('files').locator('input').first.check()
            el('review').locator('summary').click()
            expect(el('paths')).to_contain_text('.pdf')
            el('review').locator('summary').click()
            el('filters').locator('summary').click()
            el('filter-name').fill('PDFs')
            el('save-filter').click()
            expect(el('filter-list')).to_have_value('PDFs')
            el('filter').fill('zzz-no-file')
            expect(el('files')).to_contain_text('No matching files')
            el('load-filter').click()
            expect(el('files')).to_contain_text('.pdf')
            expect(el('filter')).to_have_value('.pdf')
            el('delete-filter').click()
            expect(el('filter-list')).to_have_value('')
            el('filters').locator('summary').click()
            el('tools').locator(':scope > summary').click()
            for command in ('photorec','free'):
                el('manual').select_option(command)
                expect(el('photo-types')).to_be_visible()
                el('photo-types').fill('zip,png')
            for command in ('records','ue_lost','ue_free','ue_scan'):
                el('manual').select_option(command)
                expect(el('help')).not_to_be_empty()
            expect(el('ue-types')).to_be_visible()
            el('ue-types').fill('jpg,pdf')
            el('nested').check()
            el('tools').screenshot(path=folder/(method+'-methods.png'))
            el('manual').select_option('unearth')
            expect(el('references')).to_be_visible()
            el('manual').select_option(index=0)
            el('sector-panel').locator('summary').click()
            el('offset').fill('1048573')
            el('go').click()
            expect(el('location')).to_contain_text('1048064')
            el('next-sector').click()
            expect(el('location')).to_contain_text('1048576')
            el('back-sector').click()
            expect(el('location')).to_contain_text('1048064')
            el('sector-panel').locator('summary').click()
            el('tools').locator(':scope > summary').click()
            el('files').get_by_text('Preview',exact=True).first.click()
            expect(el('text')).to_contain_text('Test recovery')
            el('hex').click()
            expect(el('text')).to_contain_text('25 50 44 46')
            el('close').click()
            preview=el('files').get_by_text('Preview',exact=True).first
            expect(preview).to_be_focused()
            wait_preview=True
            preview.click()
            # Cancel after a retry has been sent but before its response arrives.
            for _ in range(400):
                if held:break
                page.wait_for_timeout(50)
            assert held,'The second preview request did not arrive'
            el('note').get_by_text('Cancel wait').click()
            expect(el('note')).to_contain_text('Preview cancelled')
            held.pop().fulfill(status=409,json=dict(detail="Waiting for a free preview slot."))
            expect(preview).to_be_enabled(timeout=20000)
            page.wait_for_timeout(1600)
            assert 'Preview cancelled' in el('note').inner_text(),el('note').inner_text()
            preview.click()
            expect(el('note')).to_contain_text('Waiting for')
            wait_preview=False
            expect(el('text')).to_be_visible(timeout=9000)
            el('close').click()
            for value in ('thumbs','list','folders'):
                el('view').select_option(value)
                expect(el('files')).to_contain_text('.pdf')
            for value in ('name','date','size','found'):
                el('sort').select_option(value)
                expect(el('selected')).to_contain_text('1 selected')
            el('more').click()
            el('minimum').fill('99999')
            expect(el('files')).to_contain_text('No matching files')
            expect(el('selected')).to_contain_text('1 outside this page')
            el('reset').click()
            expect(el('files')).to_contain_text('.pdf')
            el('filter').fill('.pdf')
            el('save').click()
            el('name').fill('Documents')
            el('confirm').click()
            expect(el('note')).to_contain_text('Saved with')
            page.reload()
            el('open').click()
            el('load').click()
            expect(el('selected')).to_contain_text('1 selected',timeout=20000)
            expect(el('files')).to_contain_text('.pdf')
            el('more').click()
            el('maximum').fill('1')
            expect(el('files')).to_contain_text('No matching files')
            el('maximum').fill('')
            expect(el('files')).to_contain_text('.pdf')
            el('after').fill('2026-01-01')
            expect(el('files')).to_contain_text('No matching files')
            el('reset').click()
            expect(el('files')).to_contain_text('.pdf')
            el('types').get_by_text('Documents').click()
            el('folder').fill('Documents')
            page.screenshot(path=folder/(method+'-recovery.png'),full_page=True)
            el('create').click()
            expect(el('path')).to_contain_text('Documents')
            el('recover').click()
            expect(el('status')).to_contain_text('Recovery complete',timeout=20000)
            assert next((output/'Documents').rglob('*.pdf')).read_bytes()==DATA
            assert page.url.endswith('#recovery')
            el('recover').click()
            expect(el('status')).to_contain_text('Skipped')
            warnings=[]
            def cancel(dialog):
                warnings.append(dialog.message)
                dialog.dismiss()
            page.once('dialog',cancel)
            el('dismiss').click()
            assert warnings and 'Saved results' in warnings[0]
            expect(el('selected')).to_contain_text('1 selected')
            expect(el('files')).to_contain_text('.pdf')
            page.once('dialog',lambda dialog:dialog.accept())
            el('dismiss').click()
            expect(el('files')).to_be_empty()
            expect(el('scan')).to_have_text('Start scan')
            expect(el('selected')).to_contain_text('0 selected')
            expect(el('source')).to_have_value(image)
            assert next((output/'Documents').rglob('*.pdf')).read_bytes()==DATA
            el('open').click()
            el('load').click()
            expect(el('selected')).to_contain_text('1 selected')
            expect(el('files')).to_contain_text('.pdf')
            el('up').click()
            el('clear').click()
            el('all').click()
            expect(el('selected')).to_contain_text('1 selected',timeout=20000)
            page.set_viewport_size(dict(width=390,height=844))
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            el('expand').click()
            expect(el('target')).to_be_hidden()
            el('expand').click()
            expect(el('target')).to_be_visible()
            page.close()
            page=app.new_page(viewport=dict(width=1440,height=1140))
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.route("https://testserver/**",serve)
            page.goto("https://testserver/#home")
            jobs=page.locator('#overview .server-job')
            expect(jobs).to_have_count(3,timeout=20000)
            expect(jobs.last).to_be_visible(timeout=20000)
            expect(page.locator('#rail a[aria-current="page"]')).to_have_text('Dashboard')
            page.screenshot(path=folder/(method+'-jobs.png'),full_page=True)
            jobs.filter(has_text='Recovery complete').get_by_text('View results').click()
            expect(el('status')).to_contain_text('Recovery complete',timeout=20000)
            expect(el('status')).not_to_contain_text('Skipped')
            page.locator('#rail a[href="#preferences"]').click()
            items=page.locator('#settings-menu a')
            expect(items).to_have_count(7)
            expect(items).to_have_text(['Storage pools','Folders','Device history','Performance',
                                        'Transfer defaults','Diagnostics','Setup guide'])
            for i in range(7):
                item=items.nth(i)
                item.click()
                expect(item).to_have_attribute('aria-current','page')
                expect(page.locator('#rail a[aria-current="page"]')).to_have_text('Settings')
                expect(page.locator('#settings-content > :visible')).to_have_count(1)
                if i==3:page.screenshot(path=folder/(method+'-settings.png'),full_page=True)
            page.go_back()
            expect(items.nth(5)).to_have_attribute('aria-current','page')
            page.go_forward()
            expect(items.nth(6)).to_have_attribute('aria-current','page')
            page.reload()
            expect(items.nth(6)).to_have_attribute('aria-current','page')
            expect(page.locator('[data-view="preferences"] h1')).to_be_focused()
            for old,route in [('import','drives'),('imaging','drives'),('destination','browser'),('guide','preferences/guide'),('devices','preferences/devices'),('limits','preferences/limits'),('preferences/archive','preferences/limits'),('diagnostics','preferences/diagnostics')]:
                page.evaluate('s=>location.hash=s',old)
                page.wait_for_url('**/#'+route)
                if old=='preferences/archive':
                    expect(page.locator('#settings-menu [aria-current]')).to_have_text('Performance')
                    expect(page.locator('#limits')).to_be_visible()
                expect(page.locator('[data-view]:visible')).to_have_count(1)
            page.locator('#rail a[href="#home"]').click()
            expect(jobs).to_have_count(3)
            outage=True
            expect(page.locator('#error')).to_contain_text(re.compile('out of date|reconnecting after the resource change'),timeout=12000)
            expect(jobs).to_have_count(3)
            outage=False
            expect(page.locator('#error')).to_be_hidden(timeout=12000)
            expect(jobs).to_have_count(3)
            # Produce a real JPEG whose frame starts after the first preview chunk.
            import base64
            url=page.evaluate("""()=>{
                const c=document.createElement('canvas');c.width=640;c.height=380;
                const g=c.getContext('2d');
                g.fillStyle='#007463';g.fillRect(0,0,640,380);
                g.fillStyle='#ffffff';g.font='32px sans-serif';g.fillText('JPEG preview test',160,200);
                return c.toDataURL('image/jpeg');
            }""")
            jpeg=base64.b64decode(url.split(',')[1])
            large=os.getenv('R6_LARGE_PICTURE')=='1'
            jpeg=jpeg[:2]+(b'\xff\xfe\xea\x62'+b'Z'*60000)*(300 if large else 10)+jpeg[2:]
            broken=b'\xff\xd8\xffnot-an-image\xff\xd9'
            payload=(jpeg+bytes(1024)+broken).ljust(20*1024**2 if large else 2**21,b'\0')
            (output/'pictures.img').write_bytes(payload)
            catalog=client.app.state.archives
            job,key=catalog.queue_register(1,'archive',[],'pictures.img','Picture samples',[],512)
            catalog.run_catalog(job)
            page.goto('https://testserver/?recover='+key+'#recovery')
            expect(el('source')).to_have_value(key)
            el('tools').locator(':scope > summary').click()
            el('manual').select_option('signature')
            el('run').click()
            expect(el('status')).to_contain_text('Search finished')
            el('view').select_option('thumbs')
            el('sort').select_option('size')
            expect(el('files').locator('canvas')).to_have_count(1,timeout=90000 if large else 5000)
            photos=el('files').get_by_text('Preview',exact=True)
            photos.first.click()
            expect(el('picture')).to_be_visible(timeout=90000 if large else 5000)
            assert el('picture').evaluate('c=>c.width===640 && c.height===380 && c.getContext("2d").getImageData(4,4,1,1).data[1]>90')
            el('hex').click()
            expect(el('text')).to_contain_text('ff d8 ff fe')
            el('later').click()
            expect(el('earlier')).to_be_enabled()
            el('earlier').click()
            expect(el('text')).to_contain_text('ff d8 ff fe')
            el('hex').click()
            expect(el('picture')).to_be_visible(timeout=90000 if large else 5000)
            expect(el('text')).to_be_empty()
            print('PASS',method,'decoded JPEG bytes',len(jpeg),'640x380 pixel and hex checks',flush=True)
            el('preview').screenshot(path=folder/(method+'-preview.png'))
            el('close').click()
            photos.last.click()
            expect(el('text')).to_contain_text('No picture preview available')
            expect(el('picture')).to_be_hidden()
            el('hex').click()
            el('hex').click()
            expect(el('text')).to_contain_text('No picture preview available')
            el('close').click()
            page.once('dialog',lambda dialog:dialog.accept())
            el('dismiss').click()
            expect(el('count')).to_be_empty()
            el('recent').click()
            el('load').click()
            expect(photos).to_have_count(2)
            assert (output/'pictures.img').read_bytes()==payload
            assert not errors,errors
            print('PASS Recovery',method,flush=True)
        except Exception:
            print(page.locator('body').inner_text()[:1500],errors,flush=True)
            page.screenshot(path=folder/(method+'-fail.png'))
            raise
        finally:
            app.close()


if __name__=="__main__":
    for method in ('C','D+','Combined'):
        with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'),
              patch.object(usb.c_authority,'admin_status',return_value=dict(
                  state='docker-hotplug' if method!='C' else 'disposable-qualification',sources=[])),
              patch.object(usb,'inventory',return_value=[])):
            if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
            app=prepare(Path(work),'C' if method=='C' else 'D+')
            with web(app) as c:
                browser(c,register(app),Path(work)/'output',method)
