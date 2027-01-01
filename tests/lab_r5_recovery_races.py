"""Delay one folder response. A later choice must own both the screen and the write."""
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from test_r5_recovery import DATA, ORIGIN, prepare, register, client, usb


def exercise(browser, method):
    with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ, XEL_MANAGED_USB='1'),
          patch.object(usb.c_authority, 'admin_status', return_value=dict(
              state='docker-hotplug' if method != 'C' else 'disposable-qualification', sources=[])),
          patch.object(usb, 'locations', return_value={'archive':'Archive', 'second':'Second'}),
          patch.object(usb, 'inventory', return_value=[])):
        if method == 'Combined':
            os.environ['XEL_COMBINED'] = '[4,4]'
        base = Path(work)
        app = prepare(base, 'C' if method == 'C' else 'D+')
        other = base/'other'
        (other/'Wrong').mkdir(parents=True)
        out = base/'output'
        (out/'Right').mkdir()
        original = (out/'sample.img').read_bytes()
        st = other.stat()
        with app.state.db.connect() as db:
            db.execute("INSERT INTO roots VALUES('second','Second',?,'demo',NULL,?,?)",
                       (str(other), st.st_dev, st.st_ino))
            db.execute("INSERT INTO root_grants VALUES(1,'second')")
        with client(app) as c:
            image = register(app)
            page = browser.new_page(viewport=dict(width=1480, height=1100))
            held, writes = [], []

            def serve(route):
                r = route.request
                body = r.post_data_json if r.post_data else {}
                if body.get('action') == 'recover':
                    writes.append(body)
                resp = c.request(r.method, r.url, content=r.post_data_buffer,
                                 headers={'content-type': 'application/json'} if r.post_data else {})
                args = dict(status=resp.status_code, body=resp.content,
                            headers={'content-type': resp.headers.get('content-type', '')})
                if body.get('action') == 'folders' and body.get('root') == 'second':
                    held.append((route, args))
                    return
                route.fulfill(**args)

            page.route(ORIGIN+'/**', serve)
            try:
                page.goto(ORIGIN+'/?recover='+image+'#recovery')
                def el(name):
                    return page.locator('#rs-'+name)
                expect(el('folders')).to_contain_text('Right', timeout=30000)
                page.locator('input[value=advanced]').check()
                el('scan').click()
                expect(el('status')).to_contain_text('Search finished', timeout=30000)
                # Two input events while the first query is still outstanding.
                el('more').click()
                el('minimum').evaluate("""field => {
                    for (const n of [1,1000]) {
                        field.value = n;
                        field.dispatchEvent(new Event('input',{bubbles:true}));
                    }
                }""")
                expect(el('files')).to_contain_text('No matching files', timeout=15000)
                el('reset').click()
                expect(el('files')).to_contain_text('.pdf', timeout=15000)
                el('files').locator('input').first.check()
                with page.expect_request(lambda r: r.post_data and r.post_data_json.get('root') == 'second'):
                    el('root').select_option('second')
                expect(el('recover')).to_be_disabled()
                el('root').select_option('archive')
                page.wait_for_function('document.querySelector("#rs-root").value === "archive"')
                expect(el('folders')).to_contain_text('Right', timeout=20000)
                assert len(held) == 1
                route, args = held.pop()
                with page.expect_response(lambda r: r.request.post_data and r.request.post_data_json.get('root') == 'second'):
                    route.fulfill(**args)
                expect(el('folders')).to_contain_text('Right', timeout=10000)
                expect(el('folders')).not_to_contain_text('Wrong')
                el('folders').get_by_text('Right').click()
                expect(el('output')).to_contain_text('Right')
                if os.getenv('RECOVERY_GALLERY'):
                    page.screenshot(path=Path(os.environ['RECOVERY_GALLERY'])/(method+'-review.png'), full_page=True)
                el('recover').click()
                expect(el('status')).to_contain_text('1 file recovered', timeout=30000)
                assert [(w['root'], w['parts']) for w in writes] == [('archive', ['Right'])]
                assert [p.read_bytes() for p in (out/'Right').rglob('*') if p.is_file()] == [DATA]
                assert list(other.rglob('*')) == [other/'Wrong']
                assert (out/'sample.img').read_bytes() == original
                print('PASS', method, 'late response ignored, single export to latest folder, original intact', flush=True)
            finally:
                page.unroute_all(behavior='wait')
                page.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C', 'D+', 'Combined'):
            exercise(browser, method)
        browser.close()
