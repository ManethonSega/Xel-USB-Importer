"""HTTPS desktop/mobile qualification over an owned disposable C source and real CIFS."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import re
import socket
import threading
import time
from types import SimpleNamespace

import httpx
import uvicorn
from playwright.sync_api import expect, sync_playwright

from browser_smoke import capture_panel, navigate, openssl
from lab_reviewed_loop import BROWSER_FILES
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
    passwords = {actor:secrets.token_urlsafe(24) for actor in ("operator","administrator")}
    read_waiting = threading.Event()
    proceed = threading.Event()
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
        if case in ("revoked","acl"):
            read_file = reviewed.read_file
            def wait_at_second_file(cid,lease,volume,path,offset,length):
                if tuple(path)==("DOCS","études.txt") and offset==0:
                    read_waiting.set()
                    if not proceed.wait(40):
                        raise RuntimeError("Qualification did not release the second-file checkpoint")
                return read_file(cid,lease,volume,path,offset,length)
            reviewed.read_file=wait_at_second_file
        return observer, reviewed

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = "https://127.0.0.1:" + str(sock.getsockname()[1])
        app = create_app(state, "C", origin, reviewed_c_lab=compose)
        with app.state.db.connect() as conn:
            conn.executemany("INSERT INTO users VALUES(?,?,?)",
                             [(i,actor,auth.password_hash(password)) for i,(actor,password) in enumerate(passwords.items(),1)])
            conn.execute("INSERT INTO user_roles VALUES(2,'admin')")
            conn.execute("INSERT INTO roots VALUES('root','Scoped CIFS lab',?,'cifs',?,?,?)",
                         (str(root),"//127.0.0.1/archive",info.st_dev,info.st_ino))
            conn.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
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
            exercise_browser(origin, cert, root, name, passwords, parameters,
                             app.state.reviewed_import.connection.id,read_waiting,proceed)
        finally:
            proceed.set()
            server.should_exit = True
            thread.join(30)
            if thread.is_alive():
                raise RuntimeError("HTTPS import service did not release its workers")


def exercise_browser(origin, cert, root, name, passwords, parameters, cid, read_waiting, proceed):
    case = parameters["case"]
    size = {"width":390,"height":844} if case=="selected" else {"width":1366,"height":920}
    out = Path(parameters["evidence"])
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        trusted = parameters.get("trusted_install",False)
        operator = browser.new_context(ignore_https_errors=not trusted, viewport=size).new_page()
        admin = browser.new_context(ignore_https_errors=not trusted, viewport=size).new_page()

        def login(page, username):
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin)
            page.locator('#login [name="username"]').fill(username)
            page.locator('#login [name="password"]').fill(passwords[username])
            page.locator('#login button').click()
            page.locator("#workspace").wait_for(state="visible")

        # These direct permission probes precede a slow UI inventory.
        # Close their transport so the injected lost reply cannot inherit
        # an idle probe socket. Keep both real browser submissions unchanged.
        headers = {"origin":origin, "x-xel-request":"1","connection":"close"}
        request = {"connection":cid,"root":"root","name":name,"selection":None}
        login(operator,"operator")
        if trusted:
            blocked=operator.request.get(origin+"/api/diagnostics").json()
            assert blocked["destinations"]["available"]==0 and blocked["setup_steps"][3]["status"]=="Blocked"
            public=json.dumps(blocked)
            assert all(value not in public for value in [str(root),str(parameters["state"]),*passwords.values()])
        if cid is None:
            observations=operator.request.get(origin+"/api/sources",headers={"connection":"close"}).json()["sources"]
            source,=observations
            assert source["reviewed_c_import"]
            request["connection"]=source["id"]
        navigate(operator,"import-panel")
        operator.locator("#once").click()
        expect(operator.locator("#device-info")).to_contain_text("Allowed once")
        assert operator.request.post(origin+"/api/imports/inventory",headers=headers,data=request).status==403
        operator.get_by_text("Device controls",exact=True).click()
        operator.locator("#revoke").click()
        expect(operator.locator("#device-info")).to_contain_text("Needs approval")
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
        if case=="paired" or trusted:
            import lab_run23
            lab_run23.wizard(operator,origin,parameters.get("mode","C"))
            if trusted:
                health=operator.request.get(origin+"/api/diagnostics").json()
                assert health["resources"]["match"] and all(health["dependency_versions"].values()),health["dependency_versions"]
                assert all(v=="matches" for v in health["tool_integrity"].values())
                assert health["setup_steps"][4]["status"]=="Ready"
                print("PASS: verified resources, packaged versions, identity, denied access and redaction",flush=True)
        navigate(operator,"import-panel")
        expect(operator.locator("#import-name")).to_have_value("")
        assert operator.request.post(origin+"/api/imports/inventory",headers=headers,data=request).status==403
        operator.locator("#once").click()
        expect(operator.locator("#device-info")).to_contain_text("Allowed once")
        assert operator.request.post(origin+"/api/imports/inventory",headers=headers,data={**request,"name":"different"}).status==403
        expect(operator.locator("#import-name")).to_have_value(name)
        expect(operator.locator("#import-name")).not_to_be_editable()
        comparison=parameters.get('comparison',False)
        scale=parameters.get('scale')
        gpt=case in ('gpt','gpt-selected')
        sample='sample.txt' if gpt else scale['sample'] if scale else ".études-مرحبا.txt" if comparison else "études.txt"
        if case=="paired":sample="OTHER.TXT"
        started=time.monotonic()
        with operator.expect_response(lambda r:r.url==origin+"/api/imports/inventory"
                                      and r.request.method=="POST",timeout=60000) as response:
            operator.locator("#inventory").click()
        result=response.value
        assert result.ok,result.text()
        inventory=result.json()
        assert any(v["status"]=="readable" for v in inventory["volumes"]),inventory["volumes"]
        if case=="selected" and parameters.get("mounted"):
            assert inventory["entry_count"]>256 and len(inventory["entries"])==256 and inventory["next_cursor"]
            selection=operator.locator("#selection")
            expect(selection.locator('input')).to_have_count(256,timeout=60000)
            selection.get_by_role("button",name="Next entries",exact=True).click()
            expect(selection.locator('input')).to_have_count(inventory["entry_count"]+len(inventory["volumes"])-256)
            selection.get_by_role("button",name="Previous entries",exact=True).click()
            expect(selection.locator('input')).to_have_count(256)
            operator.locator("#source-filter").fill("DOCS")
            print("PASS: reviewed selection crossed page boundary",inventory["entry_count"],flush=True)
        elif scale and inventory.get("entry_count",0)+len(inventory["volumes"])>256:
            expect(operator.locator("#source-browser")).to_be_visible(timeout=60000)
            operator.locator("#source-filter").fill(sample)
        else:assert any(e["path"][-1]==sample for e in inventory["entries"]),inventory["volumes"]
        expect(operator.locator("#selection")).to_contain_text(sample, timeout=60000)
        if case=="paired":
            import lab_run23
            lab_run23.navigate_source(operator,out)
        if gpt:
            assert [(v["filesystem"],v["status"]) for v in inventory["volumes"]]==[
                (family,"readable") for family in ("fat16","fat32","exfat","ntfs")],inventory["volumes"]
            if case=="gpt-selected":
                operator.locator("#all-files").uncheck()
                for i in range(1,5):
                    filename='$ALLOC_BITMAP' if i==3 else 'sample.txt'
                    operator.get_by_label(f"volume-{i:02} / "+filename).check()
        if case=="second":
            operator.locator("#all-files").uncheck()
            operator.get_by_label("Folder · volume-02 / DOCS",exact=True).check()
        if case=="selected":
            operator.locator("#all-files").uncheck()
            operator.get_by_label("Folder · volume-01 / DOCS",exact=True).check()
        operator.locator("#preview").click()
        expect(operator.locator("#preflight")).to_contain_text("Ready to import", timeout=60000)
        if not comparison:capture_panel(operator,"#import-panel",out/(name+"-preflight.png"))
        attempts=[]
        if case=='selected' and parameters.get('mounted'):
            def drop_first_reply(route):
                assert route.request.method=='POST'
                body=route.request.post_data_json
                assert len(body['plan_id'])==64
                attempts.append(body)
                if len(attempts)==1:
                    result=route.fetch()
                    assert result.status==202 and result.json()=={'job':parameters['job']}
                    route.abort('failed')
                else:route.continue_()
            operator.route(origin+'/api/imports',drop_first_reply)
        operator.locator("#start").click()
        interrupted = case in ("revoked","acl")
        denied_directory = None
        try:
            if interrupted:
                assert read_waiting.wait(35),"Copy did not reach the second native file"
                if case=="revoked":
                    navigate(operator,"import-panel")
                    controls=operator.locator('#source-picker details')
                    if controls.get_attribute("open") is None:controls.locator("summary").click()
                    operator.locator("#revoke").click()
                    expect(operator.locator("#device-info")).to_contain_text("Needs approval")
                    navigate(operator,"history-panel")
                else:
                    denied_directory=root.parent/"exports"/"authorized-subtree"/name/"volume-01"/"DOCS"
                    denied_directory.chmod(0o500)
            proceed.set()
            row = operator.locator(f'#jobs [data-job-id="{parameters["job"]}"]')
            terminal="interrupted" if interrupted else "completed"
            if scale and 'qualification_pair' in scale:
                # The calibration remains a hard 460s trial. In the scored
                # matrix distinguish a slow control from a stalled transfer.
                # Clicking Start schedules an asynchronous submission. Wait
                # for this exact review's row before sampling the history API.
                expect(row).to_be_visible(timeout=60000)
                previous=None
                start=advanced=time.monotonic()
                crossed=estimate_seen=False
                while True:
                    jobs=operator.request.get(origin+"/api/jobs").json()
                    current=next(j for j in jobs if j['id']==parameters['job'])
                    if current['state'] not in ('running','queued'):
                        assert current['state']==terminal,(current['state'],current.get('detail'))
                        break
                    now=time.monotonic()
                    if not estimate_seen and parameters.get('mounted') and 'Publication ≈' in row.inner_text():
                        estimate_seen=True
                        row.screenshot(path=str(out/(name+'-publication-estimate.png')))
                        print('PASS: live publication speed and ETA',name,flush=True)
                    if not crossed and now-start>=460:
                        crossed=True
                        print("Crossed the 460s diagnostic window in qualification",flush=True)
                    marker=(current['work_bytes'],current.get('progress_bytes'),
                            (current.get('mounted_progress') or {}).get('published'))
                    if marker!=previous:
                        previous=marker
                        advanced=now
                    assert now-advanced<460,('No progress for 460 seconds',marker,current['stage'])
                    operator.wait_for_timeout(2000)
                expect(row).to_have_attribute("data-state",terminal,timeout=15000)
            elif gpt:
                expect(row).to_have_attribute('data-state',re.compile('^(completed|interrupted|failed)$'),timeout=120000)
                result=operator.request.get(origin+'/api/imports/'+parameters['job']).json()
                assert result['state']==terminal,(result['detail'],result['issues'],result.get('mounted_manifest'))
            else:
                expect(row).to_have_attribute("data-state",terminal,timeout=460000 if scale else 120000)
        finally:
            proceed.set()
            if denied_directory is not None:denied_directory.chmod(0o700)
        if case=='selected' and parameters.get('mounted'):
            assert len(attempts)==2 and attempts[0]==attempts[1]
            print('PASS: lost start reply, identical retry, single selected import',flush=True)
        row.get_by_role("button",name="View report").click()
        expect(operator.locator("#report-summary")).to_contain_text(terminal)
        expect(operator.locator("#report-entries")).to_contain_text(sample)
        report=operator.request.get(origin+"/api/imports/"+parameters["job"]).json()
        elapsed=time.monotonic()-started
        if parameters.get('mounted'):
            assert report['mounted_transfer']==dict(attempt=1,release='confirmed',publication_verified=True)
            expect(operator.locator('#report-summary')).to_contain_text('Verified at publication · Source release confirmed')
        if comparison:
            count=scale['files'] if scale else 33
            size=scale['bytes'] if scale else 33579034
            assert report["state"]=="completed" and report["verified_files"]==count and report["selection"] is None
            mounted=any(e["kind"]=="mounted-rsync" for e in report["events"])
            assert mounted==parameters["mounted"] and report["bytes_verified"]==size
            result=dict(mounted=mounted,verified_files=count,bytes=report["bytes_verified"],seconds=elapsed,
                        files_per_s=count/elapsed,verified_mib_s=report["bytes_verified"]/2**20/elapsed)
            with (out/(name+'-timing.json')).open('x') as file:json.dump(result,file)
            if errors:raise RuntimeError('Browser errors during benchmark')
            browser.close()
            return
        if gpt:
            selected=case=='gpt-selected'
            expected={}
            for i,family in enumerate(('fat16','fat32','exfat','ntfs'),1):
                filename='$ALLOC_BITMAP' if family=='exfat' else 'sample.txt'
                expected[(f'volume-{i:02}',filename)]=hashlib.sha256((family+' sample').encode()).hexdigest()
                if not selected:expected[(f'volume-{i:02}','skip.txt')]=hashlib.sha256((family+' excluded').encode()).hexdigest()
            assert report['selection']==([list(k) for k in expected] if selected else None),report['selection']
            assert report['verified_files']==len(expected)
            assert {tuple(e['path']):e['expected_hash'] for e in report['entries'] if e['kind']=='file' and e['status']=='verified'}==expected
            assert not errors,errors
            capture_panel(operator,'#report-panel',out/(name+'-report.png'))
            browser.close()
            print('PASS: GPT FAT16 FAT32 exFAT NTFS HTTPS checked every selected hash',name,flush=True)
            return
        if case=="paired":
            assert report["state"]=="completed" and report["verified_files"]==2 and report["selection"] is None,report
            assert not errors,errors
            capture_panel(operator,"#report-panel",out/(name+"-report.png"))
            browser.close()
            return
        if case in ('partitions','second'):
            assert report['state']=='completed' and report['verified_files']==(1 if case=='second' else 4),report
            assert report['selection']==([['volume-02','DOCS']] if case=='second' else None),report
            expected={(f'volume-{i:02}',*path.split('/')):hashlib.sha256(b'second:'+data if i==2 else data).hexdigest()
                      for i in (1,2) for path,data in BROWSER_FILES.items()
                      if case!='second' or (i==2 and path.startswith('DOCS/'))}
            assert {tuple(e['path']):e['expected_hash'] for e in report['entries'] if e['kind']=='file' and e['status']=='verified'}==expected
            assert not errors,errors
            capture_panel(operator,"#report-panel",out/(name+"-report.png"))
            browser.close()
            print('PASS: partition-specific manifest and browser selection',name,flush=True)
            return
        if interrupted:
            assert report["state"]=="interrupted" and report["verified_files"]==1,report
            assert report["issues"] and report["retained_staging"],report
        else:
            assert report["state"]=="completed" and report["verified_files"]==(1 if case=="selected" else 2),report
            assert report["selection"]==([["volume-01","DOCS"]] if case=="selected" else None),report
        expected_names = ({".hidden"} if interrupted else
                          {"DOCS/études.txt"} if case=="selected" else set(BROWSER_FILES))
        hashes = {"/".join(item["path"][1:]):item["expected_hash"] for item in report["entries"]
                  if item["kind"]=="file" and item["status"]=="verified"}
        assert hashes == {name:hashlib.sha256(BROWSER_FILES[name]).hexdigest() for name in expected_names},report
        capture_panel(operator,"#report-panel",out/(name+"-report.png"))
        with httpx.Client(verify=str(cert)) as client:
            assert client.get(origin+"/api/setup").status_code==401
        if errors:
            raise RuntimeError("Browser errors: " + "; ".join(errors))
        browser.close()
    print(f"PASS: HTTPS {size['width']}x{size['height']} {parameters['case']} {parameters.get('mode','C')}/CIFS import and report",flush=True)

