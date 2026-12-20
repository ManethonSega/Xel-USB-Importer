"""HTTPS desktop/mobile qualification over an owned disposable C source and real CIFS."""
import os
from pathlib import Path
import secrets
import socket
import threading
import time
from types import SimpleNamespace

import httpx
import uvicorn
from playwright.sync_api import expect, sync_playwright

from browser_smoke import capture_panel, navigate, openssl
from xel_importer import auth, storage
from xel_importer.app import create_app
from xel_importer.c_adapter import CAdapter
from xel_importer.reviewed_import import ReviewedImportAdapter


def browse(parameters, record):
    root = Path(parameters["root"])
    state = Path(parameters["state"])
    case = parameters["case"]
    name = "browser-" + case
    sysfs = Path(record.path)
    password = secrets.token_urlsafe(24)
    fd = storage.absolute_directory(root)
    try:
        info = os.fstat(fd)
        parent_pin = ((info.st_dev, info.st_ino), storage.mount_id(fd))
        storage.validate_root(fd, {"kind":"cifs","path":str(root),"source":"//127.0.0.1/archive"})
    finally:
        os.close(fd)

    def scan():
        if ((sysfs / "loop/backing_file").read_text().strip() == parameters["owned_image"]
                and (sysfs / "ro").read_text().strip() == "1"
                and int((sysfs / "diskseq").read_text()) == record.diskseq):
            return [record]
        return []

    def compose(db):
        inventory = SimpleNamespace(policy=SimpleNamespace(ports={record.port}), scan=scan)
        observer = CAdapter(db, inventory)
        source, = observer.discover()

        def current(value):
            with observer.lock:
                return observer.active.get(source.id) == (source, value) and scan() == [value]

        reviewed = ReviewedImportAdapter(
            db, record, source, 1, "root", (), name, parameters["preflight"], parameters["job"],
            socket_path=parameters["socket"], authority_uid=0, source_current=current,
            require_expiring_intent=True, parent_pin=parent_pin,
        )
        return observer, reviewed

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = "https://127.0.0.1:" + str(sock.getsockname()[1])
        app = create_app(state, "C", origin, reviewed_c_lab=compose)
        stored = auth.password_hash(password)
        with app.state.db.connect() as conn:
            conn.executemany("INSERT INTO users VALUES(?,?,?)",
                             [(1,"operator",stored),(2,"administrator",stored)])
            conn.execute("INSERT INTO user_roles VALUES(2,'admin')")
            conn.execute("INSERT INTO roots VALUES('root','Scoped CIFS lab',?,'cifs',?,?,?)",
                         (str(root),"//127.0.0.1/archive",info.st_dev,info.st_ino))
        key, cert = state / "key.pem", state / "cert.pem"
        openssl("req","-x509","-newkey","rsa:2048","-nodes","-subj","/CN=127.0.0.1",
                "-addext","subjectAltName=IP:127.0.0.1","-days","1","-keyout",str(key),"-out",str(cert))
        server = uvicorn.Server(uvicorn.Config(app, ssl_keyfile=str(key), ssl_certfile=str(cert), log_level="warning"))
        thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started and time.monotonic() < deadline and thread.is_alive():
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("HTTPS browser qualification server failed to start")
            return exercise_browser(origin, cert, root, name, password, parameters, app.state.reviewed_import.connection.id)
        finally:
            server.should_exit = True
            thread.join(30)
            if thread.is_alive():
                raise RuntimeError("HTTPS import service did not release its workers")


def exercise_browser(origin, cert, root, name, password, parameters, cid):
    size = {"width":1366,"height":920} if parameters["case"]=="full" else {"width":390,"height":844}
    out = Path(parameters["evidence"])
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        operator = browser.new_context(ignore_https_errors=True, viewport=size).new_page()
        admin = browser.new_context(ignore_https_errors=True, viewport=size).new_page()

        def login(page, username):
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin)
            page.locator('#login [name="username"]').fill(username)
            page.locator('#login [name="password"]').fill(password)
            page.locator('#login button').click()
            page.locator("#workspace").wait_for(state="visible")

        headers = {"origin":origin, "x-xel-request":"1"}
        request = {"connection":cid,"root":"root","name":name,"selection":None}
        login(operator,"operator")
        navigate(operator,"import-panel")
        operator.locator("#once").click()
        expect(operator.locator("#device-info")).to_contain_text("once")
        assert operator.request.post(origin+"/api/imports/inventory",headers=headers,data=request).status==403
        navigate(operator,"destinations")
        operator.locator('#request [name="path"]').fill(str(root))
        operator.locator('#request button').click()
        expect(operator.locator("#access-requests")).to_contain_text("pending")

        login(admin,"administrator")
        expect(admin.locator("#import-nav")).to_be_hidden()
        assert admin.request.post(origin+"/api/imports/inventory",headers=headers,data=request).status==403
        navigate(admin,"destinations")
        admin.locator("#access-pending select").select_option("root")
        admin.locator("#access-pending").get_by_role("button",name="Approve",exact=True).click()
        expect(admin.locator("#access-grants")).to_contain_text("Scoped CIFS lab")

        operator.reload()
        navigate(operator,"import-panel")
        operator.locator("#import-name").fill(name)
        assert operator.request.post(origin+"/api/imports/inventory",headers=headers,data={**request,"name":"different"}).status==403
        operator.locator("#inventory").click()
        expect(operator.locator("#selection")).to_contain_text("études.txt", timeout=60000)
        if parameters["case"]=="selected":
            operator.locator("#all-files").uncheck()
            operator.get_by_label("Folder · volume-01 / DOCS",exact=True).check()
        operator.locator("#preview").click()
        expect(operator.locator("#preflight")).to_contain_text("Ready to import", timeout=60000)
        capture_panel(operator,"#import-panel",out/(name+"-preflight.png"))
        operator.locator("#start").click()
        row = operator.locator(f'#jobs [data-job-id="{parameters["job"]}"]')
        expect(row).to_have_attribute("data-state","completed",timeout=120000)
        row.get_by_role("button",name="View report").click()
        expect(operator.locator("#report-summary")).to_contain_text("completed")
        expect(operator.locator("#report-entries")).to_contain_text("études.txt")
        capture_panel(operator,"#report-panel",out/(name+"-report.png"))
        with httpx.Client(verify=str(cert)) as client:
            assert client.get(origin+"/api/setup").status_code==401
        if errors:
            raise RuntimeError("Browser errors: " + "; ".join(errors))
        browser.close()
    print(f"PASS: HTTPS {size['width']}x{size['height']} {parameters['case']} C/CIFS import and report",flush=True)
