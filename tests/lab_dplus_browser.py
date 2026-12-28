"""Normal packaged D+ HTTPS browser, independently owned loop and CIFS.

Called exclusively by lab_dplus_hotplug after the real dynamic authority is
online. No private create_app callback, monkeypatch, raw FD or device mapping
in the web container. Real UI clicks, real helper and separate source oracle.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import pwd
import secrets
import signal
import stat
import socket
import subprocess
import tempfile
import threading
import time
import uuid

from lab_dplus_hotplug import run, write_json, authority_status


@contextlib.contextmanager
def cifs():
    user=pwd.getpwnam(os.environ["SUDO_USER"])
    with tempfile.TemporaryDirectory(prefix="xel-dplus-cifs-") as folder:
        base=Path(folder);base.chmod(0o711)
        share=base/"export";mount=base/"mount"
        for name in ("export","mount","private","state","cache","locks","run","rpc","winbind"):
            (base/name).mkdir(mode=0o700)
        os.chown(share,user.pw_uid,user.pw_gid)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        password=secrets.token_urlsafe(24)
        conf=base/"smb.conf"
        conf.write_text(f"""[global]
server role = standalone server
security = user
map to guest = Never
interfaces = 127.0.0.1
bind interfaces only = yes
smb ports = {port}
private dir = {base/'private'}
state directory = {base/'state'}
cache directory = {base/'cache'}
lock directory = {base/'locks'}
pid directory = {base/'run'}
ncalrpc dir = {base/'rpc'}
winbindd socket directory = {base/'winbind'}
log file = {base/'smb.log'}
passdb backend = tdbsam
load printers = no
disable spoolss = yes
[archive]
path = {share}
valid users = {user.pw_name}
read only = no
""")
        subprocess.run(["smbpasswd","-c",str(conf),"-s","-a",user.pw_name],
                       input=password+"\n"+password+"\n",text=True,check=True,capture_output=True,timeout=25)
        creds=base/"creds";creds.write_text(f"username={user.pw_name}\npassword={password}\n");creds.chmod(0o600)
        # Match the already qualified virtual SMB fixture: detach stdin as
        # well as the process session, and preserve non-secret daemon logs.
        daemon_log=base/"daemon.log"
        with daemon_log.open("wb") as diagnostics:
            daemon=subprocess.Popen(["smbd","--foreground","--no-process-group","--configfile",str(conf)],
                                    stdin=subprocess.DEVNULL,stdout=diagnostics,stderr=subprocess.STDOUT,start_new_session=True)
        mounted=False
        try:
            for _ in range(100):
                if daemon.poll() is not None:raise RuntimeError(f"Ephemeral Samba exited ({daemon.returncode})")
                try:
                    with socket.create_connection(("127.0.0.1",port),.1):break
                except OSError:time.sleep(.1)
            else:raise RuntimeError("Ephemeral Samba did not listen")
            opts=f"credentials={creds},port={port},vers=3.0,nosharesock,cache=none,actimeo=0,closetimeo=0,uid=10001,gid=10001,forceuid,forcegid,nodev,nosuid,noexec,file_mode=0600,dir_mode=0700"
            run(["mount","-t","cifs","//127.0.0.1/archive",str(mount),"-o",opts])
            mounted=True
            yield mount,share
        except BaseException:
            for log in (daemon_log,base/"smb.log"):
                if log.is_file():print(f"Samba diagnostic {log.name}: {log.read_text(errors='replace')[-6000:]}",flush=True)
            raise
        finally:
            try:
                if mounted:run(["umount",str(mount)])
            finally:
                if daemon.poll() is None:os.killpg(daemon.pid,signal.SIGTERM)
                daemon.wait(timeout=15)


SEED = """from pathlib import Path
import json,os,sys,stat
from xel_importer.db import Database
from xel_importer.auth import password_hash
from xel_importer import storage
assert os.geteuid()==10001 and not any(stat.S_ISBLK(p.lstat().st_mode) for p in Path('/dev').iterdir())
db=Database(Path('/lab/state'));pw=json.loads(sys.argv[1])
fd=storage.absolute_directory('/archive')
try:
 storage.validate_root(fd,{'kind':'cifs','path':'/archive','source':'//127.0.0.1/archive'})
 st=os.fstat(fd)
