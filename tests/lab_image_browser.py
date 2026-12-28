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
from lab_reviewed_imaging import receive_renewal
from xel_importer import auth, storage
from xel_importer.app import create_app
from xel_importer.c_adapter import CAdapter
from xel_importer.c_client import QualificationReader
from xel_importer.c_source import BlockIdentity
from xel_importer.reviewed_imaging import CaptureAttempt, ReviewedImageAdapter
from xel_importer.reviewed_import import ReviewedImportAdapter
from xel_importer import reviewed_native_acquisition as native
from xel_importer.reviewed_native_acquisition import CaptureLease


def browse(x):
    row,=x["sources"];root=Path(x["root"]);state=Path(x["state"])
    r=row["record"];r["dev"]=tuple(r["dev"]);r["partitions"]=();record=BlockIdentity(**r)
    case=x["browser"]["case"];domain=(512,1024) if case=="selected" else None
    interrupt=case in ("pause-resume","cancel")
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
        import_review=None
        if case=="pause-resume":
            import_review=ReviewedImportAdapter(db,record,source,1,"root",(),"browser-conflict",row["conflict_preflight"],row["conflict_job"],
                socket_path=x["socket"],authority_uid=0,source_current=current,require_expiring_intent=True,parent_pin=pin)
        return registry,import_review,reviewed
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
        original_argv=native.ddrescue_argv
        if interrupt:
            def pace(*args,**kwargs):
                command=original_argv(*args,**kwargs)
                return [command[0],"--max-read-rate=262144",*command[1:]]
            native.ddrescue_argv=pace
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
                if case!="pause-resume":expect(operator.locator("#import-nav")).to_be_hidden()
                operator.locator("#once").click()
                expect(operator.locator("#device-info")).to_contain_text("Allowed once")
                operator.locator("#image-next").click()
                operator.locator("#image-name").fill(row["name"])
                if case=="full":
                    operator.locator("#disk-output summary").click()
                    operator.locator("#image-chain").select_option("metadata")
                operator.locator("#image-preview").click()
                expect(operator.locator("#image-preflight")).to_contain_text("selected work")
                expect(operator.locator("#image-choices")).to_contain_text("excluded" if domain else "Entire disk")
                out=Path(x["browser"]["evidence"])
                capture_panel(operator,"#image-panel",out/(row["name"]+"-preflight.png"))
                operator.locator("#image-start").click()
                job=operator.locator(f'#jobs [data-job-id="{row["job"]}"]')
                if interrupt:
                    expect(job).to_have_attribute("data-state","running",timeout=30000)
                    deadline=time.monotonic()+15
                    while time.monotonic()<deadline:
                        try:
                            with (root/row["name"]/"disk.img").open("rb") as file:
                                if hashlib.sha256(file.read(512)).hexdigest()==row["prefix_sha"]:break
                        except FileNotFoundError:pass
                        time.sleep(.025)
                    else:raise RuntimeError("No actual acquired sector before operator stop")
                    if case=="pause-resume":
                        cid=app.state.reviewed_image.connection.id
                        denied=operator.request.post(origin+"/api/imports/inventory",
                            headers={"origin":origin,"x-xel-request":"1"},data={"connection":cid,"root":"root","name":"browser-conflict"})
                        assert denied.status==409 and "preview slot" in denied.text(),denied.text()
                        job.get_by_role("button",name="Pause",exact=True).click()
                        expect(job).to_have_attribute("data-state","interrupted",timeout=30000)
                    else:
                        operator.once("dialog",lambda dialog:dialog.accept())
                        job.get_by_role("button",name="Cancel",exact=True).click()
                        expect(job).to_have_attribute("data-state","cancelled",timeout=30000)
                    stopped=operator.request.get(origin+"/api/archive-jobs/"+row["job"]).json()
                    assert stopped["image"]["sha256"] is None and not stopped["image"]["protected_mode"],stopped
                    assert stopped["native_copy_domains_reserved"]>=1,stopped
                    assert not stopped["image"]["coverage"] or stopped["image"]["coverage"]["readable_bytes"]<record.size,stopped
                    if case=="pause-resume":
                        deadline=time.monotonic()+10
                        while row["job"] in app.state.jobs.active and time.monotonic()<deadline:time.sleep(.025)
                        old=app.state.reviewed_image
                        assert old.lease is None and row["job"] not in app.state.jobs.active
                        navigate(operator,"image-panel")
                        controls=operator.locator('#source-picker details')
                        if controls.get_attribute("open") is None:controls.locator("summary").click()
                        selected_id = operator.locator("#import-source").input_value()
                        def approval_state():
                            sources = operator.request.get(origin+"/api/sources").json()["sources"]
                            return next(src["authorization"] for src in sources if src["id"] == selected_id)
                        operator.locator("#revoke").click()
                        expect(operator.locator("#device-info")).to_contain_text("Needs approval")
                        assert approval_state() == "ask"
                        operator.locator("#once").click()
                        expect(operator.locator("#device-info")).to_contain_text("Allowed once")
                        assert approval_state() == "once"
                        with socket.socket(fileno=x["renew_fd"]) as channel:
                            channel.settimeout(20);channel.sendall(b"renew")
                            receipt,received=receive_renewal(channel)
                        fd_available.append(received)
                        assert receipt["receipt"]==row["renew_receipt"]
                        def resume_factory(attempt,allowed):
                            control=QualificationReader(record,attempt.receipt,1,"root",lambda _:allowed(),path=x["socket"],expected_uid=0)
                            try:owned_fd=fd_available.pop()
                            except BaseException:control.close();raise
                            return CaptureLease(owned_fd,record,control,row["sha"],admission_check=allowed)
                        fresh=ReviewedImageAdapter(app.state.db,record,old.connection,1,"root",(),row["name"],
                            CaptureAttempt(row["job"],receipt["receipt"],receipt["image_hash"],receipt["map_hash"]),row["sha"],
                            source_current=lambda r:r==record and scan()==[record],lease_factory=resume_factory,registry=old.registry,
                            parent_pin=pin,reviewed_retries=1)
                        app.state.renew_reviewed_image(fresh)
                        native.ddrescue_argv=original_argv
                        operator.reload();navigate(operator,"history-panel")
                        job.get_by_role("button",name="Resume",exact=True).click(timeout=15000)
                terminal="cancelled" if case=="cancel" else "completed"
                expect(job).to_have_attribute("data-state",terminal,timeout=120000)
                job.get_by_role("button",name="View report").click()
                expect(operator.locator("#archive-report")).to_contain_text(terminal)
                report=operator.request.get(origin+"/api/archive-jobs/"+row["job"]).json()
                assert report["state"]==terminal,report
                if case!="cancel":
                    assert report["native_map_checkpoint"]["map_file_matches"],report
                    assert report["bytes_done"]==(domain[1] if domain else record.size),report
                    assert report["image"]["status"]==("partial" if domain else "complete"),report
                    if domain:
                        assert report["capture_domain"]["excluded_bytes"]==record.size-domain[1],report
                    else:assert report["image"]["sha256"]==row["sha"],report
                    if case=="pause-resume":assert report["native_retry_passes_reserved"]==1,report
                    image_id=report["image"]["id"]
                    headers={"origin":origin,"x-xel-request":"1"}
                    if case=="full":
                        import lab_run23
                        assert not fd_available and app.state.reviewed_image.lease is None
                        with socket.socket(fileno=x["release_fd"]) as channel:
                            channel.settimeout(20)
                            channel.sendall(b"R")
                            assert channel.recv(1)==b"D"
                        assert not scan()
                        lab_run23.wait_chain(operator,origin,image_id)
                        lab_run23.verify(operator,origin,image_id,headers)
                    else:
                        verified=operator.request.post(origin+"/api/images/"+image_id+"/verify",headers=headers)
                        assert verified.ok,verified.text()
                        result=verified.json()
                        assert result["matches"] and result["map_matches"] is True and result["sha256"]==report["image"]["sha256"],result
                    # Reviewed unknown-health original is never reread for an
                    # optional comparison; saved-image verification is distinct.
                    refused=operator.request.post(origin+"/api/images/"+image_id+"/compare",headers=headers,
                        data={"connection":app.state.reviewed_image.connection.id,"confirmed":True})
                    assert refused.status in (403,409),refused.text()
                else:
                    assert report["image"]["sha256"] is None and not report["image"]["protected_mode"],report
                capture_panel(operator,"#archive-report-panel",out/(row["name"]+"-report.png"))
                if case=="full":
                    # Manual operator action on the saved image, after the
                    # reviewed acquisition adapter has confirmed release.
                    # Never create a new live-source lease for recovery.
                    assert app.state.reviewed_image.lease is None and not fd_available
                    assert report["acquisition_release_recorded"] is True,report
                    operator.locator("#archive-report-close").click()
                    navigate(operator,"library-panel")
                    assert report["image"]["coverage"]["readable_bytes"]==record.size,report
                    # Diagnose the authoritative saved-image gate separately, not
                    # by bypassing an unavailable browser control.
                    app.state.archives._check_saved(1,app.state.archives.image(1,image_id))
                    with operator.expect_response(lambda r:r.url.startswith(origin+"/api/images?") and r.request.method=="GET") as refreshed:
                        operator.get_by_role("button",name="Refresh library").click()
                    fresh=next(i for i in refreshed.value.json()["images"] if i["id"]==image_id)
                    assert fresh["availability"]["eligible"],fresh["availability"]
                    item=operator.locator("#image-library button").filter(has_text=report["image"]["label"])
                    expect(item).to_contain_text("identity and map checked")
                    item.click()
                    expect(operator.get_by_role("button",name="Browse image")).to_be_enabled()
                    operator.get_by_role("button",name="Browse image").click()
                    expect(operator.locator("#recovery-entries")).to_contain_text("HELLO.TXT",timeout=30000)
                    lab_run23.navigate_image(operator,out)
                    for mode,name in (("extract","browser-recovery-full"),("metadata","browser-recovery-deleted")):
                        operator.get_by_role("combobox",name="Recovery method",exact=True).select_option(mode)
                        if mode=="metadata":
                            expect(operator.locator("#recovery-entries")).to_contain_text("OST.TXT",timeout=30000)
                            operator.locator("#recover-all").uncheck()
                            operator.locator("#recovery-entries input[type=checkbox]").first.check()
                        operator.get_by_label("New recovery folder").fill(name)
                        with operator.expect_response(lambda r:r.url==origin+"/api/images/"+image_id+"/recover" and r.request.method=="POST") as response:
                            operator.get_by_role("button",name="Start recovery",exact=True).click()
                        result=response.value;assert result.status==202,result.text()
                        kid=result.json()["job"]
                        done=operator.locator(f'#jobs [data-job-id="{kid}"]')
                        expect(done).to_have_attribute("data-state","completed",timeout=180000)
                        done.get_by_role("button",name="View report").click()
                        child=operator.request.get(origin+"/api/archive-jobs/"+kid).json()
                        assert child["acquisition_job"]==row["job"] and child["acquisition_release_recorded"] is True,child
                        assert child["state"]=="completed" and not child["parent_job"],child
                        capture_panel(operator,"#archive-report-panel",out/(name+"-report.png"))
                        operator.locator("#archive-report-close").click()
                        if mode=="extract":
                            operator.locator("#return-image").click()
                            operator.get_by_role("button",name="Browse image").click()
                            expect(operator.locator("#recovery-controls")).to_be_visible(timeout=30000)
                    assert app.state.reviewed_image.lease is None and not fd_available
                    lab_run23.search(operator,origin,image_id,headers)
                    print("PASS: reviewed HTTPS saved image, explicit allocated and deleted recovery, durable acquisition/release linkage")
                if case=="selected":
                    assert not report["image"]["availability"]["eligible"],report
                    denied=operator.request.post(origin+"/api/images/"+image_id+"/recover",headers=headers,
                        data={"root":"root","parts":[],"name":"browser-forbidden-recovery","mode":"extract"})
                    assert denied.status in (403,409),denied.text()
                    assert not (root/"browser-forbidden-recovery").exists()
                assert not errors,errors
                browser.close()
        finally:
            native.ddrescue_argv=original_argv
            server.should_exit=True;thread.join(30)
            for fd in fd_available:os.close(fd)
            assert not thread.is_alive()
    print("PASS: actual private C HTTPS browser reviewed "+case+" acquisition and validated map report",flush=True)

