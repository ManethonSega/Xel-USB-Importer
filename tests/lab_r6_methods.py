"""Exercise all nine manual controls in Chromium, compare request, result and published bytes.
Use the separate local native CLI launcher on generated fixtures only.
"""
import base64,os,tempfile,time
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright,expect
from lab_r6_missing import native_recovery,run,prepare,register,client,usb,ue
from lab_r6_cli import generated
from test_r5_recovery import ORIGIN
from xel_importer import raw_fixture as f
from test_r6_paths import fat12


def check(browser,method,command,negative=False):
    data=f.whole_disk('fixture-a')
    expected=f.png()
    if command in ('records','unearth','partition'):
        expected=b'Deleted but still recoverable on fixture-a\n'
    if command=='partition':data=bytes(512)+data[512:]
    if command=='ue_lost':
        part,expected=fat12()
        data=bytes(2**20)+part+bytes(2**20)
    if negative:
        assert command=='unearth'
        data=bytes(2**21)
    verbs=[]
    def invoke(kind,data,mode,*args,**kwargs):
        verbs.append(mode)
        return run(kind,data,mode,*args,**kwargs)
    def cli(kind,data,mode,*args,**kwargs):
        verbs.append(mode)
        return generated(kind,data,mode,*args,**kwargs)
    with (tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[]),
          patch.object(native_recovery,'execute',cli),patch.object(native_recovery,'_execute',invoke),
          patch.object(native_recovery,'available',return_value=True),patch.object(ue,'available',return_value=True)):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        img=root/'output/sample.img'
        img.write_bytes(data)
        with client(app) as c:
            key=register(app)
            page=browser.new_page(viewport=dict(width=1536,height=1100))
            starts=[]
            def serve(route):
                req=route.request
                res=c.request(req.method,req.url,content=req.post_data_buffer,
                              headers={'content-type':'application/json'} if req.post_data else {})
                if req.url.endswith('/api/recovery') and req.post_data and req.post_data_json['action']=='scan':
                    starts.append((req.post_data_json['mode'],res.json()['session']))
                route.fulfill(status=res.status_code,content_type=res.headers.get('content-type'),body=res.content)
            page.route(ORIGIN+'/**',serve)
            el=lambda k:page.locator('#rs-'+k)
            try:
                page.goto(ORIGIN+'/?recover='+key+'#recovery')
                expect(el('source')).to_have_value(key)
                el('tools').locator(':scope > summary').click()
                el('manual').select_option(command)
                el('run').click()
                expect(el('run')).to_be_enabled(timeout=90000)
                (actual,session),=starts
                assert actual==command
                def call(action,**kw):
                    return app.state.recovery.request(dict(action=action,session=session,**kw))
                r=call('results')
                print(method,command,verbs,r['methods'],r.get('error'),flush=True)
                if negative:
                    assert not verbs and not r['complete'] and not r['entries'] and page.url.endswith('#recovery')
                    expect(el('status')).to_contain_text('No readable FAT')
                    print('PASS',method,'unreadable volume explained, no fallback engine',flush=True)
                    return
                assert not r['busy'] and r['complete'] and r['mode']==command and page.url.endswith('#recovery')
                ids=[e['id'] for e in r['entries'] if e['size']==len(expected)
                     and base64.b64decode(call('preview',entry=e['id'])['data'])==expected]
                assert len(ids)==1,[(e['name'],e['size']) for e in r['entries']]
                call('recover',selected=ids,root='archive',parts=[],folder='Export')
                deadline=time.monotonic()+60
                while call('results')['busy']:
                    assert time.monotonic()<deadline
                    time.sleep(.025)
                paths=[p for p in (root/'output/Export').rglob('*') if p.is_file()]
                assert len(paths)==1 and paths[0].read_bytes()==expected and img.read_bytes()==data
                print('PASS',method,command,'one request, same workspace, exact preview and export',flush=True)
            finally:
                page.unroute_all(behavior='wait')
                page.close()


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        failures=[]
        for method in ('C','D+','Combined'):
            check(browser,method,'unearth',negative=True)
            for verb in ('signature','records','unearth','ue_scan','ue_free','ue_lost','photorec','free','partition'):
                try:check(browser,method,verb)
                except Exception as exc:
                    print('FAIL',method,verb,repr(exc)[:240],flush=True)
                    failures.append((method,verb))
        browser.close()
        assert not failures,failures
