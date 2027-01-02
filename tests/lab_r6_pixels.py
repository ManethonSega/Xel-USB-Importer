"""Decode the pixels of a real 49 MP PNG, switch to hex, then export intact."""
from lab_r5_recovery import os,Path,patch,tempfile,web,prepare,register,usb,sync_playwright,expect
import struct,zlib,hashlib


def png():
    def chunk(tag,body):
        return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))
    enc=zlib.compressobj(5)
    pixels=b''.join(enc.compress(b'\0'+bytes([20,186,149])*7000) for _ in range(7000))+enc.flush()
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',7000,7000,8,2,0,0,0))+
            chunk(b'IDAT',pixels)+chunk(b'IEND',b''))


def browser(c,image,method,out,data):
    with sync_playwright() as pw:
        app=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        page=app.new_page(viewport=dict(width=1440,height=1080))
        page.set_default_timeout(30000)
        def request(route):
            r=route.request
            resp=c.request(r.method,r.url,content=r.post_data_buffer,headers={'content-type':'application/json'} if r.post_data else {})
            route.fulfill(status=resp.status_code,content_type=resp.headers.get('content-type'),body=resp.content)
        page.route('https://testserver/**',request)
        try:
            page.goto('https://testserver/?recover='+image+'#recovery')
            el=lambda k:page.locator('#rs-'+k)
            expect(el('source')).to_have_value(image)
            el('tools').locator(':scope > summary').click()
            el('manual').select_option('signature')
            el('run').click()
            expect(el('status')).to_contain_text('Search finished',timeout=20000)
            el('files').get_by_text('Preview',exact=True).first.click()
            expect(el('picture')).to_be_visible(timeout=30000)
            assert el('picture').evaluate('c=>c.width===960 && c.height===960 && c.getContext("2d").getImageData(50,50,1,1).data[1]===186')
            el('hex').click()
            expect(el('text')).to_contain_text('89 50 4e 47')
            el('close').click()
            el('all').click()
            el('folder').fill('')
            el('recover').click()
            expect(el('status')).to_contain_text('Recovery complete',timeout=30000)
            result,=list(out.rglob('*.png'))
            assert result.read_bytes()==data
            print('PASS',method,'7000x7000 PNG, scaled 960x960 with expected pixel, hex, blank folder export',hashlib.sha256(data).hexdigest(),flush=True)
        finally:
            page.unroute_all(behavior='wait')
            app.close()


if __name__=='__main__':
    data=png()
    for method in ('C','D+','Combined'):
        with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'),
              patch.object(usb.c_authority,'admin_status',return_value=dict(
                  state='docker-hotplug' if method!='C' else 'disposable-qualification',sources=[])),
              patch.object(usb,'inventory',return_value=[])):
            if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
            app=prepare(Path(work),'C' if method=='C' else 'D+')
            out=Path(work)/'output'
            (out/'sample.img').write_bytes(data.ljust(2**21,b'\0'))
            with web(app) as c:browser(c,register(app),method,out,data)
