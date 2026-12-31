"""Capture actual portal markup with deterministic connectivity responses."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

folder = Path("evidence/screenshots/portal")
folder.mkdir(exist_ok=True, parents=True)
html = Path(__file__).with_name("portal.html").read_text()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("XEL_CHROMIUM"))
    for width in (1140,390):
        page = browser.new_page(viewport={"width":width, "height":760})
        page.route("https://xel.test/xel/",lambda route:route.fulfill(content_type="text/html",body=html))
        for ready, label in ((False,'starting'),(True,'ready')):
            page.unroute("https://xel.test/xel/ready")
            page.route("https://xel.test/xel/ready",lambda r:r.fulfill(
                status=200 if ready else 503,body="ready" if ready else "Waiting"))
            page.goto("https://xel.test/xel/",wait_until="networkidle")
            assert page.locator('#go').is_visible()==ready
            assert page.locator('#go').get_attribute('href')=='/'
            assert page.evaluate('document.body.scrollWidth <= window.innerWidth')
            if width>400 or ready:
                page.screenshot(path=str(folder/f"{label}-{width}.png"),full_page=True)
        page.close()
    # The portal must retry the exact library URL without replaying writes.
    page=browser.new_page(viewport={"width":1140,"height":760})
    visits=[]
    def portal(route):
        assert route.request.method=="GET"
        if route.request.url.endswith("/xel/ready"):
            return route.fulfill(status=503,body="Unavailable")
        if "/archive?" not in route.request.url:
            return route.abort()
        visits.append(route.request.url)
        return route.fulfill(status=503 if len(visits)==1 else 200,content_type="text/html",
                             body=html if len(visits)==1 else "<main>Image library restored</main>")
    page.route("https://xel.test:8765/**",portal)
    deep="https://xel.test:8765/archive?filter=saved#library-panel"
    page.goto(deep)
    page.locator("#last").filter(has_text="/archive?filter=saved#library-panel").wait_for()
    assert page.locator("#go").get_attribute("href")=="/archive?filter=saved#library-panel"
    page.screenshot(path=folder/"reconnecting.png")
    # Change only the ready reply. The script must restore the deep link on its own.
    page.route("https://xel.test:8765/xel/ready",lambda r:r.fulfill(status=200,body="ready"))
    page.get_by_text("Image library restored").wait_for(timeout=15000)
    assert page.url==deep and len(visits)==2 and len(set(visits))==1,visits
    page.close()
    print("PASS: reconnecting portal returned to the library URL including query and fragment")
    for width,method in ((1280,"C"),(390,"C"),(1280,"D+"),(390,"D+")):
        page=browser.new_page(viewport={"width":width,"height":810})
        assets=Path("xel_importer/static")
        submitted=[]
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
                    jobs=[dict(model="Studio archive",job="image-job",action="image",
                               stage="Creating disk image",running=True,done=6*2**30,total=16*2**30,
                               phase="Creating disk image",phase_done=6*2**30,phase_total=16*2**30,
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
        def limits():
            if page.locator("#menu").is_visible():
                page.locator("#menu").click()
            page.locator('#rail a[href="#limits"]').click()
            page.locator("#cpu").wait_for()
            for unrelated in ("#drives","#browser","#transfers"):
                assert not page.locator(unrelated).is_visible(), unrelated
        page.locator("#drives").get_by_text("Copy all files",exact=True).wait_for()
        limits()
        page.locator("#cpu").fill("1.5")
        page.locator("#ram").fill("3")
        page.locator("#priority").select_option("high")
        page.locator("#slots").fill("3")
        page.locator("#rate").fill("42")
        page.locator("#limits button").click()
        page.locator("#actual").filter(has_text="Active now · 1.5 CPU").wait_for(timeout=5000)
        assert submitted==[dict(cpu=1.5,ram_gib=3,priority="high",slots=3,rate_mib=42,profile="Custom")]
        page.reload()
        page.locator("#cpu").wait_for()
        page.locator("#actual").filter(has_text="Active now · 1.5 CPU").wait_for(timeout=5000)
        assert page.locator("#rate").input_value()=="42"
        assert page.evaluate('document.body.scrollWidth <= window.innerWidth')
        out=Path("evidence/screenshots")
        out.mkdir(exist_ok=True,parents=True)
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(out/f"managed-{method[0]}-{width}.png"),full_page=True)
        page.close()
    print("PASS: managed USB home and performance form submission and refresh, desktop and phone with simulated service")
    browser.close()
print("PASS: starting and ready views, desktop and mobile")
