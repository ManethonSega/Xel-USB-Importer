"""Drive a real Chromium page against FastAPI's HTTPS TestClient (generated media)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

from test_r5_explorer import Explorer, PAYLOAD


def browser(client, image, output, method):
    folder=Path(os.environ['EXPLORER_GALLERY'])
    folder.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        app=pw.chromium.launch(executable_path=os.getenv("TEST_CHROMIUM"))
        page=app.new_page(viewport=dict(width=1440,height=900))
        page.set_default_timeout(20000)
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        def serve(route):
            request=route.request
            response=client.request(request.method,request.url,content=request.post_data_buffer,
                                    headers={"content-type":"application/json"} if request.post_data else {})
            headers={k:v for k,v in response.headers.items() if k not in ('content-encoding','content-length','transfer-encoding')}
            if response.status_code>=400:
                print(request.url,response.status_code,response.text[:120],flush=True)
            route.fulfill(status=response.status_code,headers=headers,body=response.content)
        page.route("https://testserver/**",serve)
        try:
            page.goto("https://testserver/?image="+image+"#browser")
            files=page.locator('#files')
            tree=page.locator('#tree')
            files.get_by_text("DOCS",exact=True).click()
            expect(files).to_contain_text("HELLO.TXT")
            files.get_by_text('Preview',exact=True).click()
            assert files.locator("pre").text_content().encode()==PAYLOAD
            files.get_by_text("Back to folder",exact=True).click()
            files.locator("input[type=checkbox]").first.check()
            page.screenshot(path=folder/(method+'-image-browse.png'))
            files.get_by_text("Copy to").click()
            page.locator("#copy-folder").fill("Documents")
            page.locator("#copy-start").click()
            expect(page.locator("#copy-dialog")).not_to_be_visible()
            assert page.url.endswith("#browser")
            expect(files).to_contain_text("Copy queued")
            tree.get_by_text("Xel imports",exact=True).click()
            files.get_by_text("Documents",exact=True).click()
            expect(files).to_contain_text("HELLO.TXT")
            assert (output/'Documents'/'HELLO.TXT').read_bytes()==PAYLOAD
            assert page.url.endswith("#browser")
            files.get_by_text("New folder",exact=True).click()
            page.locator("#explorer-name").fill('Archive')
            page.locator("#folder-submit").click()
            expect(page.locator("#title")).to_contain_text("Archive")
            files.get_by_text("Use for new transfers").click()
            expect(files).to_contain_text("Default for new transfers")
            files.get_by_text("Up",exact=True).click()
            expect(files).to_contain_text("HELLO.TXT")
            page.screenshot(path=folder/(method+'-destination.png'))
            tree.get_by_text("Manage storage pools").click()
            expect(page.locator('#explorer-storage #rescan')).to_be_visible()
            page.keyboard.press('Escape')
            page.set_viewport_size(dict(width=390,height=844))
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors,errors
            print('PASS Explorer',method,flush=True)
        except Exception:
            print(page.locator('body').inner_text()[:1000],errors,flush=True)
            page.screenshot(path=folder/(method+'-fail.png'))
            raise
        finally:
            app.close()


if __name__=="__main__":
    for method in ('C','D+','Combined'):
        Explorer().exercise(method,browser)
