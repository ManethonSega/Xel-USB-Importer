"""Live HTTPS desktop/mobile smoke test; requires local Chromium and Playwright."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from playwright.sync_api import sync_playwright
from xel_importer.auth import password_hash
from xel_importer.db import Database

def openssl(*args):
    subprocess.run(["openssl",*args],check=True,capture_output=True)

def main():
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp); state=base/"state"; db=Database(state)
        root=state/"demo-archive";root.mkdir();st=root.stat()
        password="browser-only-fixture-password"
        with db.connect() as conn:
            conn.execute("INSERT INTO users VALUES (1,'xel',?)",(password_hash(password),))
            conn.execute("INSERT INTO roots VALUES ('demo','Synthetic archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'demo')")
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
                        page.get_by_label("Password").fill(password)
                        page.get_by_role("button",name="Sign in").click()
                        page.get_by_role("heading",name="Prepare your importer").wait_for()
                        page.get_by_label("New folder").fill("Test "+str(width))
                        page.get_by_role("button",name="Create",exact=True).click()
                        page.get_by_text("Folder created",exact=True).wait_for()
                        page.get_by_role("button",name="Run synthetic test").click()
                        page.get_by_text("Sample verified:",exact=False).wait_for()
                        page.get_by_role("button",name="Allow once").click()
                        page.get_by_label("New import folder").fill("Archive "+str(width))
                        page.get_by_role("button",name="Preview import").click()
                        page.get_by_role("button",name="Start verified import").click()
                        page.locator("#jobs li").filter(has=page.get_by_role("button",name="View report")).filter(has_text="completed").first.wait_for(timeout=15000)
                        page.get_by_role("button",name="View report").first.click()
                        page.get_by_text("completed",exact=True).first.wait_for(timeout=15000)
                        page.get_by_role("button",name="Close report").click()
                        page.get_by_role("button",name="Allow once").click()
                        page.get_by_label("New image folder").fill("Image "+str(width))
                        page.get_by_role("button",name="Preview image").click()
                        page.get_by_role("button",name="Start imaging").click()
                        page.locator("#jobs li").filter(has_text="Full coverage and saved SHA-256 verified").first.wait_for(timeout=20000)
                        page.get_by_role("button",name="Refresh library").click()
                        page.locator("#image-library button").filter(has_text="Image "+str(width)).first.click()
                        page.get_by_role("button",name="Browse image").click()
                        page.get_by_label("Method").select_option("metadata")
                        page.get_by_label("New recovery folder").fill("Recovered "+str(width))
                        page.get_by_role("button",name="Start recovery").click()
                        page.locator("#jobs li").filter(has_text="Selected fixture output verified").first.wait_for(timeout=20000)
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        assert not errors and not external,(errors,external)
                        page.get_by_role("button",name="Sign out").click()
                        page.get_by_role("heading",name="Sign in").wait_for()
                        context.close()
                        print(f"PASS: {width}x{height}, sign-in, folder, sample, sign-out; no external requests")
                finally:browser.close()
        finally:
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
            process.stderr.close()
if __name__=="__main__":
    main()