finally:os.close(fd)
with db.connect() as c:
 for uid,name in ((1,'operator'),(2,'administrator')):
  c.execute('INSERT INTO users VALUES(?,?,?)',(uid,name,password_hash(pw[name])))
 c.execute("INSERT INTO user_roles VALUES(2,'admin')")
 c.execute("INSERT INTO roots VALUES('root','Scoped CIFS lab','/archive','cifs','//127.0.0.1/archive',?,?)",(st.st_dev,st.st_ino))
 c.execute('UPDATE import_settings SET min_free_bytes=0')
"""


def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def browser_cases(image, root, runtime, config, initial, node, payload, manager_name, paired=False, detach=None):
    from playwright.sync_api import sync_playwright,expect
    from browser_smoke import navigate,capture_panel
    import httpx
    evidence=Path(os.environ["XEL_DPLUS_SCREENSHOTS"])
    if paired:evidence=evidence/"run23"
    evidence.mkdir(parents=True,exist_ok=True)
    profile_dir=config/"review";profile_dir.mkdir(mode=0o750,exist_ok=True);os.chown(profile_dir,0,10001)
    profile_path=profile_dir/"profile.json"
    capture_path=config/"capture-ticket.json"

    def wait_released():
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            if authority_status(runtime)["busy"]==0:
                try:
                    fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK)
                    os.close(fd)
                    return
                except OSError:pass
            time.sleep(.05)
        raise RuntimeError("Independent source release not confirmed")

    def publish(path,row):
        temp=path.with_suffix(".new")
        write_json(temp,row,mode=0o640,gid=10001)
        temp.replace(path)

    with cifs() as (mount,share),sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            for case in ("import-full","image-full") if paired else ("import-full","import-selected","image-selected","image-pause-resume","image-cancel","image-full"):
                state=root/("browser-"+case);state.mkdir(mode=0o700);os.chown(state,10001,10001)
                name="browser-"+case
                job=uuid.uuid4().hex;preflight=uuid.uuid4().hex
                epoch=authority_status(runtime)["sources"][0]["connection"]
                expected=hashlib.sha256(payload).hexdigest()
                domain=[512,1024*1024] if case=="image-selected" else None
                is_import=case.startswith("import")
                contention=case in ("image-pause-resume","image-cancel")
                rate=524288 if contention else None
                imp={"name":name,"preflight":preflight,"job":job} if is_import else (
                    {"name":name+"-conflict","preflight":preflight,"job":uuid.uuid4().hex} if contention else None)
                img=None if is_import else {"name":name,"job":job,"receipt":job,"source_hash":expected,
                    "retries":0,"image_hash":None,"map_hash":None,"domain":domain,"max_read_rate":rate}
                st=mount.stat()
                profile={"version":1,"purpose":"disposable-dplus-browser","request":initial,"epoch":epoch,
                    "operator":1,"root":"root","parts":[],"parent":[st.st_dev,st.st_ino],
                    "expires":time.time()+800,"import":imp,"image":img}
                publish(profile_path,profile)
                capture_path.unlink(missing_ok=True)
                passwords={actor:secrets.token_urlsafe(24) for actor in ("operator","administrator")}
                run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-subj","/CN=127.0.0.1",
                     "-days","1","-keyout",str(state/"key.pem"),"-out",str(state/"cert.pem")])
                for path in (state/"key.pem",state/"cert.pem"):os.chown(path,10001,10001)
                common=["docker","run","--pull","never","--read-only","--cap-drop","ALL",
                        "--security-opt","no-new-privileges","--user","10001:10001","--pids-limit","96",
                        "--memory","1g","--cpus","2","--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=128m,mode=1777",
                        "--tmpfs","/run/xel-recovery:rw,noexec,nosuid,nodev,size=256m,nr_inodes=2048,mode=0700,uid=10001,gid=10001",
                        "--mount",f"type=bind,src={state},dst=/lab/state",
                        "--mount",f"type=bind,src={mount},dst=/archive",
                        "--mount",f"type=bind,src={runtime},dst=/run/xel-dplus,readonly",
                        "--mount",f"type=bind,src={profile_dir},dst=/etc/xel-dplus-review,readonly","--entrypoint","python"]
                run(common+["--rm","--network","none",image,"-c",SEED,json.dumps(passwords)],timeout=60)
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
                origin=f"https://127.0.0.1:{port}"
                container="xel-dplus-browser-"+uuid.uuid4().hex[:12]
                run(common+["-d","--network","host","--name",container,image,"-m","xel_importer","--state","/lab/state",
                            "serve","--mode","D+","--origin",origin,"--bind","127.0.0.1",
                            "--cert","/lab/state/cert.pem","--key","/lab/state/key.pem"],timeout=60)
                host=json.loads(run(["docker","inspect",container]).stdout)[0]["HostConfig"]
                assert host["ReadonlyRootfs"] and not host["Privileged"] and not host["Devices"] and not host["DeviceCgroupRules"]
                assert host["CapDrop"]==["ALL"] and host["Memory"]==1024**3 and host["NanoCpus"]==2*10**9
                errors=[];stop=threading.Event();pin_errors=[];pin_thread=None
                context=browser.new_context(ignore_https_errors=True,viewport={"width":390,"height":844} if "selected" in case else {"width":1366,"height":920})
                admin_context=browser.new_context(ignore_https_errors=True,viewport={"width":1366,"height":920})
                def pin(receipt,retries,read_rate):
                    path=mount/name/"disk.img";mp=mount/name/"disk.map"
                    try:
                        while not stop.wait(.025):
                            try:
                                fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
                                try:st=os.fstat(fd)
                                finally:os.close(fd)
                                fd=os.open(mp,os.O_RDONLY|os.O_NOFOLLOW)
                                try:
                                    mst=os.fstat(fd)
                                    assert stat.S_ISREG(mst.st_mode) and mst.st_nlink==1 and mst.st_size<=8*1024**2
                                    raw=os.read(fd,mst.st_size)
                                finally:os.close(fd)
                                assert stat.S_ISREG(st.st_mode) and st.st_nlink==1
                                if st.st_size!=len(payload) or not raw:continue
                            except FileNotFoundError:continue
                            publish(capture_path,{"connection":epoch,"job":receipt,"operator":1,"destination":"root",
                                "review":{"output":[st.st_dev,st.st_ino],"domain":domain,"retries":retries,"max_read_rate":read_rate,
                                          "map_sha256":hashlib.sha256(raw).hexdigest()}})
                            return
                    except BaseException as exc:pin_errors.append(exc)
                try:
                    for _ in range(100):
                        try:
                            if httpx.get(origin,verify=False,timeout=.5).status_code==200:break
                        except httpx.HTTPError:pass
                        time.sleep(.1)
                    else:raise RuntimeError("Normal packaged HTTPS application failed to listen")
                    # A receipt scoped for one protocol must not acquire the
                    # other protocol, even from a peer with the normal web UID.
                    wrong_op="acquire-capture" if is_import else "acquire"
                    wrong_job=preflight if is_import else job
                    probe_code=r"""import json,socket,sys
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
 s.settimeout(4);s.connect('/run/xel-dplus/authority/control.sock')
 with s.makefile('rwb') as f:
  f.write((sys.argv[1]+'\n').encode());f.flush()
  assert json.loads(f.readline())['ok'] is False
