"""Check narrow layout and multilingual paths against controlled API replies."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("XEL_CHROMIUM"))
    for width,method in ((640,"C"),(640,"D+")):
        page=browser.new_page(viewport={"width":width,"height":450},device_scale_factor=2)
        assert page.evaluate("window.devicePixelRatio === 2 && innerWidth === 640 && innerHeight === 450")
        assets=Path("xel_importer/static")
        submitted=[]
        long_name="Ärger照片يوسف_"*16+".mov"
        def serve(route):
            path=route.request.url.split("xel.test")[-1]
            if path=="/":
                return route.fulfill(path=assets/"usb.html")
            if path.startswith("/assets/") and (assets/Path(path).name).is_file():
                return route.fulfill(path=assets/Path(path).name)
            if path.startswith("/api/images"):
                return route.fulfill(json={"images":[]})
            if path=="/api/storage-pools":
                return route.fulfill(json={"pools":[],"pending":None,"message":""})
            if path=="/api/usb":
                if route.request.method=="POST":return route.fulfill(json={"names":[]})
                return route.fulfill(json=dict(method=method,error="",free=18*2**40,connected=True,
                    destinations=[dict(id="archive",label="Xel imports",access="Read and write",
                                       free=18*2**40,capacity=20*2**40)],
                    jobs=[dict(model="Studio archive",job="image-job",action="copy",files=0,skipped=0,source_path=long_name,destination="/mnt/Trial/Media",current_file=long_name,file_size=10*2**30,file_done=6*2**30,
                               stage="Copying",running=True,done=6*2**30,total=16*2**30,
                               phase="Copying",phase_done=6*2**30,phase_total=16*2**30,
                               speed=110000000,average=106000000,started=1798696800,elapsed=61,
                               updated=__import__("time").time(),folder="Archive / December")],
                    devices=[dict(model="USB sample",bytes=12*2**40,port="usb1/2",
                                  read_only=True,eligible=True,connection="sample")]))
            if path=="/api/performance":
                if route.request.method=="POST":submitted.append(route.request.post_data_json)
                prefs=submitted[-1] if submitted else dict(profile="Balanced",cpu=2,ram_gib=4,priority="normal",slots=2,rate_mib=None)
                return route.fulfill(json=dict(requested=prefs,maximum=dict(cpu=20,ram_gib=48),profiles={},
                    kernel=dict(cpu=prefs["cpu"],memory_bytes=prefs["ram_gib"]*2**30),pending=False))
            return route.abort()
        page.route("https://xel.test/**",serve)
        page.goto("https://xel.test/#drives")

        page.locator('#drives button').first.wait_for()
        for theme in ('light','dark'):
            if page.locator('html').get_attribute('data-theme')!=theme:
                page.locator('#menu').click()
                page.locator('#rail .mode').click()
                page.keyboard.press('Escape')
            for view in ('home','drives','browser','jobs','limits','preferences','diagnostics','guide','destination','devices','reports','recovery','imaging','import'):
                page.evaluate('view=>location.hash=view',view)
                page.locator('[data-view="'+view+'"]').wait_for(timeout=4000)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), (method,theme,view)
                if view=='jobs':
                    assert long_name in page.locator('#transfers').inner_text()
                    assert page.locator('#transfers progress').count()==2
                if view=='drives':
                    page.locator('#drives').get_by_text('Copy all files',exact=True).click()
                    page.locator('#copy-start:enabled').wait_for(timeout=3000)
                    assert page.locator('#copy-dialog').evaluate('d=>d.scrollWidth<=d.clientWidth')
                    page.keyboard.press('Escape')
                if view=='browser':
                    page.locator('#sources-toggle').click()
                    assert not page.locator('#tree').is_visible()
                    page.locator('#sources-toggle').click()
                    assert page.locator('#tree').is_visible()
            print('PASS',method,theme,'14 workspaces, long filename, picker, source toggle at 640x450 DPR 2',flush=True)
        page.close()
    browser.close()
