"""Check the current-pool indicator and explicit root choice on disposable storage."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from test_r5_explorer import Explorer


def check(client, image, output, method):
    destination = output/'Chosen'
    destination.mkdir()
    content = b'already here'
    (destination/'keep').write_bytes(content)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        page = browser.new_page()
        def serve(route):
            r=route.request
            answer=client.request(r.method,r.url,content=r.post_data_buffer,
                                  headers={'content-type':'application/json'} if r.post_data else {})
            route.fulfill(status=answer.status_code,body=answer.content,
                          headers={'content-type':answer.headers.get('content-type','')})
        page.route('https://testserver/**',serve)
        page.add_init_script('localStorage.setItem("xel-default-folder",JSON.stringify({root:"archive",parts:["Chosen"]}))')
        page.goto('https://testserver/#preferences/pools')
        expect(page.locator('#path')).to_contain_text('Chosen',timeout=30000)
        pools=page.locator('#pools')
        selected=pools.get_by_text('Selected',exact=True)
        selected.click(timeout=20000)
        if os.getenv('RECOVERY_GALLERY'):
            page.screenshot(path=Path(os.environ['RECOVERY_GALLERY'])/(method+'-pool.png'))
        stored='localStorage.getItem("xel-default-folder")'
        assert json.loads(page.evaluate(stored) or '{}').get('parts')==['Chosen'], 'Indicator cleared default'
        expect(page.locator('#path')).to_contain_text('Chosen')
        expect(pools.get_by_role('button',name='Selected',exact=True)).to_have_count(0)
        pools.get_by_role('button',name='Use pool root',exact=True).click()
        expect(page.locator('#path')).to_contain_text('Xel imports',timeout=20000)
        expect(page.locator('#path')).not_to_contain_text('Chosen')
        assert page.evaluate(stored) is None
        assert (destination/'keep').read_bytes()==content
        assert all(j['stage']=='Verified' for j in client.get('/api/usb').json()['jobs'])
        print('PASS current pool keeps subfolder until explicit reset',method,flush=True)
        page.unroute_all(behavior="wait")
        browser.close()


if __name__=='__main__':
    for method in ('C','D+','Combined'):
        Explorer().exercise(method,check)