"""
                    run(["docker","exec",container,"python","-c",probe_code,json.dumps(
                        {"op":wrong_op,"job":wrong_job,"connection":epoch,"operator":1,"destination":"root"})])
                    assert authority_status(runtime)["busy"]==0
                    operator=context.new_page();admin=admin_context.new_page()
                    for page,actor in ((operator,"operator"),(admin,"administrator")):
                        page.on("pageerror",lambda error:errors.append(str(error)))
                        page.goto(origin)
                        page.locator('#login [name="username"]').fill(actor)
                        page.locator('#login [name="password"]').fill(passwords[actor])
                        page.locator('#login button').click()
                        page.locator("#workspace").wait_for(state="visible")
                    expect(admin.locator("#import-nav" if is_import else "#imaging-nav")).to_be_hidden()
                    if paired and is_import:
                        import lab_run23
                        assert operator.request.get(origin+"/api/diagnostics").json()["destinations"]["available"]==0
                    view="import-panel" if is_import else "image-panel"
                    navigate(operator,view)
                    headers={"Origin":origin,"X-Xel-Request":"1"}
                    src,=operator.request.get(origin+"/api/sources").json()["sources"]
                    request={"connection":src["id"],"root":"root","name":name}
                    if not is_import:request.update(capture_domain=domain,retries=0)
                    operator.locator("#once").click()
                    expect(operator.locator("#device-info")).to_contain_text("Allowed once")
                    route="/api/imports/inventory" if is_import else "/api/images/preflight"
                    assert operator.request.post(origin+route,headers=headers,data=request).status==403
                    assert admin.request.post(origin+route,headers=headers,data=request).status==403
                    navigate(operator,"destinations")
                    operator.locator('#request [name="path"]').fill("/archive")
                    operator.locator('#request button').click()
                    expect(operator.locator("#access-requests")).to_contain_text("pending")
                    navigate(admin,"destinations")
                    admin.locator("#access-pending select").select_option("root")
                    admin.locator("#access-pending").get_by_role("button",name="Approve",exact=True).click()
                    expect(admin.locator("#access-grants")).to_contain_text("Scoped CIFS lab")
                    operator.reload()
                    if paired and is_import:
                        lab_run23.wizard(operator,origin,"D+")
                    navigate(operator,view)
                    # Explicit renewed attachment intent; wrong destination/name denied.
                    controls=operator.locator('#source-picker details')
                    if controls.get_attribute("open") is None:controls.locator("summary").click()
                    operator.locator("#revoke").click();expect(operator.locator("#device-info")).to_contain_text("Needs approval")
                    assert operator.request.post(origin+route,headers=headers,data=request).status==403
                    operator.locator("#once").click();expect(operator.locator("#device-info")).to_contain_text("Allowed once")
                    assert operator.request.post(origin+route,headers=headers,data={**request,"name":"different"}).status==403
                    if domain is not None:
                        assert operator.request.post(origin+route,headers=headers,data={**request,"capture_domain":None}).status==403
                    if is_import:
                        expect(operator.locator("#import-name")).to_have_value(name)
                        operator.locator("#inventory").click()
                        expect(operator.locator("#selection")).to_contain_text("HELLO.TXT",timeout=60000)
                        if paired:
                            import lab_run23
                            lab_run23.navigate_source(operator,evidence)
                        if case=="import-selected":
                            operator.locator("#all-files").uncheck()
                            operator.get_by_label("Folder · volume-01 / DOCS",exact=True).check()
                        operator.locator("#preview").click()
                        expect(operator.locator("#preflight")).to_contain_text("Ready to import",timeout=60000)
                        capture_panel(operator,"#import-panel",evidence/(name+"-preflight.png"))
                        operator.locator("#start").click()
                    else:
                        operator.locator("#image-next").click()
                        operator.locator("#image-name").fill(name)
                        if paired:
                            operator.locator("#disk-output summary").click()
                            operator.locator("#image-chain").select_option("metadata")
                        operator.locator("#image-preview").click()
                        expect(operator.locator("#image-preflight")).to_contain_text("selected work")
                        capture_panel(operator,"#image-panel",evidence/(name+"-preflight.png"))
                        pin_thread=threading.Thread(target=pin,args=(job,0,rate),daemon=True);pin_thread.start()
                        operator.locator("#image-start").click()
                    row=operator.locator(f'#jobs [data-job-id="{job}"]')
                    if case in ("image-pause-resume","image-cancel"):
                        expect(row).to_have_attribute("data-state","running",timeout=30000)
                        # Stop only once the independently authorized helper owns
                        # the source; at least one actual acquired block is needed.
                        deadline=time.monotonic()+30
                        while time.monotonic()<deadline:
                            try:
                                with (mount/name/"disk.img").open("rb") as fd:
                                    if fd.read(512)==payload[:512]:break
                            except FileNotFoundError:pass
                            time.sleep(.025)
                        else:raise RuntimeError("No actual acquired sector before stop")
                        conflict=operator.request.post(origin+"/api/imports/inventory",headers=headers,
                            data={"connection":src["id"],"root":"root","name":imp["name"]})
                        assert conflict.status==409 and "preview slot" in conflict.text(),conflict.text()
                        assert authority_status(runtime)["busy"]==1
                        if case.endswith("cancel"):
                            operator.once("dialog",lambda dialog:dialog.accept())
                            row.get_by_role("button",name="Cancel",exact=True).click()
                            terminal="cancelled"
                        else:
                            row.get_by_role("button",name="Pause",exact=True).click()
                            expect(row).to_have_attribute("data-state","interrupted",timeout=60000)
                            wait_released()
                            # Valid second authorized operation succeeds only after release.
                            allowed=operator.request.post(origin+"/api/imports/inventory",headers=headers,
                                data={"connection":src["id"],"root":"root","name":imp["name"]})
                            assert allowed.ok,allowed.text()
                            wait_released()
                            # Author a direct independent review while A
                            # is still present. Freeze only the browser's
                            # polling by navigating away; authenticated
                            # browser-context requests keep the real app and
                            # authority running and make supersession exact.
                            operator.goto("about:blank");admin.goto("about:blank")
                            direct=dict(img,receipt=uuid.uuid4().hex,retries=1,image_hash=digest(mount/name/"disk.img"),
                                        map_hash=digest(mount/name/"disk.map"),max_read_rate=None)
                            publish(profile_path,dict(profile,image=direct,expires=time.time()+800))
                            setup=operator.request.get(origin+"/api/setup").json()
                            assert setup['reviewed_c_imaging_pending'] and not setup['reviewed_c_imaging'],setup
                            decision=operator.request.post(origin+"/api/sources/decision",headers=headers,
                                data={"connection":src["id"],"decision":"once"})
                            assert decision.ok and decision.json()["authorization"]=="once",decision.text()
                            later=dict(direct,receipt=uuid.uuid4().hex,retries=2)
                            publish(profile_path,dict(profile,image=later,expires=time.time()+800))
                            setup=operator.request.get(origin+"/api/setup").json()
                            assert setup['reviewed_c_imaging_pending'] and not setup['reviewed_c_imaging'],setup
                            observed,=operator.request.get(origin+"/api/sources").json()['sources']
                            assert observed['id']==src['id'] and observed['authorization']=="ask",observed
                            print("PASS: direct paused D+ superseded review awaits separate operator intent",flush=True)
                            # An observed withdrawal must never reactivate the
                            # old receipt, but must retain the exact stopped
                            # context privately for a fresh independent review.
                            profile_path.unlink()
                            # Independently force the actual peer authority to
                            # observe withdrawal using the still-unused import
                            # worker receipt. Never read or keep a source FD.
                            deny_probe="""
