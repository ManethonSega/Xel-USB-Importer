"""Live HTTPS desktop/mobile smoke test; requires local Chromium and Playwright."""
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time

import httpx
from xel_importer.raw_fixture import whole_disk
from playwright.sync_api import sync_playwright
from xel_importer.auth import password_hash
from xel_importer.db import Database
from playwright.sync_api import expect

# A panel crop excludes the sticky header and any transient status overlay.
def capture_panel(page,selector,path):
    panel=page.locator(selector)
    panel.wait_for(state="visible")
    chrome=page.locator("header, #feedback, .skip-link")
    # Keep the header's layout space. The app CSP rejects injected stylesheets.
    previous=chrome.evaluate_all("nodes => nodes.map(n => n.style.visibility)")
    try:
        chrome.evaluate_all("nodes => nodes.forEach(n => n.style.visibility='hidden')")
        assert chrome.evaluate_all("nodes => nodes.every(n => getComputedStyle(n).visibility==='hidden')")
        panel.screenshot(path=str(path),animations="disabled")
    finally:
        chrome.evaluate_all("(nodes, old) => nodes.forEach((n, i) => n.style.visibility=old[i])",previous)


def openssl(*args):
    subprocess.run(["openssl",*args],check=True,capture_output=True)

def navigate(page,view):
    page.locator("#workspace").wait_for(state="visible")
    if page.locator("#menu").is_visible() and not page.locator("#sections").is_visible():
        page.locator("#menu").click()
    link=page.locator(f'#sections a[href="#{view}"]')
    link.click()
    expect(link).to_have_attribute("aria-current","page")
    expect(page.locator("#"+view)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),view

def stale_preflight_cases(page,origin,width,kind,capture):
    """Hold genuine successful endpoint responses across UI invalidations."""
    image=kind=="images"
    panel="image-panel" if image else "import-panel"
    prefix="image-" if image else ""
    target=page.locator("#"+prefix+"start")
    ready=page.locator("#"+prefix+"preflight")
    preview=page.locator("#"+prefix+"preview")
    endpoint=origin+"/api/"+kind+"/preflight"
    navigate(page,panel)
    def allow():
        if page.locator("#unblock").is_visible():
            page.locator("#unblock").click()
            expect(page.locator("#message")).to_have_text("Source permission updated")
        if page.locator("#once").is_visible():
            page.locator("#once").click()
            expect(page.locator("#message")).to_have_text("Source permission updated")
        if image and page.locator("#disk-source").is_visible():
            page.locator("#image-next").click()
        expect(preview).to_be_enabled()
    allow()
    page.locator("#image-name" if image else "#import-name").fill(f"Preflight race {width} {kind}")
    pending=[]
    def hold(route):
        response=route.fetch()
        assert response.ok,response.text()
        if route.request.url.endswith("/imports/preflight"):assert response.json()["can_start"],response.json()
        pending.append((route,response))
    def request(button=preview,url=endpoint):
        previous=len(pending)
        with page.expect_request(url):button.press("Enter")
        deadline=time.monotonic()+10
        while len(pending)==previous and time.monotonic()<deadline:
            # Pump the Playwright event loop until route.fetch has returned.
            page.wait_for_timeout(25)
        assert len(pending)==previous+1, "preflight was not intercepted"
    def release(index=0):
        route,response=pending.pop(index)
        with page.expect_response(route.request.url) as result:
            route.fulfill(response=response)
        assert result.value.ok
        assert result.value.finished() is None
        # The response body must settle and the page process its callback before
        # we assert absence; waiting only for 'disabled' can pass prematurely.
        if not pending:page.wait_for_load_state("networkidle")
        page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    page.route(endpoint,hold)
    other_endpoint=origin+"/api/imports/preflight" if image else None
    if other_endpoint:page.route(other_endpoint,hold)
    try:
        # Approval change preserves the preflight request body, but the
        # original successful response cannot authorize against a new state.
        request()
        navigate(page,"import-panel")
        if image:
            # Image and import controls are independent: begin real concurrent
            # requests, then revoke their shared connection before either reply.
            page.locator("#import-name").fill(f"Cross-kind race {width}")
            request(page.locator("#preview"),other_endpoint)
            assert len(pending)==2
        decision=page.locator("#block" if not image else "#revoke")
        if not decision.is_visible():page.get_by_text("Device controls",exact=True).click()
        decision.click()
        expect(page.locator("#message")).to_have_text("Source permission updated")
        expect(page.locator("#device-info")).not_to_contain_text("Allowed once")
        navigate(page,panel)
        release()
        expect(target).to_be_disabled()
        expect(ready).to_be_empty()
        if image:
            release()
            expect(page.locator("#start")).to_be_disabled()
            expect(page.locator("#preflight")).to_be_empty()
        capture("50-"+kind+"-stale-permission","#"+panel)
        allow()

        # An administrator changes the free-space limit without touching the
        # request payload. Neither kind may use the earlier capacity estimate.
        request()
        navigate(page,"import-panel")
        if not page.locator("#floor").is_visible():
            page.get_by_text("Schedule and free space",exact=True).click()
        floor=page.locator("#floor");old=floor.input_value()
        floor.fill(str(float(old)+.25))
        page.locator("#save-floor").click()
        expect(page.locator("#message")).to_have_text("Free-space limit saved")
        navigate(page,panel)
        release()
        expect(target).to_be_disabled()
        expect(ready).to_be_empty()
        capture("51-"+kind+"-stale-capacity","#"+panel)
        navigate(page,"import-panel")
        floor.fill(old);page.locator("#save-floor").click()
        expect(page.locator("#message")).to_have_text("Free-space limit saved")
        navigate(page,panel)
        allow()

        # Same-kind overlap is intentionally prevented by the existing
        # aria-busy submission wrapper. Repeated activation while held must
        # not emit a duplicate; an A -> B -> A edit still invalidates it.
        name=page.locator("#image-name" if image else "#import-name")
        original=name.input_value()
        request()
        expect(preview).to_have_attribute("aria-busy","true")
        before=len(pending)
        preview.press("Enter")
        page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        assert len(pending)==before
        expect(preview).to_have_attribute("aria-busy","true")
        name.fill(original+" newer");name.fill(original)
        release()
        expect(target).to_be_disabled()
        expect(ready).to_be_empty()
        expect(preview).not_to_have_attribute("aria-busy","true")
        request();release()
        expect(target).to_be_enabled()
        print(f"PASS: genuine {kind} preflight rejects stale permission/capacity and A-B-A edits; duplicate activation blocked at {width}px")

    finally:
        page.unroute(endpoint,hold)
        if other_endpoint:page.unroute(other_endpoint,hold)
        for route,_ in pending:route.abort()
    navigate(page,"import-panel")
    if not page.locator("#revoke").is_visible():page.get_by_text("Device controls",exact=True).click()
    page.locator("#revoke").click()
    expect(page.locator("#message")).to_have_text("Source permission updated")
    page.get_by_text("Device controls",exact=True).click()
    page.locator("#import-name").fill("")


