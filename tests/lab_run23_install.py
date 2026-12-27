"""Fresh installed C and D+ on a private disposable LAN, generated loop and one SMB export."""
import json
import os
from pathlib import Path
import sqlite3
import ssl
import subprocess
import sys
import time
import urllib.request
import uuid

from lab_run225_installed import install
from lab_run225_package import docker, verify_image

STATE = "/var/lib/xel-importer"
ADDRESS = "172.29.233.10"
ORIGIN = "https://" + ADDRESS + ":8765"


def run(*args, data="", refusal=None, timeout=90):
    result = subprocess.run(args, input=data, capture_output=True, text=True, timeout=timeout)
    if refusal is not None:
        assert result.returncode and refusal in result.stderr, result.stderr[-900:]
    elif result.returncode:
        raise RuntimeError(result.stderr[-1600:])
    return result.stdout.strip()


def tls_pair(area, env):
    tls = area / "tls"
    tls.mkdir()
    run("openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","2","-subj","/CN=Xel disposable CA",
        "-addext","basicConstraints=critical,CA:TRUE","-keyout",area/"ca.key","-out",tls/"ca.pem")
    run("openssl","req","-newkey","rsa:2048","-nodes","-subj","/CN="+ADDRESS,
        "-keyout",tls/"server.key","-out",area/"leaf.csr")
    extensions = area/"leaf.ext"
    extensions.write_text("basicConstraints=CA:FALSE\nsubjectAltName=IP:"+ADDRESS+",IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
    run("openssl","x509","-req","-in",area/"leaf.csr","-CA",tls/"ca.pem","-CAkey",area/"ca.key",
        "-set_serial","17","-days","1","-extfile",extensions,"-out",tls/"server.pem")
    os.chown(tls/"server.key",10001,10001)
    (tls/"server.key").chmod(0o600)
    home = area/"client"
    home.mkdir(mode=0o700)
    os.chown(home,10001,10001)
    env["HOME"] = str(home)
    env["NODE_EXTRA_CA_CERTS"] = str(tls/"ca.pem")
    # Chromium uses a user-local NSS database. Never change host trust.
    for location in (".pki/nssdb",".local/share/pki/nssdb"):
        path = home/location
        prefix = ["setpriv","--reuid=10001","--regid=10001","--clear-groups","--no-new-privs"]
        run(*prefix,"mkdir","-p",path)
        run(*prefix,"certutil","-N","--empty-password","-d","sql:"+str(path))
        run(*prefix,"certutil","-A","-n","Disposable CA","-t","C,,","-d","sql:"+str(path),"-i",tls/"ca.pem")
    return tls


def snapshot(state):
    with sqlite3.connect((state/"state.sqlite").as_uri()+"?mode=ro",uri=True) as db:
        return {name:db.execute("SELECT * FROM "+name+" ORDER BY rowid").fetchall()
                for name in ("users","user_roles","roots","root_grants","jobs","imports","import_plan_entries")}


def check_stopped(state,mode):
    with sqlite3.connect((state/"state.sqlite").as_uri()+"?mode=ro",uri=True) as db:
        assert db.execute("SELECT mode, activation_requested FROM deployment").fetchone()==(mode,0)
        for table in ("sessions","source_grants","reservations"):
            assert not db.execute("SELECT 1 FROM "+table).fetchone()
        assert db.execute("SELECT root_id FROM root_review").fetchall()==[("root",)]
        assert not db.execute("SELECT 1 FROM connections WHERE attached").fetchone()


def recheck_port(mode):
    # These imports resolve to the verified offline modules and generated observations.
    import tempfile
    if mode=="C":
        from test_run6 import SysfsFixture
        with tempfile.TemporaryDirectory() as directory:
            fixture=SysfsFixture(Path(directory))
            fixture.partition()
            assert fixture.inv.scan()[0].eligible
            for protected in ('/','/var/lib/xel-importer','/mnt/pool'):
                fixture.mountinfo.write_text(f"1 0 8:1 / {protected} rw - ext4 /dev/sda1 rw\n")
                assert not fixture.inv.scan()[0].eligible
            fixture.mountinfo.write_text("")
            assert fixture.inv.scan()[0].eligible
            (fixture.disk/"holders/dm-0").mkdir()
            assert not fixture.inv.scan()[0].eligible
            (fixture.disk/"holders/dm-0").rmdir()
            (fixture.device/"devpath").write_text("5")
            denied,=fixture.inv.scan()
            assert not denied.eligible and denied.reason=="PORT_NOT_APPROVED"
            (fixture.device/"devpath").write_text("2")
            (fixture.disk/"ro").write_text("0")
            assert fixture.inv.scan()[0].reason=="BLOCK_READ_ONLY_REQUIRED"
    else:
        from test_dplus_hotplug import policy_row,source
        from xel_importer.dplus_hotplug import HostHotplugPolicy,admit
        policy=HostHotplugPolicy.parse(policy_row())
        admit(policy,source())
        for changed in (source(port="usb1/5"),source(read_only=False),source(in_use=True),source(usb_mass_storage=False),source(pool_member=True)):
            try:admit(policy,changed)
            except ValueError:continue
            raise AssertionError("Changed D+ observation admitted")
    print("PASS: fresh port and missing read-only denials, mounted or in-use system storage excluded",mode,flush=True)


def handover(cli, state, first):
    before = snapshot(state)
    assert len(before["jobs"]) == 1
    second = "D+" if first == "C" else "C"
    for old,new in ((first,second),(second,first)):
        args = ["switch-mode","--from-mode",old,"--to-mode",new,"--backup-to","/backup/"+old]
        cli(*args,uid=10003,refusal="State directory must be owned")
        cli(*args)
        check_stopped(state,new)
        recheck_port(new)
        cli("serve","--mode",old,"--origin","https://127.0.0.1:8765","--cert","/tls/server.pem","--key","/tls/server.key",refusal="Deployment mode differs",timeout=12)
        cli("review-root","--id","root")
        cli(verify_mode=new)
        cli(fault_mode=new)
        assert snapshot(state)==before
    rollback = state.parent/"rollback"
    rollback.mkdir(mode=0o700)
    os.chown(rollback,10001,10001)
    cli("restore","--from-backup","/backup/"+first,"--rollback-exact",target=rollback)
    check_stopped(rollback,first)
    assert snapshot(rollback)==before
    print("PASS: stopped",first,second,first,"private owner, backup, root review, grants invalidated, rollback",flush=True)


def usb_observation(area,loop):
    """Model only USB ancestry. Geometry, generation and RO come from the owned loop."""
    from dataclasses import replace
    from test_run6 import SysfsFixture
    assert loop.name.startswith("loop") and loop.name[4:].isdecimal()
    assert loop.dev==(7,int(loop.name[4:])) and loop.read_only and loop.eligible and not loop.partitions
    fixture=SysfsFixture(area/"inventory")
    for key,value in {"dev":"%d:%d"%loop.dev,"diskseq":loop.diskseq,"size":loop.size//512,
                      "queue/logical_block_size":loop.sector}.items():
        (fixture.disk/key).write_text(str(value))
    link=fixture.block/"sda"
    assert link.is_symlink() and link.resolve()==fixture.disk
    link.unlink()
    link.symlink_to(os.path.relpath(fixture.disk,fixture.block))
    row,=fixture.inv.scan()
    assert (row.dev,row.diskseq,row.size,row.sector,row.read_only,row.eligible)==(
        loop.dev,loop.diskseq,loop.size,loop.sector,True,True)
    return replace(row,path=str(Path("/sys")/fixture.disk.relative_to(fixture.sys)))


def launch(image, credentials, uid, gid, params, remote, env):
    from xel_importer.dplus_authority import DYNAMIC_SOCKET
    from xel_importer.dplus_profile import PROFILE
    from xel_importer.c_authority import SOCKET
    from xel_importer.c_profile import PROFILE as guest_profile
    verify_image(image)
    assert (uid,gid)==(10001,10001) and remote is None
    row=json.loads(params.read_text())
    mode=row["mode"]
    assert mode in ("C","D+") and row["case"] in ("gpt","gpt-auto","gpt-auto-selected","two","connected","pressure") and row["mounted"]
    state,mount=Path(row["state"]),Path(row["root"])
    assert mount.is_mount() and mount.parent.name.startswith("xel-run225-cifs-")
    area=params.parent
    bundle=Path(os.environ["XEL_CLEAN_BUNDLE"])
    install(bundle,".config.tar.gz",area/"installed")
    installer=area/"installed/deployment/standalone/guest_install.py"
    tls=tls_pair(area,env)
    config=area/"web.json"
    assert bool(list(state.iterdir()))==row["restart"]
    prepare=[sys.executable,"-B",str(installer),"--mode",mode,"--state",state,"--tls",tls,
             "--bundle",bundle,"--origin",ORIGIN,"--output",config,"--archive"]
    run(*prepare,area/"client",refusal="Archive must be an existing writable CIFS mount")
    assert not config.exists()
    run(*prepare,mount,timeout=160)
    service=json.loads(config.read_text())["services"]["web"]
    assert service["ports"]==[ADDRESS+":8765:8765"]
    # Preserve the reviewed host mount path and use a private bridge without any published port.
    service.pop("ports")
    service["networks"]={"private":{"ipv4_address":ADDRESS}}
    service["volumes"][2]["target"]=str(mount)
    def readonly(src,dst):
        service["volumes"].append(dict(type="bind",source=str(src),target=str(dst),read_only=True,
                                       bind={"create_host_path":False}))
    if mode=="C":
        assert row["record"]["port"]=="usb1/2" and row["record"]["read_only"]
        for sub in ("class/block","devices"):
            readonly(area/"inventory/sys"/sub,Path("/sys")/sub)
        policy=area/"policy.json"
        ports=[item["port"] for item in row["jobs"]] if row["case"] in ("two","connected","pressure") else ["usb1/2"]
        policy.write_text(json.dumps(dict(controller="0000:00:14.0",ports=ports)))
        readonly(policy,"/etc/xel-importer/c-source-policy.json")
        readonly(SOCKET.parent,SOCKET.parent)
        readonly(guest_profile.parent,guest_profile.parent)
        assert "entrypoint" not in service and service["command"][:3]==["serve","--mode","C"]
        print("PASS: standard guest entry point, read-only generated USB metadata and real event monitor required",flush=True)
    else:
        readonly(DYNAMIC_SOCKET.parent.parent,DYNAMIC_SOCKET.parent.parent)
        readonly(PROFILE.parent,PROFILE.parent)
    private=area/"private-lan.json"
    private.write_text(json.dumps(dict(services={"web":service},networks={"private":{
        "internal":True,"ipam":{"config":[{"subnet":"172.29.233.0/24"}]}}})))
    backup=area/"backups"
    backup.mkdir(mode=0o700)
    os.chown(backup,uid,gid)
    def cli(*command,uid=10001,target=state,verify_mode=None,fault_mode=None,**kwargs):
        if fault_mode:
            # No archive mount. The independently started process cannot locate any runtime tool.
            diagnostic="""
import sys,json,os
from pathlib import Path
from xel_importer.db import Database
from xel_importer.diagnostics import report
db=Database(Path('/var/lib/xel-importer'))
os.environ["PATH"]="/missing-tools"
result=report(db,1,sys.argv[1],True)
assert not any(result["dependencies"].values())
assert result["destinations"]["available"]==0
assert all(result["setup_steps"][i]["status"]=="Blocked" for i in [3,4])
assert {"DESTINATION_UNAVAILABLE","DEPENDENCY_DDRESCUE_MISSING"} <= {i["code"] for i in result["issues"]}
assert all(s not in json.dumps(result) for s in ("/var/lib/xel-importer","/missing-tools","//127.0.0.1/archive",sys.argv[2]))
"""
            docker("run","--rm","--network=none","--pull=never","--read-only","--cap-drop=ALL",
                   "--security-opt=no-new-privileges","--user","10001:10001","-v",f"{target}:{STATE}",
                   "--entrypoint","python",image,"-c",diagnostic,fault_mode,str(mount))
            print("PASS: missing share and tools block readiness with redacted diagnostics",fault_mode,flush=True)
            return
        if verify_mode:
            port="8765"
            c=docker("run","-d","--network=none","--pull=never","--read-only","--cap-drop=ALL",
                     "--security-opt=no-new-privileges","--user","10001:10001","--tmpfs","/tmp:rw,noexec,nosuid,nodev",
                     "-v",f"{tls}:/tls:ro","-v",f"{target}:{STATE}","-v",f"{mount}:{mount}",image,
                     "serve","--mode",verify_mode,"--origin","https://127.0.0.1:"+port,
                     "--cert","/tls/server.pem","--key","/tls/server.key")
            try:
                # The destination mode is deliberately device-free during the ownership check.
                probe="""
import sys,ssl,time,urllib.request
url='https://127.0.0.1:8765'
ctx=ssl.create_default_context(cafile='/tls/ca.pem')
for i in range(60):
    try:
        assert urllib.request.urlopen(url,context=ctx,timeout=2).status==200
        break
    except OSError:time.sleep(.2)
else:raise RuntimeError('No restart')
from pathlib import Path
from xel_importer.db import Database
from xel_importer.diagnostics import report
db=Database(Path('/var/lib/xel-importer'))
with db.connect() as conn:
    assert conn.execute('SELECT mode FROM deployment').fetchone()[0]==sys.argv[1]
    assert not conn.execute('SELECT 1 FROM connections WHERE attached').fetchone()
    assert not conn.execute('SELECT 1 FROM source_grants').fetchone()
health=report(db,1,sys.argv[1],False)
assert health['destinations']['available']==1 and not health['activation']['effective']
"""
                docker("exec",c,"python","-c",probe,verify_mode)
            finally:
                docker("stop","--time","20",c)
                docker("rm",c)
            return

        return run("docker","run","-i","--rm","--network=none","--pull=never","--read-only","--cap-drop=ALL",
                   "--security-opt=no-new-privileges","--user",f"{uid}:{uid}","--tmpfs","/tmp:rw,noexec,nosuid,nodev",
                   "-v",f"{tls}:/tls:ro","-v",f"{target}:{STATE}","-v",f"{mount}:{mount}","-v",f"{backup}:/backup",image,*command,**kwargs)
    if row["restart"]:
        credentials={}
    else:
        for name in ("operator","administrator"):
            cli("create-user","--username",name,data=(credentials[name]+"\n")*2)
        cli("set-admin","--username","administrator")
        grant=[] if row["case"]=="gpt" else ["--user","operator"]
        cli("grant-share","--id","root","--label","Scoped CIFS lab","--mount",str(mount),
            "--source","//127.0.0.1/archive",*grant)
    if mode=="D+" and row["case"]=="gpt":
        from lab_run225_installed import exercise
        base=area/"manager"
        base.mkdir()
        install(bundle,".dplus-disabled.tar.gz",base/"companion")
        (base/"empty/class/block").mkdir(parents=True)
        exercise(base,image,mode,lifecycle=DplusControl(state,tls,credentials))
    project="xel-clean-"+uuid.uuid4().hex[:12]
    observer_process=None
    compose=["docker","compose","-p",project,"-f",str(private)]
    try:
        run(*compose,"up","-d","--no-build","--pull","never")
        container=run(*compose,"ps","-aq","web")
        info,=json.loads(docker("inspect",container))
        host=info["HostConfig"]
        assert info["Image"]==image and host["ReadonlyRootfs"] and not host["Privileged"] and not host["Devices"]
        assert not host["DeviceCgroupRules"] and host["CapDrop"]==["ALL"] and not host["PortBindings"]
        if mode=="C":
            inspection="""
from xel_importer.c_source import GuestPolicy,LinuxInventory,KernelMonitor
from pathlib import Path
import sys
policy=GuestPolicy.load()
monitor=KernelMonitor()
inventory=LinuxInventory(policy)
print('Guest swap entries',len(Path('/proc/swaps').read_text().splitlines())-1,flush=True)
rows=inventory.scan()
assert len(rows)==len(sys.argv)-1 and all(r.eligible for r in rows) and sorted(str(r.diskseq) for r in rows)==sorted(sys.argv[1:]),rows
print('PASS: packaged C policy, inventory, kernel monitor and exact read-only generation')
"""
            records=[r["record"] for r in row["jobs"]] if row["case"] in ("two","connected","pressure") else [row["record"]]
            print(docker("exec",container,"python","-c",inspection,*(str(r["diskseq"]) for r in records)),flush=True)
            observer="""
from xel_importer.c_source import KernelMonitor
import time,select,re
monitor=KernelMonitor()
print('Independent C kernel observer active',flush=True)
for _ in range(120):
    if not select.select([monitor.sock],[],[],3)[0]:continue
    events=monitor.changed()
    if events is True:print('Uncertain block event',flush=True)
    elif events:
        for path,kind in events:
            label=path if re.fullmatch('/devices/virtual/block/loop[0-9]+',path) else 'other'
            print('Observed block event',kind,label,flush=True)
"""
            observer_process=subprocess.Popen(["docker","exec",container,"python","-u","-c",observer])
        context=ssl.create_default_context(cafile=str(tls/"ca.pem"))
        for _ in range(75):
            try:
                with urllib.request.urlopen(ORIGIN,context=context,timeout=3) as reply:
                    assert b"Xel USB Importer" in reply.read()
                break
            except OSError:time.sleep(.25)
        else:raise RuntimeError("Private HTTPS startup failed")
        other="D+" if mode=="C" else "C"
        cli("switch-mode","--from-mode",mode,"--to-mode",other,"--backup-to","/backup/live",
            refusal="Another instance owns this state directory")
        assert not (backup/"live").exists()
        row["trusted_install"]=True
        params.write_text(json.dumps(row))
        subprocess.run([sys.executable,"-B",str(Path.cwd()/"lab_run225_package.py"),str(params),ORIGIN],
            input=json.dumps(credentials),text=True,user=uid,group=gid,extra_groups=[],env=env,check=True,timeout=950 if row["case"]=="pressure" else 320 if row["case"]=="connected" else 240)
        print("PASS: installed",mode,"verified LAN certificate, live handover refused, no devices or capabilities",flush=True)
    except BaseException:
        with sqlite3.connect((state/"state.sqlite").as_uri()+"?mode=ro",uri=True) as db:
            print("Observation events",db.execute("SELECT kind, COUNT(*) FROM source_events GROUP BY kind").fetchall(),flush=True)
            print("Connection status",db.execute("SELECT attached, COUNT(*) FROM connections GROUP BY attached").fetchall(),flush=True)
            print("Job outcomes",db.execute("SELECT state, COUNT(*) FROM jobs GROUP BY state").fetchall(),flush=True)
        print(run(*compose,"logs","--tail","20","web")[-1600:],flush=True)
        raise
    finally:
        run(*compose,"down","--timeout","30")
        if observer_process is not None:observer_process.wait(timeout=15)
    # Full handover is outside the authority context, after verified release.
    return cli


# This is a separate capability-free phase on the same installed database.
# No source, sockets, public port or Docker control enter the web process.
CONTROL_CLIENT=r"""
import json,os,ssl,subprocess,sys,time,urllib.error,urllib.request
from pathlib import Path
assert os.geteuid()==10001
assert int(next(l for l in Path('/proc/self/status').read_text().splitlines() if l.startswith('CapEff:')).split()[1],16)==0
credentials,before,after=json.load(sys.stdin)
url='https://127.0.0.1:8765'
context=ssl.create_default_context(cafile='/tls/ca.pem')
def request(path,cookie=None,data=None):
    headers={'Origin':url,'X-Xel-Request':'1','Content-Type':'application/json'}
    if cookie:headers['Cookie']=cookie
    body=None if data is None else json.dumps(data).encode()
    return urllib.request.urlopen(urllib.request.Request(url+'/api/'+path,body,headers),context=context,timeout=8)
server=subprocess.Popen([sys.executable,'-m','xel_importer','--state','/var/lib/xel-importer',
    'serve','--mode','D+','--origin',url,'--cert','/tls/server.pem','--key','/tls/server.key'])
try:
    for _ in range(80):
        if server.poll() is not None:raise RuntimeError('Installed web process exited early')
        try:
            if urllib.request.urlopen(url,context=context,timeout=3).status==200:break
        except OSError:time.sleep(.1)
    else:raise RuntimeError('No verified HTTPS response')
    for actor in ('operator','administrator'):
        with request('login',data=dict(username=actor,password=credentials[actor])) as r:
            cookie=r.headers['Set-Cookie'].split(';')[0]
        status=json.load(request('activation',cookie))
        assert status['requested']==before and status['effective']==before
        assert status['state']==('waiting' if before else 'disabled'),status
        if after is None:continue
        if actor=='operator':
            try:request('activation',cookie,dict(requested=after))
            except urllib.error.HTTPError as e:assert e.code==403
            else:raise RuntimeError('Non-admin activation')
        else:
            changed=json.load(request('activation',cookie,dict(requested=after)))
            assert changed['effective']==after and changed['requested']==after
finally:
    server.terminate()
    assert server.wait(timeout=15) in (0,-15)
"""


class DplusControl:
    def __init__(self,state,tls,credentials):
        self.state,self.tls,self.credentials=state,tls,credentials

    def mounts(self):
        return ["--mount",f"type=bind,src={self.state},dst={STATE}",
                "--mount",f"type=bind,src={self.tls},dst=/tls,readonly"]

    def visit(self,container,before,after):
        docker("exec","-i","--user","10001:10001","--workdir","/opt/xel-importer",
               "-e","PYTHONPATH=/opt/xel-importer",container,"python","-B","-c",CONTROL_CLIENT,
               data=json.dumps([self.credentials,before,after]))
        print("PASS: installed HTTPS helper state",before,"change",after,flush=True)