import json,socket,struct,sys
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
    conn.settimeout(10);conn.connect('/run/xel-dplus/authority/control.sock')
    assert struct.unpack('3i',conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]==10002
    with conn.makefile('rwb') as stream:
        stream.write(sys.argv[1].encode()+b'\\n');stream.flush()
        reply=json.loads(stream.readline(65537));assert reply.get('ok') is False,reply
"""
                            old_request=json.dumps(dict(op='acquire',connection=epoch,job=imp['job'],operator=1,destination='root'))
                            run(['docker','exec',container,'python','-c',deny_probe,old_request],timeout=20)
                            setup=operator.request.get(origin+"/api/setup").json()
                            assert not any(setup[k] for k in ("reviewed_c_import","reviewed_c_imaging","reviewed_c_imaging_pending")),setup
                            replay=operator.request.post(origin+"/api/images/preflight",headers=headers,
                                data={"connection":src["id"],"root":"root","name":img["name"]})
                            assert replay.status in (403,409),replay.text()
                            publish(profile_path,profile)
                            run(['docker','exec',container,'python','-c',deny_probe,old_request],timeout=20)
                            setup=operator.request.get(origin+"/api/setup").json()
                            assert not any(setup[k] for k in ("reviewed_c_import","reviewed_c_imaging","reviewed_c_imaging_pending")),setup
                            # Independent retained-file review, not a browser-provided digest.
                            img=dict(img,receipt=uuid.uuid4().hex,retries=1,image_hash=digest(mount/name/"disk.img"),
                                     map_hash=digest(mount/name/"disk.map"),max_read_rate=None)
                            profile=dict(profile,image=img,expires=time.time()+800)
                            publish(profile_path,profile)
                            capture_path.unlink(missing_ok=True)
                            pin(img["receipt"],1,None)
                            setup=operator.request.get(origin+"/api/setup").json()
                            assert setup['reviewed_c_imaging_pending'] and not setup['reviewed_c_imaging'],setup
                            sources=operator.request.get(origin+"/api/sources").json()['sources']
                            assert len(sources)==1 and sources[0]['id']==src['id'] and sources[0]['reviewed_c_imaging_pending'],sources
                            operator.goto(origin);navigate(operator,"image-panel")
                            controls=operator.locator('#source-picker details')
                            if controls.get_attribute("open") is None:controls.locator("summary").click()
                            operator.locator("#revoke").click();expect(operator.locator("#device-info")).to_contain_text("Needs approval")
                            operator.locator("#once").click();expect(operator.locator("#device-info")).to_contain_text("Allowed once")
                            operator.reload();navigate(operator,"history-panel")
                            row.get_by_role("button",name="Resume",exact=True).click(timeout=15000)
                            terminal="completed"
                    else:terminal="completed"
                    expect(row).to_have_attribute("data-state",terminal,timeout=180000)
                    if pin_errors:raise pin_errors[0]
                    wait_released()
                    row.get_by_role("button",name="View report").click()
                    if is_import:
                        expect(operator.locator("#report-summary")).to_contain_text("completed")
                        capture_panel(operator,"#report-panel",evidence/(name+"-report.png"))
                        if paired:lab_run23.tree(share/name)
                        tree=share/name/"volume-01"
                        assert (tree/"DOCS/HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
                        assert (tree/"EMPTY").exists()==(case=="import-full")
                    else:
                        expect(operator.locator("#archive-report")).to_contain_text(terminal)
                        capture_panel(operator,"#archive-report-panel",evidence/(name+"-report.png"))
                        report=operator.request.get(origin+"/api/archive-jobs/"+job).json()
                        if terminal=="completed":
                            assert report["native_map_checkpoint"]["map_file_matches"],report
                            assert report["bytes_done"]==(domain[1] if domain else len(payload)),report
                            assert report["image"]["status"]==("partial" if domain else "complete"),report
                            if not domain:assert report["image"]["sha256"]==expected,report
                            if case=="image-pause-resume":assert report["native_retry_passes_reserved"]==1,report
                            if paired:
                                import lab_run23
                                assert report["acquisition_release_recorded"]
                                lab_run23.wait_chain(operator,origin,job)
                            else:
                                verified=operator.request.post(origin+"/api/images/"+job+"/verify",headers=headers)
                                assert verified.ok,verified.text()
                                assert verified.json()["matches"] and verified.json()["map_matches"],verified.json()
                            actual=(share/name/"disk.img").read_bytes()
                            if domain:
                                a,n=domain;assert actual[a:a+n]==payload[a:a+n] and actual[:a]==bytes(a) and actual[a+n:]==bytes(len(payload)-a-n)
                            else:assert actual==payload
                        else:assert report["image"]["sha256"] is None and not report["image"]["protected_mode"],report
                        if case=="image-full":
                            # Disable in the actual administrator browser, then
                            # browse and recover exclusively from the saved image.
                            navigate(admin,"settings-panel")
                            admin.locator("#dplus-toggle").click()
                            expect(admin.locator("#activation-status")).to_contain_text("disabled",timeout=30000)
                            if paired:
                                detach()
                                lab_run23.verify(operator,origin,job,headers)
                            operator.locator("#archive-report-close").click()
                            navigate(operator,"library-panel")
                            operator.get_by_role("button",name="Refresh library").click()
                            operator.locator("#image-library button").filter(has_text=name).click()
                            operator.get_by_role("button",name="Browse image").click()
                            expect(operator.locator("#recovery-entries")).to_contain_text("HELLO.TXT",timeout=30000)
                            if paired:lab_run23.navigate_image(operator,evidence)
                            operator.get_by_label("New recovery folder").fill("browser-recovered")
                            with operator.expect_response(lambda r:r.url==origin+"/api/images/"+job+"/recover" and r.request.method=="POST") as response:
                                operator.get_by_role("button",name="Start recovery",exact=True).click()
                            assert response.value.status==202,response.value.text()
                            kid=response.value.json()["job"]
                            expect(operator.locator(f'#jobs [data-job-id="{kid}"]')).to_have_attribute("data-state","completed",timeout=180000 if paired else 90000)
                            if paired:lab_run23.tree(share/"browser-recovered")
                            recovered=list((share/"browser-recovered").rglob("HELLO.TXT"))
                            assert len(recovered)==1 and recovered[0].read_bytes()==b"Saved on fixture-a\n"
                            child=operator.request.get(origin+"/api/archive-jobs/"+kid).json()
                            assert child["acquisition_job"]==job and child["acquisition_release_recorded"],child
                            navigate(operator,"library-panel")
                            operator.locator("#image-library button").filter(has_text=name).click()
                            operator.get_by_role("button",name="Browse image").click()
                            operator.get_by_role("combobox",name="Recovery method",exact=True).select_option("metadata")
                            expect(operator.locator("#recovery-entries")).to_contain_text("OST.TXT",timeout=30000)
                            operator.locator("#recover-all").uncheck()
                            operator.locator("#recovery-entries input[type=checkbox]").first.check()
                            operator.get_by_label("New recovery folder").fill("browser-deleted")
                            with operator.expect_response(lambda r:r.url==origin+"/api/images/"+job+"/recover" and r.request.method=="POST") as recovered_response:
                                operator.get_by_role("button",name="Start recovery",exact=True).click()
                            assert recovered_response.value.status==202,recovered_response.value.text()
                            deleted_job=recovered_response.value.json()["job"]
                            expect(operator.locator(f'#jobs [data-job-id="{deleted_job}"]')).to_have_attribute("data-state","completed",timeout=180000 if paired else 90000)
                            deleted_files=[p for p in (share/"browser-deleted").rglob("*") if p.is_file()]
                            assert len(deleted_files)==1 and deleted_files[0].read_bytes()==b"Deleted but still recoverable on fixture-a\n"
                            if paired:
                                lab_run23.search(operator,origin,job,headers)
                                lab_run23.verify_exports(share)
                                assert digest(share/name/"disk.img")==expected
                                assert not errors,errors
                                print("PASS: disabled D+ and detached same loop before saved image read",flush=True)
                                continue
                            # Same packaged state: refuse a live mode switch,
                            # then rehearse the stopped D+ -> C -> D+ transition.
                            backup=root/"browser-handoff";backup.mkdir(mode=0o700);os.chown(backup,10001,10001)
                            switch=common+["--rm","--network","none","--mount",f"type=bind,src={backup},dst=/backup",
                                           image,"-m","xel_importer","--state","/lab/state","switch-mode"]
                            to_c=["--from-mode","D+","--to-mode","C","--backup-to","/backup/to-c"]
                            assert run(switch+to_c,check=False).returncode!=0 and not (backup/"to-c").exists()
                            assert run(["docker","exec",manager_name,"python","-c","from pathlib import Path;assert not Path('/dev/sdz').exists()"]).returncode==0
                            run(["docker","stop","--time","30",container],timeout=45)
                            run(switch+to_c,timeout=60)
                            # Launch a normal C service on the stopped same
                            # state, without D+ sockets/config or any device.
                            c_common=[];i=0
                            while i<len(common):
                                if common[i]=="--mount" and any(target in common[i+1] for target in ("dst=/run/xel-dplus","dst=/etc/xel-dplus-review")):
                                    i+=2;continue
                                c_common.append(common[i]);i+=1
                            c_name=container+"-c"
                            run(c_common+["-d","--network","host","--name",c_name,image,"-m","xel_importer","--state","/lab/state",
                                          "serve","--mode","C","--origin",origin,"--bind","127.0.0.1",
                                          "--cert","/lab/state/cert.pem","--key","/lab/state/key.pem"])
                            c_context=browser.new_context(ignore_https_errors=True)
                            try:
                                for _ in range(100):
                                    try:
                                        if httpx.get(origin,verify=False,timeout=.5).status_code==200:break
                                    except httpx.HTTPError:pass
                                    time.sleep(.1)
                                else:raise RuntimeError("Stopped-transition C service did not start")
                                c_page=c_context.new_page();c_page.goto(origin)
                                c_page.locator('#login [name="username"]').fill("operator")
                                c_page.locator('#login [name="password"]').fill(passwords["operator"])
                                c_page.locator('#login button').click()
                                c_page.locator("#workspace").wait_for(state="visible")
                                c_setup=c_page.request.get(origin+"/api/setup").json()
                                assert c_setup["mode"]=="C" and not c_setup["live_usb"]
                                assert c_page.request.get(origin+"/api/sources").json()["sources"]==[]
                                assert run(["docker","exec",c_name,"python","-c","from pathlib import Path;assert not Path('/run/xel-dplus/authority/control.sock').exists()"]).returncode==0
                            finally:
                                c_context.close()
                                run(["docker","stop","--time","30",c_name],timeout=45,check=False)
                                run(["docker","rm","-f",c_name],check=False)
                            run(switch+["--from-mode","C","--to-mode","D+","--backup-to","/backup/to-dplus"],timeout=60)
                            check="""from pathlib import Path
