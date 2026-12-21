"""Actual ordinary HTTPS reviewed image flow on a supervisor-owned RO loop and CIFS.
Only called by the existing isolated lab supervisor; no raw path or FD from HTTP.
"""
import hashlib
import os
from pathlib import Path
import secrets
import socket
import threading
import time
from types import SimpleNamespace

import uvicorn
from playwright.sync_api import expect, sync_playwright
from browser_smoke import capture_panel, navigate, openssl
from xel_importer import auth, storage
from xel_importer.app import create_app
from xel_importer.c_adapter import CAdapter
from xel_importer.c_client import QualificationReader
from xel_importer.c_source import BlockIdentity
from xel_importer.reviewed_imaging import CaptureAttempt, ReviewedImageAdapter
from xel_importer.reviewed_native_acquisition import CaptureLease


def browse(x):
    row,=x["sources"];root=Path(x["root"]);state=Path(x["state"])
    r=row["record"];r["dev"]=tuple(r["dev"]);r["partitions"]=();record=BlockIdentity(**r)
    case=x["browser"]["case"];domain=(512,1024) if case=="selected" else None
    sysfs=Path(record.path)
    def scan():
        try:
            if ((sysfs/"loop/backing_file").read_text().strip()==row["image"]
                    and (sysfs/"ro").read_text().strip()=="1"
                    and int((sysfs/"diskseq").read_text())==record.diskseq):
                return [record]
        except OSError:pass
        return []
    fd=storage.absolute_directory(root)
    try:
        st=os.fstat(fd);pin=((st.st_dev,st.st_ino),storage.mount_id(fd))
        storage.validate_root(fd,{"kind":"cifs","path":str(root),"source":"//127.0.0.1/archive"})
    finally:os.close(fd)
    fd_available=[row["fd"]]
    def compose(db):
        registry=CAdapter(db,SimpleNamespace(policy=SimpleNamespace(ports={record.port}),scan=scan))
        source,=registry.discover()
        def current(r):return r==record and scan()==[record]
        def factory(attempt,allowed):
            control=QualificationReader(record,attempt.receipt,1,"root",lambda _:allowed(),path=x["socket"],expected_uid=0)
            try:owned_fd=fd_available.pop()
            except BaseException:control.close();raise
            return CaptureLease(owned_fd,record,control,row["sha"],domain=attempt.domain,admission_check=allowed)
        reviewed=ReviewedImageAdapter(db,record,source,1,"root",(),row["name"],
            CaptureAttempt(row["job"],row["job"],domain=domain),row["sha"],source_current=current,
            lease_factory=factory,registry=registry,parent_pin=pin,reviewed_retries=0)
        return registry,None,reviewed
    passwords={actor:secrets.token_urlsafe(24) for actor in ("operator","administrator")}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));origin="https://127.0.0.1:"+str(sock.getsockname()[1])
        app=create_app(state,"C",origin,reviewed_c_lab=compose)
        with app.state.db.connect() as conn:
            conn.executemany("INSERT INTO users VALUES(?,?,?)",
                [(i,actor,auth.password_hash(password)) for i,(actor,password) in enumerate(passwords.items(),1)])
            conn.execute("INSERT INTO user_roles VALUES(2,'admin')")
            conn.execute("INSERT INTO roots VALUES('root','Scoped CIFS lab',?,'cifs',?,?,?)",
                (str(root),"//127.0.0.1/archive",st.st_dev,st.st_ino))
            conn.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
        key,cert=state/"key.pem",state/"cert.pem"
        openssl("req","-x509","-newkey","rsa:2048","-nodes","-subj","/CN=127.0.0.1",
            "-addext","subjectAltName=IP:127.0.0.1","-days","1","-keyout",str(key),"-out",str(cert))
        server=uvicorn.Server(uvicorn.Config(app,ssl_keyfile=str(key),ssl_certfile=str(cert),log_level="warning"))
        thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
        try:
            deadline=time.monotonic()+15
            while not server.started and time.monotonic()<deadline and thread.is_alive():time.sleep(.05)
            assert server.started
            size={"width":390,"height":844} if domain else {"width":1366,"height":920}
            errors=[]
            with sync_playwright() as pw:
                browser=pw.chromium.launch()
                operator=browser.new_context(ignore_https_errors=True,viewport=size).new_page()
                admin=browser.new_context(ignore_https_errors=True,viewport=size).new_page()
                for page,actor in ((operator,"operator"),(admin,"administrator")):
                    page.on("pageerror",lambda error:errors.append(str(error)))
                    page.goto(origin)
                    page.locator('#login [name="username"]').fill(actor)
                    page.locator('#login [name="password"]').fill(passwords[actor])
                    page.locator('#login button').click()
                    page.locator("#workspace").wait_for(state="visible")
                expect(admin.locator("#imaging-nav")).to_be_hidden()
                navigate(operator,"destinations")
                operator.locator('#request [name="path"]').fill(str(root))
                operator.locator('#request button').click()
                expect(operator.locator("#access-requests")).to_contain_text("pending")
                navigate(admin,"destinations")
                admin.locator("#access-pending select").select_option("root")
                admin.locator("#access-pending").get_by_role("button",name="Approve",exact=True).click()
                expect(admin.locator("#access-grants")).to_contain_text("Scoped CIFS lab")
                operator.reload();navigate(operator,"image-panel")
                expect(operator.locator("#import-nav")).to_be_hidden()
                operator.locator("#once").click()
                expect(operator.locator("#device-info")).to_contain_text("once")
                operator.locator("#image-next").click()
                operator.locator("#image-name").fill(row["name"])
                operator.locator("#image-preview").click()
                expect(operator.locator("#image-preflight")).to_contain_text("selected work")
                expect(operator.locator("#image-choices")).to_contain_text("excluded" if domain else "Entire disk")
                out=Path(x["browser"]["evidence"])
                capture_panel(operator,"#image-panel",out/(row["name"]+"-preflight.png"))
                operator.locator("#image-start").click()
                job=operator.locator(f'#jobs [data-job-id="{row["job"]}"]')
                expect(job).to_have_attribute("data-state","completed",timeout=120000)
                job.get_by_role("button",name="View report").click()
                expect(operator.locator("#archive-report")).to_contain_text("committed")
                report=operator.request.get(origin+"/api/archive-jobs/"+row["job"]).json()
                assert report["state"]=="completed" and report["native_map_checkpoint"]["map_file_matches"],report
                assert report["bytes_done"]==(domain[1] if domain else record.size),report
                assert report["image"]["status"]==("partial" if domain else "complete"),report
                if domain:
                    assert report["capture_domain"]["excluded_bytes"]==record.size-domain[1],report
                else:assert report["image"]["sha256"]==row["sha"],report
                capture_panel(operator,"#archive-report-panel",out/(row["name"]+"-report.png"))
                assert not errors,errors
                browser.close()
        finally:
            server.should_exit=True;thread.join(30)
            for fd in fd_available:os.close(fd)
            assert not thread.is_alive()
    print("PASS: actual private C HTTPS browser reviewed "+case+" acquisition and validated map report",flush=True)