def main():
    screenshot_dir=os.environ.get("XEL_SCREENSHOTS")
    if screenshot_dir:
        screenshot_dir=Path(screenshot_dir)
        screenshot_dir.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp); state=base/"state"; db=Database(state)
        root=state/"demo-archive";root.mkdir();st=root.stat()
        unregistered=root/"Unregistered subtree"
        password="browser-only-fixture-password"
        for width in (1280,390):
            data=bytearray(whole_disk("fixture-b"));data[-1]=7
            (root/f"saved-{width}.img").write_bytes(data)
            with (root/f"large-native-{width}.img").open("wb") as fd:
                fd.write(data);fd.truncate(128*1024**2+4096)
            with (root/f"large-{width}.img").open("wb") as fd:
                fd.truncate(128*1024**2+4096)
                mbr=bytearray(4096);struct.pack_into("<B3sB3sII",mbr,446,0,b"\0"*3,0x83,b"\0"*3,1,100)
                mbr[510:512]=b"\x55\xaa";fd.seek(0);fd.write(mbr)
        with db.connect() as conn:
            conn.execute("INSERT INTO users VALUES (1,'xel',?)",(password_hash(password),))
            conn.execute("INSERT INTO roots VALUES ('demo','Synthetic archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'demo')")
            conn.execute("INSERT INTO user_roles VALUES(1,'admin')")
            conn.execute("INSERT INTO users VALUES(2,'review-fixture',?)",(password_hash(password),))
            for i in (1,2):conn.execute("INSERT INTO folder_requests VALUES(?,2,?,0)",(i,str(root)))
            conn.execute("INSERT INTO folder_requests VALUES(3,2,?,0)",(str(unregistered),))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        origin=f"https://127.0.0.1:{port}"
        ca,ca_key,cert,key,csr=[base/n for n in ("ca.crt","ca.key","tls.crt","tls.key","tls.csr")]
        openssl("req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=Xel Test CA",
                "-addext","basicConstraints=critical,CA:TRUE","-keyout",str(ca_key),"-out",str(ca))
        openssl("req","-newkey","rsa:2048","-nodes","-subj","/CN=127.0.0.1","-keyout",str(key),"-out",str(csr))
        ext=base/"ext.cnf";ext.write_text("subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
        openssl("x509","-req","-in",str(csr),"-CA",str(ca),"-CAkey",str(ca_key),"-CAcreateserial","-days","1","-extfile",str(ext),"-out",str(cert))
        process=subprocess.Popen([sys.executable,"-m","xel_importer","--state",str(state),"serve","--origin",origin,"--cert",str(cert),"--key",str(key)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
        try:
            import ssl
            ctx=ssl.create_default_context(cafile=str(ca))
            with httpx.Client(verify=ctx,trust_env=False) as client:
                for _ in range(100):
                    try:
                        assert client.get(origin+"/").status_code==200
                        break
                    except httpx.TransportError:
                        time.sleep(.1)
                else:raise RuntimeError("HTTPS server did not start")
                r=client.post(origin+"/api/login",json={"username":"xel","password":password},headers={"Origin":origin,"X-Xel-Request":"1"})
                assert r.status_code==200 and "Secure" in r.headers["set-cookie"]
            print("PASS: live HTTPS certificate validation and Secure session cookie")
            if "--https-only" in sys.argv:
                return
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True,args=["--no-sandbox"],**({"executable_path":os.environ["CHROMIUM"]} if os.environ.get("CHROMIUM") else {}))
                try:
                    for width,height in [(1280,900),(390,844)]:
                        # TLS chain separately validated above. Chromium uses an isolated
                        # ephemeral test profile without the generated local CA installed.
                        context=browser.new_context(viewport={"width":width,"height":height},ignore_https_errors=True)
                        page=context.new_page()
                        errors=[];external=[]
                        page.on("pageerror",lambda e: errors.append(str(e)))
                        def route_handler(route):
                            if route.request.url.startswith(origin+"/"):route.continue_()
                            else:external.append(route.request.url);route.abort()
                        page.route("**/*",route_handler)
                        page.goto(origin)
                        def capture(name,selector=None):
                            if screenshot_dir is None:return
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),name
                            path=screenshot_dir/(f"{width}-{name}.png")
                            if selector:
                                capture_panel(page,selector,path)
                            else:page.screenshot(path=str(path),animations="disabled")
                            print("Screenshot:",path.name)
                        page.get_by_role("heading",name="Sign in").wait_for()
                        capture("01-sign-in")
                        page.get_by_label("Password").fill(password)
                        page.get_by_role("button",name="Sign in").click()
                        page.get_by_role("heading",name="USB archive dashboard").wait_for()
                        expect(page.locator("#activation-status")).to_contain_text("disabled",timeout=15000)
                        expect(page.locator("#import-panel")).to_be_hidden()
                        expect(page.locator("#home-drives button").first).to_be_visible()
                        case=os.environ.get("XEL_PREFLIGHT_ONLY")
                        for kind in ([case] if case else ["imports","images"]):
                            stale_preflight_cases(page,origin,width,kind,capture)
                        if case:
                            assert not errors,errors
                            context.close()
                            continue
                        navigate(page,"dashboard")
                        if width==390:
                            page.locator("#menu").press("Enter")
                            expect(page.locator("#sections")).to_be_visible()
                            page.keyboard.press("Escape")
                            expect(page.locator("#menu")).to_be_focused()
                        page.evaluate("window.scrollTo(0,0)")
                        capture("02-dashboard")
                        assert page.evaluate("new Set([...document.querySelectorAll('[id]')].map(e=>e.id)).size === document.querySelectorAll('[id]').length"), "Duplicate interface ID"
                        if width==1280:
                            page.locator("#theme").click()
                            expect(page.locator("#theme")).to_have_attribute("aria-pressed","true")
                            capture("dashboard-dark")
                            page.locator("#theme").click()
                        navigate(page,"setup-panel")
                        expect(page.locator("#setup-state")).to_have_text("Blocked")
                        capture("45-setup-guide","#setup-panel")
                        page.get_by_role("button",name="Next check").click()
                        expect(page.locator("#setup-title")).to_have_text("HTTPS and local account")
                        page.get_by_role("button",name="Back",exact=True).click()
                        expect(page.locator("#setup-title")).to_have_text("Deployment and USB protection")
                        page.get_by_role("button",name="Archive share and permission").click()
                        expect(page.locator("#setup-title")).to_have_text("Archive share and permission")
                        capture("46-setup-share","#setup-panel")
                        page.locator("#setup-action").click()
                        expect(page.locator("#destinations")).to_be_visible()

                        navigate(page,"diagnostics-panel")
                        capture("03-system-checks",'.panel:has(h2:text-is("System checks"))')
                        navigate(page,"destinations")
                        page.get_by_label("New folder").fill("Test "+str(width))
                        page.get_by_role("button",name="Create",exact=True).click()
                        page.get_by_text("Folder created",exact=True).wait_for()
                        capture("04-destinations",'.panel:has(h2:text-is("Authorized destinations"))')
                        navigate(page,"diagnostics-panel")
                        capture("05-setup-test","#sample-panel")
                        page.get_by_role("button",name="Run synthetic test").click()
                        page.get_by_text("Sample verified:",exact=False).wait_for()
                        page.get_by_role("button",name="View setup report").first.click()
                        expect(page.locator("#report-summary")).to_contain_text("Synthetic read-back matched")
                        capture("06-setup-report","#report-panel")
                        page.get_by_role("button",name="Close report",exact=True).click()
                        navigate(page,"import-panel")
                        # The source list reflects a grant before the registry refresh
                        # has finished. Hold that real response to exercise the exact
                        # ordering that used to overwrite the next validation error
                        # with a delayed permission-success message.
                        registry_url=origin+"/api/device-history"
                        held_registry=[]
                        def hold_registry(route):held_registry.append(route)
                        page.route(registry_url,hold_registry)
                        try:
                            with page.expect_request(registry_url):
                                page.get_by_role("button",name="Allow once").click()
                            expect(page.locator("#device-info")).to_contain_text("Allowed once")
                            expect(page.locator("#preview")).to_be_disabled(timeout=1000)
                        finally:
                            page.unroute(registry_url,hold_registry)
                            for route in held_registry:route.continue_()
                        expect(page.locator("#message")).to_have_text("Source permission updated")
                        expect(page.locator("#preview")).to_be_enabled()
                        page.locator("#preview").click()
                        expect(page.locator("#import-name")).to_be_focused()
                        expect(page.locator("#message")).to_contain_text("Enter a new destination")
                        page.locator("#import-name").fill("Keep this")
                        page.locator("#import-panel .choose-folder").click()
                        page.locator("#folders button").filter(has_text="Test "+str(width)).click()
                        expect(page.locator("#path")).to_contain_text("Test "+str(width))
                        page.locator("#path button").first.press("Enter")
                        expect(page.locator("#path")).not_to_contain_text("Test "+str(width))
                        page.locator("#folder-back").click()
                        expect(page.locator("#path")).to_contain_text("Test "+str(width))
                        page.locator("#folder-forward").click()
                        expect(page.locator("#path")).not_to_contain_text("Test "+str(width))
                        page.locator("#folder-filter").fill("Test "+str(width))
                        expect(page.locator("#folders button")).to_have_count(1)
                        page.locator("#folder-filter").fill("")
                        page.locator("#tiles").click()
                        page.locator("#split").click()
                        page.locator("#second-folders button").filter(has_text="Test "+str(width)).click()
                        expect(page.locator("#second-path")).to_contain_text("Test "+str(width))
                        expect(page.locator("#path")).not_to_contain_text("Test "+str(width))
                        expect(page.locator("#swap")).to_be_enabled()
                        capture("41-split-browser",".explorer")
                        page.locator("#swap").click()
                        expect(page.locator("#path")).to_contain_text("Test "+str(width))
                        page.locator("#up").click()
                        page.locator("#split").click()
                        page.locator("#tiles").click()
                        page.locator("#return-folder").click()
                        expect(page.locator("#import-name")).to_have_value("Keep this")
                        page.evaluate("window.scrollTo(0,0)")
                        capture("37-import-workspace")
                        page.get_by_label("New import folder").fill("Archive "+str(width))
                        page.get_by_role("button",name="Browse approved contents").click()
                        page.locator("#selection li").first.wait_for()
                        page.locator("#selection button").first.click()
                        expect(page.locator("#source-path button")).to_have_count(2)
                        page.locator("#source-filter").fill("does-not-exist")
                        expect(page.locator("#selection input")).to_have_count(0)
                        page.locator("#source-path button").first.click()
                        expect(page.locator("#source-filter")).to_have_value("")
                        capture("07-import-selection","#import-panel")
                        page.get_by_role("button",name="Preview import").click()
                        expect(page.locator("#start")).to_be_enabled()
                        capture("08-import-preflight","#import-panel")
                        def submit(button,path):
                            # Track the exact submitted ID, never a previous completed job.
                            with page.expect_response(lambda r:r.url==origin+path and r.request.method=="POST") as response:
                                page.get_by_role("button",name=button,exact=True).click()
                            result=response.value
                            assert result.status==202,result.text()
                            job=result.json()["job"]
                            completed=page.locator(f'#jobs li[data-job-id="{job}"][data-state="completed"]')
                            completed.wait_for(timeout=30000)
                            return job,completed
                        job,completed=submit("Start verified import","/api/imports")
                        completed.get_by_role("button",name="View report",exact=True).click()
                        expect(page.locator("#report-summary dd").first).to_have_text("completed",timeout=15000)
                        page.locator("#report-summary dd").filter(has_text="Archive "+str(width)).wait_for(timeout=15000)
                        capture("09-import-report","#report-panel")
                        page.get_by_role("button",name="Close report",exact=True).click()
                        # A reload is a genuine browser reconnection, with server-owned results.
                        page.reload()
                        page.locator(f'#jobs li[data-job-id="{job}"][data-state="completed"]').wait_for(timeout=15000)
                        expect(page.locator("#cpu")).not_to_have_value("",timeout=15000)
                        navigate(page,"settings-panel")
                        page.get_by_label("Resource profile").select_option("Custom")
                        page.get_by_label("Concurrent jobs").fill("2")
                        page.get_by_role("button",name="Save performance settings").click()
                        page.get_by_text("Performance settings saved.",exact=False).wait_for(timeout=15000)
                        capture("10-performance","#settings-panel")
                        page.locator("#activation-status").filter(has_text="disabled").wait_for(timeout=15000)
                        page.get_by_label("Request live USB access").check()
                        page.get_by_role("button",name="Save activation setting").click()
                        expect(page.locator("#activation-status")).to_contain_text("pending qualification")
                        capture("11-manual-activation","#activation-panel")
                        navigate(page,"diagnostics-panel")
                        capture("12-diagnostics","#diagnostics-panel")
                        page.locator("#target-qualification summary").click()
                        expect(page.locator("#target-decision")).to_have_text("Not approved for original drives")
                        expect(page.locator("#target-checks li")).to_have_count(12)
                        capture("47-target-acceptance","#target-qualification")
                        page.locator("#target-qualification summary").click()
                        navigate(page,"settings-panel")
                        page.get_by_label("Request live USB access").uncheck()
                        page.get_by_role("button",name="Save activation setting").click()
                        expect(page.locator("#activation-status")).to_contain_text("disabled")
                        navigate(page,"image-panel")
                        page.get_by_role("button",name="Allow once").click()
                        expect(page.locator("#image-slot #import-source")).to_be_visible()
                        expect(page.locator("#disk-output")).to_be_hidden()
                        expect(page.locator("#image-next")).to_be_enabled()
                        expect(page.locator("#disk-map")).to_contain_text("Volumes on this source")
                        expect(page.locator("#disk-map")).not_to_contain_text("Whole disk")
                        capture("42-imaging-source","#image-panel")
                        page.locator("#image-next").click()
                        page.get_by_label("New image folder").fill("Image "+str(width))
                        page.locator("#image-back").click()
                        page.locator("#image-next").click()
                        expect(page.locator("#image-name")).to_have_value("Image "+str(width))
                        capture("43-imaging-destination","#image-panel")
                        page.locator("#image-preview").click()
                        expect(page.locator("#disk-review")).to_be_visible()
                        page.locator("#image-edit").click()
                        expect(page.locator("#image-start")).to_be_disabled()
                        page.get_by_role("button",name="Preview image").click()
                        expect(page.locator("#image-start")).to_be_enabled()
                        capture("13-image-preflight","#image-panel")
                        image_job,completed=submit("Start imaging","/api/images")
                        assert "Full coverage and saved SHA-256 verified" in completed.inner_text()
                        completed.get_by_role("button",name="View report",exact=True).click()
                        expect(page.locator("#archive-report")).to_contain_text("Logical image size")
                        expect(page.locator("#archive-report")).to_contain_text("Allocated output space")
                        report=page.locator("#archive-report")
                        logical=report.locator('dt:text-is("Logical image size") + dd').text_content()
                        expect(report.locator('dt:text-is("Readable") + dd')).to_have_text(logical)
                        expect(report.locator('dt:text-is("Allocated output space") + dd')).not_to_have_text("Unknown")
                        expect(report.locator('dt:text-is("Unreadable") + dd')).to_have_text("0 B")
                        expect(report.locator('dt:text-is("Unresolved") + dd')).to_have_text("0 B")
                        if os.environ.get("XEL_NATIVE_IMAGING")=="1":
                            expect(report.locator('dt:text-is("GNU retry passes reserved") + dd')).to_have_text("0 / 0")
                        capture("58-acquisition-report","#archive-report-panel")
                        page.locator("#archive-report-close").click()
                        navigate(page,"library-panel")
                        page.get_by_role("button",name="Refresh library").click()
                        page.locator("#image-library button").filter(has_text="Image "+str(width)).first.wait_for()
                        capture("14-library","#library-panel")
                        page.locator("#image-library button").filter(has_text="Image "+str(width)).first.click()
                        page.locator("#original-label").click()
                        expect(page.locator("#original-slot #import-source")).to_be_visible()
                        expect(page.locator("#resume-options")).to_be_hidden()
                        expect(page.locator("#image-compare")).to_be_visible()
                        capture("40-source-comparison","#image-detail-panel")
                        page.locator("#original-label").click()
                        page.locator("#search-lost").click()
                        expect(page.locator("#recovery-entries")).to_contain_text("OST.TXT")
                        page.locator("#preview-file").click()
                        expect(page.locator("#preview-text")).to_contain_text("Deleted but still recoverable")
                        capture("48-deleted-preview","#image-detail-panel")
                        page.locator("#disk-hex").click()
                        expect(page.locator("#hex-output")).to_contain_text("000000000000")
                        page.locator("#hex-next").click()
                        expect(page.locator("#hex-offset")).to_have_value("512")
                        capture("49-disk-hex","#hex-box")
                        page.locator("#hex-close").click()
                        page.locator("#signature-search").click()
                        expect(page.locator("#scan-state")).to_have_text("Signature search complete",timeout=20000)
                        expect(page.locator("#recovery-entries")).to_contain_text(".pdf")
                        page.locator("#file-view").select_option("grid")
                        page.locator("#file-facets button").filter(has_text="Pictures").click()
                        expect(page.locator("#recovery-entries")).not_to_contain_text(".pdf")
                        page.locator("#preview-file").click()
                        expect(page.locator("#preview-picture")).to_be_visible()
                        page.locator("#select-shown").click()
                        page.locator("#load-thumbs").click()
                        expect(page.locator("#recovery-entries canvas")).to_be_visible()
                        page.locator("#recovery-theme").click()
                        capture("50-signature-grid","#image-detail-panel")
                        page.locator("#recovery-theme").click()
                        page.locator("#review-choice").click()
                        expect(page.locator("#recovery-name")).to_be_focused()
                        page.locator("#recovery-name").fill("Reconstructed "+str(width))
                        _,finished=submit("Start recovery","/api/images/"+image_job+"/recover")
                        expect(finished).to_contain_text("Signature candidate bytes verified")
                        finished.get_by_role("button",name="View report",exact=True).click()
                        expect(page.locator("#recovery-receipt")).to_contain_text("Recovery complete")
                        capture("51-reconstruction-report","#archive-report-panel")
                        page.locator("#archive-report-close").click()
                        page.locator("#return-image").click()
                        page.get_by_role("button",name="Browse image").click()
                        page.locator("#recovery-controls").wait_for(state="visible")
                        page.locator("#result-groups button").filter(has_text="DOCS").click()
                        expect(page.locator("#recovery-entries")).not_to_contain_text("EMPTY")
                        page.locator("#by-type").click()
                        page.locator("#result-groups button").filter(has_text="Documents").click()
                        page.locator("#result-sort").select_option("size")
                        page.locator("#recovery-entries button").filter(has_text="HELLO.TXT").click()
                        expect(page.locator("#file-details")).to_contain_text("HELLO.TXT")
                        page.locator("#select-shown").click()
                        expect(page.locator("#recover-all")).not_to_be_checked()
                        expect(page.locator("#recovery-scope")).to_contain_text("1 selected")
                        capture("44-recovery-file-types","#recovery-controls")
                        page.locator("#clear-filters").click()
                        expect(page.locator("#recovery-scope")).to_contain_text("1 selected")
                        page.locator("#clear-choice").click()
                        expect(page.locator("#recover-start")).to_be_disabled()
                        page.locator("#by-path").click()
                        page.locator("#all-choice").evaluate("el => el.scrollIntoView({block:'center'})")
                        page.locator("#all-choice").click()
                        expect(page.locator("#recover-all")).to_be_checked()
                        page.get_by_label("Search image paths").fill("HELLO")
                        expect(page.locator("#recovery-entries")).to_contain_text("HELLO.TXT")
                        expect(page.locator("#recovery-entries")).not_to_contain_text("EMPTY")
                        expect(page.locator("#recovery-scope")).to_contain_text("hidden by search")
                        page.get_by_label("Saved search name").fill("Run 21 HELLO "+str(width))
                        page.get_by_role("button",name="Save search",exact=True).click()
                        expect(page.locator("#catalog-sessions")).to_contain_text("Run 21 HELLO "+str(width))
                        page.get_by_label("Search image paths").fill("")
                        page.locator("#catalog-sessions").select_option(label="Run 21 HELLO "+str(width))
                        page.get_by_role("button",name="Load",exact=True).click()
                        expect(page.get_by_label("Search image paths")).to_have_value("HELLO")
                        capture("59-saved-recovery-search","#recovery-controls")
                        page.locator("#recovery-name").fill("Do not start")
                        page.once("dialog",lambda dialog:dialog.dismiss())
                        page.locator("#recover-start").click()
                        expect(page.locator("#recovery-controls")).to_be_visible()
                        page.locator("#recover-all").evaluate("el => el.scrollIntoView({block:'center'})")
                        page.locator("#recover-all").uncheck()
                        expect(page.locator("#recover-start")).to_be_disabled()
                        page.locator("#recovery-entries input").first.check()
                        expect(page.locator("#recovery-scope")).to_contain_text("1 selected")
                        page.locator("#recovery-search").fill("EMPTY")
                        expect(page.locator("#recovery-scope")).to_contain_text("outside this page")
                        page.locator("#recovery-search").fill("HELLO")
                        capture("38-filtered-selection","#recovery-controls")
                        page.locator("#all-choice").evaluate("el => el.scrollIntoView({block:'center'})")
                        page.locator("#all-choice").click()
                        expect(page.locator("#recover-all")).to_be_checked()
                        page.get_by_label("Search image paths").fill("")
                        capture("15-image-extraction","#image-detail-panel")
                        page.get_by_role("combobox",name="Recovery method",exact=True).select_option("metadata")
                        page.get_by_label("New recovery folder").fill("Recovered "+str(width))
                        capture("16-metadata-recovery","#image-detail-panel")
                        recovery_job,completed=submit("Start recovery","/api/images/"+image_job+"/recover")
                        assert "Selected fixture output verified" in completed.inner_text()
                        completed.get_by_role("button",name="View report",exact=True).click()
                        expect(page.locator("#archive-report")).to_contain_text("completed")
                        capture("17-recovery-report","#archive-report-panel")
                        page.locator("#archive-report-close").click()
                        page.locator("#return-image").click()
                        page.get_by_role("combobox",name="Recovery method",exact=True).select_option("deep")
                        capture("18-signature-recovery","#image-detail-panel")
                        page.locator("#sig-pdf").uncheck()
                        page.locator("#sig-png").uncheck()
                        expect(page.locator("#recover-start")).to_be_disabled()
                        page.locator("#sig-pdf").check()
                        expect(page.locator("#recover-start")).to_be_enabled()
                        page.get_by_role("combobox",name="Recovery method",exact=True).select_option("metadata")
                        # Schedule an independent scan far in the future, then cancel from the queue.
                        page.get_by_label("New recovery folder").fill("Scheduled "+str(width))
                        page.locator("#schedule-box summary").click()
                        page.get_by_label("Schedule recovery (optional local time)").fill("2099-01-01T12:00")
                        with page.expect_response(lambda r:r.url==origin+"/api/images/"+image_job+"/recover" and r.request.method=="POST") as response:
                            page.get_by_role("button",name="Start recovery",exact=True).click()
                        scheduled=response.value
                        assert scheduled.status==202,scheduled.text()
                        sid=scheduled.json()["job"]
                        queued=page.locator(f'#jobs li[data-job-id="{sid}"][data-state="queued"]')
                        queued.wait_for(timeout=15000)
                        page.locator("#job-filter").select_option("active")
                        pause=queued.get_by_role("button",name="Pause",exact=True)
                        pause.focus()
                        with page.expect_response(lambda r:r.url==origin+"/api/performance",timeout=10000):
                            pass
                        expect(pause).to_be_focused()
                        expect(page.locator("#job-notice")).to_contain_text("Recovery queued")
                        expect(page.locator("#feedback")).to_be_hidden()
                        expect(page.locator("#running-list")).to_contain_text("Scheduled "+str(width))
                        capture("39-active-jobs")
                        capture("19-queue-and-scheduling","#history-panel")
                        page.once("dialog",lambda dialog:dialog.accept())
                        queued.get_by_role("button",name="Cancel",exact=True).click()
                        page.locator("#job-filter").select_option("all")
                        page.locator(f'#jobs li[data-job-id="{sid}"][data-state="cancelled"]').wait_for(timeout=15000)
                        capture("20-history","#history-panel")
                        navigate(page,"reports-start")
                        capture("reports-start")
                        page.locator('[data-reports="all"]').click()
                        expect(page.locator("#history-search")).to_be_focused()
                        navigate(page,"recover-home")
                        capture("recover-home")
                        page.locator('#recover-home a[href="#library-panel"]').click()
                        expect(page.locator("#library-panel")).to_be_visible()
                        navigate(page,"history-panel")
                        page.get_by_label("Search retained history").fill(recovery_job)
                        page.locator("#history-search-form").get_by_role("button",name="Search",exact=True).click()
                        expect(page.locator(f'#jobs li[data-job-id="{recovery_job}"]')).to_be_visible()
                        page.locator("#notifications-box summary").click()
                        expect(page.locator("#notifications")).to_contain_text("completed")
                        capture("60-history-search-notifications","#history-panel")
                        page.locator("#history-search-clear").click()
                        navigate(page,"registry-panel")
                        page.get_by_role("button",name="Refresh registry").click()
                        page.locator("#registry li").first.wait_for()
                        page.get_by_label("Reader label").fill("Archive reader "+str(width))
                        page.get_by_role("button",name="Save label").click()
                        expect(page.locator("#registry-feedback")).to_contain_text("Label saved")
                        expect(page.locator("#registry")).to_contain_text("Archive reader "+str(width))
                        capture("21-device-registry","#registry-panel")
                        navigate(page,"import-panel")
                        has_native=page.locator("#native-source").is_visible()
                        if has_native:
                            page.get_by_role("button",name="Load real filesystem sample").click()
                            expect(page.locator("#import-source")).not_to_have_value("")
                            expect(page.locator("#device-info")).to_contain_text("Sealed native image fixture")
                            page.get_by_role("button",name="Allow once",exact=True).click()
                            page.get_by_role("button",name="Browse approved contents").click()
                            expect(page.locator("#selection")).to_contain_text("HELLO.TXT",timeout=20000)
                            expect(page.locator("#volumes")).to_contain_text("fat16")
                            page.get_by_label("New import folder").fill("Native archive "+str(width))
                            page.get_by_role("button",name="Preview import").click()
                            expect(page.locator("#start")).to_be_enabled(timeout=20000)
                            capture("26-native-import-preview","#import-panel")
                            native_job,completed=submit("Start verified import","/api/imports")
                            completed.get_by_role("button",name="View report",exact=True).click()
                            expect(page.locator("#report-summary")).to_contain_text("completed")
                            capture("27-native-import-report","#report-panel")
                            page.get_by_role("button",name="Close report",exact=True).click()
                            assert (root/("Native archive "+str(width))/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
                            print(f"PASS: native file import from actual sealed FAT image at {width}x{height}")
                        navigate(page,"destinations")
                        review=page.locator("#access-pending li").filter(has=page.get_by_text("review-fixture: "+str(root),exact=True)).first
                        denied=page.locator("#access-pending li").filter(has=page.get_by_text("review-fixture: "+str(unregistered),exact=True))
                        expect(denied.get_by_label("Approve exact registered root")).to_be_disabled()
                        expect(denied.get_by_label("Approve exact registered root").locator("option")).to_have_count(1)
                        expect(denied.get_by_role("button",name="Approve",exact=True)).to_be_disabled()
                        review.get_by_label("Approve exact registered root").select_option("demo")
                        assert review.get_by_role("button",name="Approve",exact=True).evaluate("(b) => b.offsetHeight >= 44 && b.scrollWidth <= b.clientWidth")
                        capture("28-destination-review",'.panel:has(h2:text-is("Authorized destinations"))')
                        review.get_by_role("button",name="Approve",exact=True).click()
                        expect(page.locator("#access-grants")).to_contain_text("review-fixture")
                        print(f"PASS: independent registered-root approval at {width}x{height}")
                        navigate(page,"library-panel")
                        page.locator("#register-box summary").click()
                        page.get_by_label("Image filename").fill(f"saved-{width}.img")
                        page.get_by_label("Image label").fill(f"Saved native {width}")
                        page.get_by_label("Tags (comma-separated)").fill("native, test")
                        with page.expect_response(lambda r:r.url==origin+"/api/images/register-job" and r.request.method=="POST") as response:
                            page.get_by_role("button",name="Register image",exact=True).click()
                        result=response.value;assert result.status==202,result.text()
                        reg=result.json();rid=reg["job"];iid=reg["image"]
                        page.locator(f'#jobs li[data-job-id="{rid}"][data-state="completed"]').wait_for(timeout=30000)
                        navigate(page,"library-panel")
                        page.get_by_role("button",name="Refresh library").click()
                        page.locator("#image-library button").filter(has_text=f"Saved native {width}").click()
                        capture("29-registered-image","#image-detail-panel")
                        page.locator("#disk-tools summary").click()
                        verify_job,completed=submit("Verify saved checksum",f"/api/images/{iid}/verify-job")
                        completed.get_by_role("button",name="View report",exact=True).click()
                        expect(page.locator("#archive-report")).to_contain_text("Saved SHA-256 matches")
                        capture("30-image-verify-report","#archive-report-panel")
                        page.locator("#archive-report-close").click()
                        page.locator("#return-image").click()
                        if has_native:
                            page.get_by_role("button",name="Browse image").click()
                            expect(page.locator("#recovery-entries")).to_contain_text("HELLO.TXT",timeout=20000)
                            expect(page.locator("#recovery-mode option[value=deep]")).to_have_attribute("disabled","")
                            expect(page.get_by_label("Schedule recovery (optional local time)")).to_have_value("")
                            expect(page.get_by_label("New recovery folder")).to_have_value("")
                            capture("31-native-saved-tree","#image-detail-panel")
                            page.get_by_role("combobox",name="Recovery method",exact=True).select_option("metadata")
                            expect(page.locator("#recovery-entries")).to_contain_text("OST.TXT",timeout=20000)
                            page.get_by_label("New recovery folder").fill("Native deleted "+str(width))
                            capture("32-native-deleted-preview","#image-detail-panel")
                            k,done=submit("Start recovery",f"/api/images/{iid}/recover")
                            done.get_by_role("button",name="View report",exact=True).click()
                            expect(page.locator("#archive-report")).to_contain_text("Selected sealed saved-image")
                            capture("33-native-deleted-report","#archive-report-panel")
                            page.locator("#archive-report-close").click()
                            assert any(p.read_bytes()==b"Deleted but still recoverable on fixture-b\n" for p in (root/("Native deleted "+str(width))).rglob("*.TXT"))
                            print(f"PASS: registered, queued verification, native detached FAT tree and deleted recovery at {width}x{height}")
                        navigate(page,"library-panel")
                        page.get_by_label("Image filename").fill(f"large-{width}.img")
                        page.get_by_label("Image label").fill(f"Large geometry {width}")
                        page.get_by_label("Logical sector size").select_option("4096")
                        large_job,done=submit("Register image","/api/images/register-job")
                        navigate(page,"library-panel")
                        # Deterministically reproduce the real stale list race:
                        # registration finished, but a delayed library response
                        # still reports indexing. The exact click-time request
                        # must remain the genuine, unmodified server response.
                        import re
                        stale_url=re.compile(re.escape(origin)+r"/api/images\?.*")
                        def stale_geometry(route):
                            response=route.fetch();data=response.json()
                            for row in data["images"]:
                                if row["label"]==f"Large geometry {width}":
                                    row.update(status="indexing",availability={"eligible":False,"state":"incomplete or unindexed"})
                            route.fulfill(response=response,json=data)
                        page.route(stale_url,stale_geometry)
                        try:
                            page.get_by_role("button",name="Refresh library").click()
                            item=page.locator("#image-library button").filter(has_text=f"Large geometry {width}")
                            expect(item).to_contain_text("incomplete or unindexed")
                            item.click()
                            expect(page.locator("#image-title")).to_contain_text(f"Large geometry {width}")
                            expect(page.get_by_role("button",name="Browse image")).to_be_enabled()
                        finally:page.unroute(stale_url,stale_geometry)
                        page.get_by_role("button",name="Browse image").click()
                        expect(page.locator("#scan-state")).to_have_text("File listing unavailable")
                        if has_native:
                            expect(page.locator("#image-partitions")).to_contain_text("No directory could be opened")
                        else:
                            expect(page.locator("#image-partitions")).to_contain_text("file reader is missing")
                        expect(page.locator("#scan-progress")).to_be_hidden()
                        expect(page.locator("#image-partitions")).to_contain_text("Partition geometry only")
                        expect(page.locator("#recovery-controls")).to_be_hidden()
                        capture("34-large-image-geometry","#image-detail-panel")
                        navigate(page,"library-panel")
                        page.get_by_label("Logical sector size").select_option("512")
                        if has_native:
                            page.get_by_label("Image filename").fill(f"large-native-{width}.img")
                            page.get_by_label("Image label").fill(f"Large native {width}")
                            with page.expect_response(lambda r:r.url==origin+"/api/images/register-job" and r.request.method=="POST") as response:
                                page.get_by_role("button",name="Register image",exact=True).click()
                            result=response.value;assert result.status==202,result.text();reg=result.json()
                            page.locator(f'#jobs li[data-job-id="{reg["job"]}"][data-state="completed"]').wait_for(timeout=45000)
                            navigate(page,"library-panel")
                            page.get_by_role("button",name="Refresh library").click()
                            page.locator("#image-library button").filter(has_text=f"Large native {width}").click()
                            page.get_by_role("button",name="Browse image").click()
                            expect(page.locator("#image-partitions")).to_contain_text("Verified chunk-stream",timeout=30000)
                            expect(page.locator("#image-partitions")).to_contain_text("Catalog-verified chunk stream")
                            expect(page.locator("#recovery-entries")).to_contain_text("HELLO.TXT")
                            capture("35-large-verified-native-tree","#image-detail-panel")
                            page.get_by_label("New recovery folder").fill("Large native recovered "+str(width))
                            _,completed=submit("Start recovery",f'/api/images/{reg["image"]}/recover')
                            completed.get_by_role("button",name="View report",exact=True).click()
                            expect(page.locator("#archive-report")).to_contain_text("Selected verified chunk-stream")
                            capture("36-large-verified-recovery-report","#archive-report-panel")
                            assert (root/("Large native recovered "+str(width))/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-b\n"
                            page.locator("#archive-report-close").click()
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        assert not errors and not external,(errors,external)
                        page.get_by_role("button",name="Sign out").click()
                        page.get_by_role("heading",name="Sign in").wait_for()
                        # The approved operator may use the granted archive but
                        # must not change server-wide safety/resource settings.
                        page.get_by_label("Username").fill("review-fixture")
                        page.get_by_label("Password").fill(password)
                        page.get_by_role("button",name="Sign in").click()
                        navigate(page,"settings-panel")
                        expect(page.locator("#settings-role-note")).to_be_visible()
                        for control in page.locator("#performance-form input,#performance-form select,#performance-form button").all():
                            expect(control).to_be_disabled()
                        expect(page.locator("#activation-request")).to_be_disabled()
                        expect(page.locator("#activation-save")).to_be_disabled()
                        navigate(page,"import-panel")
                        page.get_by_text("Schedule and free space",exact=True).click()
                        expect(page.locator("#floor")).to_be_disabled()
                        expect(page.locator("#save-floor")).to_be_disabled()
                        navigate(page,"destinations")
                        expect(page.locator("#access-review")).to_be_hidden()
                        expect(page.locator("#access-requests")).to_contain_text("approve")
                        page.get_by_role("button",name="Sign out").click()
                        page.get_by_role("heading",name="Sign in").wait_for()
                        print(f"PASS: ordinary-operator settings read-only and exact-root review {width}x{height}")
                        context.close()
                        print(f"PASS: {width}x{height}, sign-in, folder, sample, exact-job import, reconnect, resource settings, image, recovery, schedule/cancel, sign-out; no external requests")
                finally:browser.close()
        finally:
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
            process.stderr.close()
        if "--https-only" not in sys.argv:
            if os.environ.get("XEL_PREFLIGHT_ONLY"):return
            cstate=base/"c-state";cdb=Database(cstate)
            with cdb.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'xel',?)",(password_hash(password),))
                conn.execute("INSERT INTO user_roles VALUES(1,'admin')")
            cprocess=subprocess.Popen([sys.executable,"-m","xel_importer","--state",str(cstate),"serve","--mode","C","--origin",origin,"--cert",str(cert),"--key",str(key)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
            try:
                with httpx.Client(verify=ctx,trust_env=False) as client:
                    for _ in range(100):
                        try:
                            if client.get(origin+"/").status_code==200:break
                        except httpx.TransportError:pass
                        time.sleep(.1)
                    else:raise RuntimeError("C HTTPS server did not start")
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True,args=["--no-sandbox"],**({"executable_path":os.environ["CHROMIUM"]} if os.environ.get("CHROMIUM") else {}))
                    try:
                        for width,height in [(1280,900),(390,844)]:
                            context=browser.new_context(viewport={"width":width,"height":height},ignore_https_errors=True,reduced_motion="reduce")
                            page=context.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                            page.goto(origin)
                            page.get_by_label("Password").fill(password)
                            page.get_by_role("button",name="Sign in").click()
                            navigate(page,"registry-panel")
                            page.get_by_role("heading",name="Device registry").wait_for()
                            expect(page.locator("#physical-inventory-status")).to_contain_text("No trusted guest controller policy configured")
                            expect(page.locator("#physical-inventory-status")).to_contain_text("Guest authority: disconnected")
                            expect(page.locator("#registry-save")).to_be_disabled()
                            expect(page.locator("#import-nav")).to_be_hidden()
                            expect(page.locator("#import-panel")).to_be_hidden()
                            navigate(page,"settings-panel")
                            page.get_by_label("Request live USB access").check()
                            page.get_by_role("button",name="Save activation setting").click()
                            expect(page.locator("#activation-status")).to_contain_text("pending qualification")
                            expect(page.locator("#activation-checks")).to_contain_text("POLICY_NOT_CONFIGURED")
                            if screenshot_dir:
                                for name,selector in [("22-c-registry-blocked","#registry-panel"),("23-c-activation-blocked","#activation-panel")]:
                                    navigate(page,"registry-panel" if "registry" in selector else "settings-panel")
                                    capture_panel(page,selector,screenshot_dir/f"{width}-{name}.png")
                                    print(f"Screenshot: {width}-{name}.png")
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                            assert not errors,errors
                            context.close()
                            print(f"PASS: C metadata-only mode {width}x{height}, blocked inventory, disabled label control, manual activation cannot bypass gate")
                    finally:browser.close()
            finally:
                cprocess.terminate()
                try:cprocess.wait(timeout=5)
                except subprocess.TimeoutExpired:cprocess.kill();cprocess.wait()
                cprocess.stderr.close()
            # Same real application and HTTPS, but generated sysfs fixture in
            # this test-only child; never install a policy or attach hardware.
            fstate=base/"c-fixture-state";fdb=Database(fstate)
            with fdb.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'xel',?)",(password_hash(password),))
                conn.execute("INSERT INTO user_roles VALUES(1,'admin')")
            fixture_process=subprocess.Popen([sys.executable,str(Path(__file__).with_name("c_browser_fixture.py")),str(base/"guest-fixture"),"--state",str(fstate),"serve","--mode","C","--origin",origin,"--cert",str(cert),"--key",str(key)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
            try:
                with httpx.Client(verify=ctx,trust_env=False) as client:
                    for _ in range(100):
                        try:
                            if client.get(origin+"/").status_code==200:break
                        except httpx.TransportError:pass
                        time.sleep(.1)
                    else:raise RuntimeError("C fixture HTTPS server did not start")
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True,args=["--no-sandbox"],**({"executable_path":os.environ["CHROMIUM"]} if os.environ.get("CHROMIUM") else {}))
                    try:
                        for width,height in [(1280,900),(390,844)]:
                            context=browser.new_context(viewport={"width":width,"height":height},ignore_https_errors=True,reduced_motion="reduce")
                            page=context.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                            page.goto(origin)
                            page.get_by_label("Password").fill(password)
                            page.get_by_role("button",name="Sign in").click()
                            navigate(page,"registry-panel")
                            expect(page.locator("#physical-candidates")).to_contain_text("Fixture disk")
                            expect(page.locator("#physical-candidates")).to_contain_text("SMART health: unknown")
                            expect(page.locator("#physical-candidates")).to_contain_text("prefer imaging first")
                            expect(page.locator("#physical-inventory-status")).to_contain_text("Guest authority: disposable qualification")
                            expect(page.locator("#physical-candidates")).to_contain_text("Target protection and acquisition remain unqualified")
                            page.get_by_role("button",name="Record approval intent").click()
                            expect(page.locator("#physical-candidates")).to_contain_text("once")
                            expect(page.get_by_role("button",name="Record approval intent")).to_be_disabled()
                            page.get_by_role("button",name="Revoke intent").click()
                            expect(page.get_by_role("button",name="Record approval intent")).to_be_enabled()
                            page.get_by_role("button",name="Record approval intent").click()
                            expect(page.get_by_role("button",name="Record approval intent")).to_be_disabled()
                            if screenshot_dir:
                                capture_panel(page,"#registry-panel",screenshot_dir/f"{width}-24-c-fixture-intent.png")
                                print(f"Screenshot: {width}-24-c-fixture-intent.png")
                            page.get_by_role("button",name="Block connection",exact=True).click()
                            expect(page.locator("#physical-candidates")).to_contain_text("blocked")
                            expect(page.get_by_role("button",name="Unblock connection",exact=True)).to_be_enabled()
                            if screenshot_dir:
                                capture_panel(page,"#registry-panel",screenshot_dir/f"{width}-25-c-fixture-blocked.png")
                                print(f"Screenshot: {width}-25-c-fixture-blocked.png")
                            page.get_by_role("button",name="Unblock connection",exact=True).click()
                            expect(page.get_by_role("button",name="Record approval intent")).to_be_enabled()
                            expect(page.locator("#import-panel")).to_be_hidden()
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                            assert not errors,errors
                            context.close()
                            print(f"PASS: C generated-sysfs browser fixture {width}x{height}, metadata, intent, block, unblock, physical import still disabled")
                    finally:browser.close()
            finally:
                fixture_process.terminate()
                try:fixture_process.wait(timeout=5)
                except subprocess.TimeoutExpired:fixture_process.kill();fixture_process.wait()
                fixture_process.stderr.close()
            # D+ actual disconnected web mode, then generated healthy status.
            # Both must leave physical jobs and manual activation disabled.
            for simulated in (False, True):
                dstate=base/("dplus-fixture-state" if simulated else "dplus-state")
                ddb=Database(dstate)
                with ddb.connect() as conn:
                    conn.execute("INSERT INTO users VALUES(1,'xel',?)",(password_hash(password),))
                    conn.execute("INSERT INTO user_roles VALUES(1,'admin')")
                entry=[str(Path(__file__).with_name("dplus_browser_fixture.py"))] if simulated else ["-m","xel_importer"]
                dprocess=subprocess.Popen([sys.executable,*entry,"--state",str(dstate),"serve","--mode","D+","--origin",origin,"--cert",str(cert),"--key",str(key)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
                try:
                    with httpx.Client(verify=ctx,trust_env=False) as client:
                        for _ in range(100):
                            try:
                                if client.get(origin+"/").status_code==200:break
                            except httpx.TransportError:pass
                            time.sleep(.1)
                        else:raise RuntimeError("D+ HTTPS server did not start")
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(headless=True,args=["--no-sandbox"],**({"executable_path":os.environ["CHROMIUM"]} if os.environ.get("CHROMIUM") else {}))
                        try:
                            for width,height in [(1280,900),(390,844)]:
                                context=browser.new_context(viewport={"width":width,"height":height},ignore_https_errors=True,reduced_motion="reduce")
                                page=context.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                                page.goto(origin)
                                page.get_by_label("Password").fill(password)
                                page.get_by_role("button",name="Sign in").click()
                                navigate(page,"settings-panel")
                                expect(page.locator("#import-nav")).to_be_hidden()
                                expect(page.locator("#devices-nav")).to_be_hidden()
                                expect(page.get_by_label("Request live USB access")).to_be_hidden()
                                expect(page.get_by_role("button",name="Save activation setting")).to_be_hidden()
                                toggle=page.get_by_role("button",name="Enable D+")
                                expect(toggle).to_be_visible()
                                if simulated and width==390:
                                    # Reproduce the actual refresh/navigation race: hold
                                    # the real diagnostics response while opening the menu.
                                    # Refresh must not close an already open mobile menu.
                                    held=[];endpoint=origin+"/api/diagnostics"
                                    def hold_diagnostics(route):
                                        held.append((route,route.fetch()))
                                    page.route(endpoint,hold_diagnostics)
                                    try:
                                        toggle.click()
                                        deadline=time.monotonic()+15
                                        while not held and time.monotonic()<deadline:page.wait_for_timeout(25)
                                        assert len(held)==1,"Activation diagnostics did not reach refresh"
                                        page.locator("#menu").click()
                                        expect(page.locator("#sections")).to_be_visible()
                                        route,response=held.pop()
                                        route.fulfill(response=response)
                                        expect(page.locator("#message")).to_have_text("D+ helper unavailable; source release is not verified.")
                                        expect(page.locator("#sections")).to_be_visible()
                                        expect(page.locator("#menu")).to_have_attribute("aria-expanded","true")
                                    finally:
                                        for route,response in held:route.fulfill(response=response)
                                        page.unroute(endpoint,hold_diagnostics)
                                else:toggle.click()
                                expect(page.locator("#activation-status")).to_contain_text("unavailable · D+ manager unavailable; source release is not verified.")
                                expect(toggle).to_have_text("Enable D+")
                                expect(page.locator("#activation-checks")).to_contain_text("D+ helper manager: unavailable. Authority: "+("disposable-qualification" if simulated else "unavailable")+".")
                                if screenshot_dir and not simulated:
                                    capture_panel(page,"#activation-panel",screenshot_dir/f"{width}-52-dplus-activation-blocked.png")
                                    print(f"Screenshot: {width}-52-dplus-activation-blocked.png")
                                navigate(page,"diagnostics-panel")
                                expect(page.locator("#diagnostics-summary")).to_contain_text("D+ authority")
                                expect(page.locator("#diagnostics-summary")).to_contain_text("Private disposable lab only; unavailable for live USB")
                                expect(page.locator("#diagnostics-summary")).to_contain_text("Reviewed disposable descriptor only; live USB imaging blocked")
                                expect(page.locator("#diagnostics-summary")).to_contain_text("disposable-qualification" if simulated else "unavailable")
                                expect(page.locator("#target-decision")).to_contain_text("Not approved for original drives")
                                if screenshot_dir and simulated:
                                    capture_panel(page,"#diagnostics-panel",screenshot_dir/f"{width}-53-dplus-helper-fixture.png")
                                    print(f"Screenshot: {width}-53-dplus-helper-fixture.png")
                                assert not errors,errors
                                context.close()
                                print(f"PASS: D+ {'generated helper health' if simulated else 'disconnected'} {width}x{height}, physical jobs blocked")
                        finally:browser.close()
                finally:
                    dprocess.terminate()
                    try:dprocess.wait(timeout=5)
                    except subprocess.TimeoutExpired:dprocess.kill();dprocess.wait()
                    dprocess.stderr.close()
if __name__=="__main__":
    main()