from xel_importer.db import Database
db=Database(Path('/lab/state'))
with db.connect() as c:
 assert c.execute("SELECT mode FROM deployment WHERE id=1").fetchone()[0]=="D+"
 assert not c.execute("SELECT 1 FROM source_grants").fetchone()
 assert c.execute("SELECT 1 FROM root_review WHERE root_id='root'").fetchone()
 assert c.execute("SELECT COUNT(*) FROM jobs WHERE state='completed'").fetchone()[0]>=2
"""
                            run(common+["--rm","--network","none",image,"-c",check])
                            assert (backup/"to-c").is_dir() and (backup/"to-dplus").is_dir()
                            print("PASS: live switch refused, stopped packaged D+ to C to D+ with backups and revalidation",flush=True)
                            # Reopen normal service and use the same one button.
                            profile_path.unlink(missing_ok=True)
                            run(["docker","start",container])
                            for _ in range(100):
                                try:
                                    if httpx.get(origin,verify=False,timeout=.5).status_code==200:break
                                except httpx.HTTPError:pass
                                time.sleep(.1)
                            else:raise RuntimeError("D+ application did not restart")
                            admin.reload()
                            admin.locator('#login [name="username"]').fill("administrator")
                            admin.locator('#login [name="password"]').fill(passwords["administrator"])
                            admin.locator('#login button').click()
                            admin.locator("#workspace").wait_for(state="visible")
                            navigate(admin,"settings-panel")
                            admin.locator("#dplus-toggle").click()
                            for _ in range(100):
                                try:
                                    if authority_status(runtime)["sources"]:break
                                except OSError:pass
                                time.sleep(.1)
                            else:raise RuntimeError("D+ did not re-enable")
                    assert not errors,errors
                    print("PASS: normal packaged D+ HTTPS browser "+case+", independent CIFS/source oracle",flush=True)
                except BaseException:
                    print(run(["docker","logs",container],check=False).stderr[-8000:],flush=True)
                    raise
                finally:
                    stop.set()
                    if pin_thread:pin_thread.join(10)
                    context.close();admin_context.close()
                    run(["docker","rm","-f",container],timeout=30,check=False)
                    capture_path.unlink(missing_ok=True);profile_path.unlink(missing_ok=True)
        finally:browser.close()

