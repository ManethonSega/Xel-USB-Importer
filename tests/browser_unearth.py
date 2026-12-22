"""Actual HTTPS browser wiring against the pinned hosted TSK/Unearth worker."""
import bz2
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import ssl

import httpx
from playwright.sync_api import sync_playwright, expect
from browser_smoke import navigate, openssl
from qualify_large_unearth import ARCHIVE_SHA, IMAGE_SHA, EXPECTED_SHA, sha
from xel_importer.auth import password_hash
from xel_importer.db import Database

def main(archive, evidence):
    assert sha(archive)==ARCHIVE_SHA
    evidence.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="xel-unearth-browser-") as work:
        base=Path(work);state=base/"state";db=Database(state)
        root=state/"demo-archive";root.mkdir();st=root.stat()
        password="browser-only-fixture-password"
        for width in (1280,390):
            path=root/f"nist-{width}.dd"
            size=0;h=hashlib.sha256()
            with bz2.open(archive,"rb") as src,path.open("xb") as dst:
                for data in iter(lambda:src.read(4*1024**2),b""):
                    size+=len(data);assert size<=1073742336
                    h.update(data)
                    if data.count(0)!=len(data):dst.write(data)
                    else:dst.seek(len(data),1)
                dst.truncate(size)
            assert size==1073742336 and h.hexdigest()==IMAGE_SHA and sha(path)==IMAGE_SHA
            path.chmod(0o400)
        with db.connect() as conn:
            conn.execute("INSERT INTO users VALUES (1,'xel',?)",(password_hash(password),))
            conn.execute("INSERT INTO roots VALUES ('demo','Synthetic archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'demo')")
            conn.execute("INSERT INTO user_roles VALUES(1,'admin')")
            conn.execute("UPDATE import_settings SET min_free_bytes=0")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        origin=f"https://127.0.0.1:{port}"
        ca,ca_key,cert,key,csr=[base/n for n in ("ca.crt","ca.key","tls.crt","tls.key","tls.csr")]
        openssl("req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=Xel Test CA",
                "-addext","basicConstraints=critical,CA:TRUE","-keyout",str(ca_key),"-out",str(ca))
        openssl("req","-newkey","rsa:2048","-nodes","-subj","/CN=127.0.0.1","-keyout",str(key),"-out",str(csr))
        ext=base/"ext.cnf";ext.write_text("subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
        openssl("x509","-req","-in",str(csr),"-CA",str(ca),"-CAkey",str(ca_key),"-CAcreateserial","-days","1","-extfile",str(ext),"-out",str(cert))
        with (base/"server.log").open("w+") as log:
            process=subprocess.Popen([sys.executable,"-m","xel_importer","--state",str(state),"serve","--origin",origin,"--cert",str(cert),"--key",str(key)],stdout=log,stderr=log,text=True)
            try:
                ctx=ssl.create_default_context(cafile=str(ca))
                with httpx.Client(verify=ctx,trust_env=False) as client:
                    for _ in range(100):
                        try:
                            assert client.get(origin+"/").status_code==200
                            break
                        except httpx.TransportError:time.sleep(.1)
                    else:raise RuntimeError("HTTPS server did not start")
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True,args=["--no-sandbox"])
                    try:
                        for width,height in ((1280,900),(390,844)):
                            context=browser.new_context(viewport={"width":width,"height":height},ignore_https_errors=True)
                            page=context.new_page();errors=[];external=[]
                            page.on("pageerror",lambda e:errors.append(str(e)))
                            def route_handler(route):
                                if route.request.url.startswith(origin+"/"):route.continue_()
                                else:external.append(route.request.url);route.abort()
                            page.route("**/*",route_handler)
                            page.goto(origin)
                            page.get_by_label("Password").fill(password)
                            page.get_by_role("button",name="Sign in").click()
                            page.get_by_role("heading",name="USB archive dashboard").wait_for()
                            navigate(page,"library-panel")
                            page.locator("#register-box summary").click()
                            expect(page.get_by_label("Image filename")).to_be_visible()
                            page.get_by_label("Image filename").fill(f"nist-{width}.dd")
                            page.get_by_label("Image label").fill(f"NIST Unearth {width}")
                            with page.expect_response(lambda r:r.url==origin+"/api/images/register-job" and r.request.method=="POST") as response:
                                page.get_by_role("button",name="Register image",exact=True).click()
                            result=response.value;assert result.status==202,result.text();reg=result.json()
                            page.locator(f'#jobs li[data-job-id="{reg["job"]}"][data-state="completed"]').wait_for(timeout=120000)
                            navigate(page,"library-panel")
                            page.get_by_role("button",name="Refresh library").click()
                            page.locator("#image-library button").filter(has_text=f"NIST Unearth {width}").click()
                            expect(page.locator("#unearth-search")).to_be_enabled()
                            page.locator("#unearth-options summary").click()
                            expect(page.locator("#unearth-inspection")).not_to_be_checked()
                            reference=f"Botein.txt:712:{EXPECTED_SHA}"
                            if width==390:page.locator("#unearth-references").fill(reference)
                            else:expect(page.locator("#unearth-references")).to_have_value("")
                            endpoint=origin+f'/api/images/{reg["image"]}/search/start-unearth'
                            with page.expect_response(endpoint) as response:
                                page.locator("#unearth-search").click()
                            result=response.value;assert result.ok,result.text()
                            assert result.request.post_data_json==dict(references=[reference] if width==390 else [],inspection=False)
                            expect(page.locator("#scan-state")).to_have_text("Unearth candidate search complete",timeout=120000)
                            expect(page.locator("#scan-stats")).to_contain_text("No inspection opt-in")
                            if width==390:
                                expect(page.locator("#scan-stats")).to_contain_text("1 references")
                                # Check actual status response rather than assume a flattened file tree.
                                status=page.request.post(origin+f'/api/images/{reg["image"]}/search/status',data={},headers={"Origin":origin,"X-Xel-Request":"1"})
                                assert status.ok,status.text()
                                candidate,=[e for e in status.json()["entries"] if e["path"][-1]=="Botein.txt"]
                                assert candidate["candidate_method"]=="content-correlated" and candidate["sha256"]==EXPECTED_SHA
                            else:
                                expect(page.locator("#scan-stats")).to_contain_text("0 references")
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                            page.screenshot(path=str(evidence/f"unearth-{width}.png"),animations="disabled")
                            assert not errors and not external,(errors,external)
                            assert sha(root/f"nist-{width}.dd")==IMAGE_SHA
                            context.close()
                            print(f"PASS: actual Unearth search UI on {width}x{height}",flush=True)
                    finally:browser.close()
            finally:
                process.terminate()
                try:process.wait(timeout=15)
                except subprocess.TimeoutExpired:process.kill();process.wait()
                log.seek(0)
                (evidence/"browser-unearth-server.log").write_text(log.read())

if __name__=="__main__":main(Path(sys.argv[1]),Path(sys.argv[2]))
