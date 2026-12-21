"""Exercise the installed runtime over loopback HTTPS using only stdlib + app.

No test-only Python packages, devices, Internet access or host mounts required.
Run from the exported container as the non-root application identity.
"""
from datetime import datetime, timedelta, timezone
import http.cookiejar
import json
import os
from pathlib import Path
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from xel_importer import raw_fixture
from xel_importer.tool_engines import TOOLS

def require(condition,reason):
    if not condition:raise RuntimeError(reason)

def run(*args,**kwargs):
    return subprocess.run(args,check=True,capture_output=True,timeout=30,**kwargs)

def main():
    with tempfile.TemporaryDirectory(prefix="xel-offline-smoke-") as tmp:
        base=Path(tmp);state=base/"state";password="disposable-package-test-only"
        cli=[sys.executable,"-m","xel_importer","--state",str(state)]
        run(*cli,"init","--demo",input=(password+"\n"+password+"\n").encode())
        ca,ca_key,cert,key,csr=[base/n for n in ("ca.crt","ca.key","tls.crt","tls.key","tls.csr")]
        run("openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=Xel Package Test CA",
            "-addext","basicConstraints=critical,CA:TRUE","-keyout",str(ca_key),"-out",str(ca))
        run("openssl","req","-newkey","rsa:2048","-nodes","-subj","/CN=127.0.0.1","-keyout",str(key),"-out",str(csr))
        ext=base/"ext.cnf";ext.write_text("subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
        run("openssl","x509","-req","-in",str(csr),"-CA",str(ca),"-CAkey",str(ca_key),"-CAcreateserial",
            "-days","1","-extfile",str(ext),"-out",str(cert))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        origin=f"https://127.0.0.1:{port}"
        jar=http.cookiejar.CookieJar()
        client=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(ca))),urllib.request.HTTPCookieProcessor(jar))
        with (base/"server.log").open("w+") as log:
            process=subprocess.Popen([*cli,"serve","--origin",origin,"--cert",str(cert),"--key",str(key)],stdout=log,stderr=log)
            def request(path,payload=None,expected=200,csrf=True,raw=False):
                headers={}
                if payload is not None:
                    headers["Content-Type"]="application/json"
                    if csrf:headers.update({"Origin":origin,"X-Xel-Request":"1"})
                req=urllib.request.Request(origin+path,data=None if payload is None else json.dumps(payload).encode(),headers=headers)
                try:r=client.open(req,timeout=8)
                except urllib.error.HTTPError as exc:r=exc
                with r:
                    body=r.read()
                    require(r.code==expected,f"{path}: HTTP {r.code}, expected {expected}")
                    return body if raw else json.loads(body)
            def wait(path):
                for _ in range(600):
                    result=request(path)
                    if result["state"] not in ("queued","running"):
                        require(result["state"]=="completed",f"{path}: {result.get('detail','Job did not complete')}")
                        return result
                    time.sleep(.05)
                raise RuntimeError(f"{path}: timed out")
            try:
                for _ in range(100):
                    require(process.poll() is None,"Packaged server exited early")
                    try:
                        require(b"Xel USB Importer" in request("/",raw=True),"Packaged HTML missing")
                        break
                    except urllib.error.URLError:time.sleep(.1)
                else:raise RuntimeError("HTTPS server did not start")
                require(bool(request("/assets/app.js",raw=True)),"Packaged JavaScript missing")
                require(bool(request("/assets/style.css",raw=True)),"Packaged CSS missing")
                request("/api/images",expected=401)
                request("/api/login",{"username":"xel","password":password},expected=403,csrf=False)
                request("/api/login",{"username":"xel","password":password})
                require(any(c.secure for c in jar),"Secure session cookie not set")
                setup=request("/api/setup")
                require(not setup["live_usb"],"Physical USB gate unexpectedly enabled")
                if "--allow-missing-tools" not in sys.argv:
                    require(all(setup["tools"].get(t) for t in TOOLS),"Packaged native executable unavailable")
                request("/api/import-settings",{"min_free_bytes":0})
                with sqlite3.connect(state/"state.sqlite") as db:
                    event=db.execute("SELECT actor,scope,before,after FROM settings_events ORDER BY id DESC LIMIT 1").fetchone()
                    require(event is not None and event[0]==1 and event[1]=="space" and json.loads(event[3])=={"min_free_bytes":0},"Packaged administrator setting was not durably audited")
                prefs=request("/api/performance")
                if "--allow-missing-tools" not in sys.argv:
                    require(prefs["hard_limits_match"],"Package aggregate cgroup mismatch")
                require(prefs["effective_slots"]==2,"Default queue limit mismatch")
                sources=request("/api/sources")["sources"]
                for d in sources:request("/api/sources/decision",{"connection":d["id"],"decision":"once"})
                future=(datetime.now(timezone.utc)+timedelta(seconds=2)).isoformat()
                scheduled=[]
                for idx,d in enumerate(sources):
                    scheduled.append(request("/api/images",{"connection":d["id"],"root":"demo","name":"Parallel "+str(idx),"local_time":future,"timezone":"UTC"},expected=202)["job"])
                for job in scheduled:wait("/api/archive-jobs/"+job)
                report=request("/api/jobs/"+scheduled[0]+"/report")
                require(bool(report["provenance"]["controls"]["started"]),"Missing persisted start time")
                require(b"provenance" in request("/api/jobs/"+scheduled[0]+"/report?format=csv",raw=True),"Missing report CSV")
                print("PASS: packaged queue, two scheduled images, durable reports and resource settings")

                source=request("/api/sources")["sources"][0]["id"]
                request("/api/sources/decision",{"connection":source,"decision":"revoke"})
                body={"connection":source,"root":"demo","name":"Package import","selection":None}
                request("/api/imports/preflight",body,expected=403)
                request("/api/sources/decision",{"connection":source,"decision":"once"})
                preview=request("/api/imports/preflight",body)
                require(preview["can_start"],"Import preview rejected")
                job=request("/api/imports",body,expected=202)["job"]
                report=wait("/api/imports/"+job)
                require(report["verified_files"]==preview["files"],"File inventory mismatch")
                request("/api/sources/decision",{"connection":source,"decision":"once"})
                image={"connection":source,"root":"demo","name":"Package image"}
                request("/api/images/preflight",image)
                job=request("/api/images",image,expected=202)["job"]
                capture=wait("/api/archive-jobs/"+job)
                if "--allow-missing-tools" not in sys.argv:
                    require("GNU ddrescue executed" in capture["detail"],"Native application imaging worker did not run")
                request("/api/sources/release",{"connection":source})
                require(request("/api/images/"+job+"/verify",{})["matches"],"Saved image digest mismatch")
                require(request("/api/images/"+job+"/inspect")["supported"],"Image not browsable")
                root=state/"demo-archive"
                test_file=root/"registered-sample.img";test_file.write_bytes(raw_fixture.whole_disk("fixture-b"))
                registered=request("/api/images/register-job",{"root":"demo","filename":test_file.name,"label":"Registered sample","tags":["package"]},expected=202)
                wait("/api/archive-jobs/"+registered["job"])
                verify=request("/api/images/"+registered["image"]+"/verify-job",{},expected=202)
                wait("/api/archive-jobs/"+verify["job"])
                require(test_file.read_bytes()==raw_fixture.whole_disk("fixture-b"),"Catalog changed source")
                print("PASS: packaged managed image indexing and SHA-256 verification")
                # Actual installed HTTPS API and managed writer with confined
                # native recovery. Dedicated test tmpfs, no host devices.
                if "--allow-missing-tools" not in sys.argv:
                    import base64,hashlib
                    for mode,tail in (("whole",17),("free",18)):
                        clone=bytearray(raw_fixture.whole_disk("fixture-b"));clone[-1]=tail
                        allocated=b"%PDF-1.4\n% allocated negative sample\n%%EOF\n"
                        pos=raw_fixture.cluster(2)+64;clone[pos:pos+32]=raw_fixture.entry("ALLOC.PDF",0x20,3,len(allocated))
                        pos=raw_fixture.cluster(3);clone[pos:pos+512]=allocated.ljust(512,b"\0")
                        clone=bytes(clone)
                        src=root/f"generic-{mode}.img";src.write_bytes(clone)
                        r=request("/api/images/register-job",{"root":"demo","filename":src.name,"label":"Native "+mode},expected=202)
                        wait("/api/archive-jobs/"+r["job"]);iid=r["image"]
                        items=request("/api/images")["images"]
                        require(next(i for i in items if i["id"]==iid)["native_recovery_available"],"Confined runtime unavailable")
                        scan=request("/api/images/"+iid+"/search/start-native-"+mode,{})
                        for _ in range(600):
                            scan=request("/api/images/"+iid+"/search/status",{})
                            if not scan["running"]:break
                            time.sleep(.05)
                        require(not scan["running"] and not scan["error"] and scan["offset"]==len(clone),"Native scan failed: "+str(scan.get("error")))
                        require(scan["backend"]=="photorec" and "native_payloads" not in scan,"Private candidate cache exposed")
                        expected={hashlib.sha256(clone[e["offset"]:e["offset"]+e["bytes"]]).hexdigest():clone[e["offset"]:e["offset"]+e["bytes"]]
                                  for e in raw_fixture.signatures(raw_fixture.whole_disk("fixture-b"),["pdf","png"],mode=="free")}
                        allocated_hash=hashlib.sha256(allocated).hexdigest()
                        if mode=="whole":expected[allocated_hash]=allocated
                        else:require(not any(e["sha256"]==allocated_hash for e in scan["entries"]),"Free-only scan returned known allocated file")
                        # The independent fixture bytes, not native output names, are authoritative.
                        entries=[e for e in scan["entries"] if e["sha256"] in expected]
                        require({e["sha256"] for e in entries}==set(expected),"Native scan missed a known candidate")
                        for entry in entries:
                            pv=request("/api/images/"+iid+"/preview",{"mode":"carve","entry":entry["id"],"offset":0})
                            require(base64.b64decode(pv["data"])==expected[entry["sha256"]],"Native preview bytes differ")
                        child=request("/api/images/"+iid+"/recover",{"root":"demo","name":"Native recovered "+mode,"mode":"carve","selection":[e["id"] for e in entries]},expected=202)
                        report=wait("/api/archive-jobs/"+child["job"])
                        require(report["recovery_provenance"]=="reconstructed signature candidate" and report["recovery_engine"]=="photorec" and report["recovery_domain"]==mode,"Candidate provenance missing")
                        require(all((root/("Native recovered "+mode)/Path(*e["path"])).read_bytes()==expected[e["sha256"]] for e in entries),"Native selected output differs")
                        require(src.read_bytes()==clone,"Native scan changed saved image")
                        print("PASS: installed confined PhotoRec "+mode+", selected HTTPS preview and managed verified writer")
                    lost=bytearray(raw_fixture.whole_disk("fixture-a"));lost[446:510]=bytes(64)
                    src=root/"lost-partition.img";src.write_bytes(lost)
                    r=request("/api/images/register-job",{"root":"demo","filename":src.name,"label":"Missing partition"},expected=202)
                    wait("/api/archive-jobs/"+r["job"]);iid=r["image"]
                    layout=request("/api/images/"+iid+"/discover",{})
                    require((layout["start_sector"],layout["sectors"])==(32,8192),"Lost partition layout differs")
                    view=request("/api/images/"+iid+"/inspect")
                    require(view["supported"] and "Recovered FAT16 candidate" in view["partitions"][0]["status"],"Recovered partition not readable")
                    child=request("/api/images/"+iid+"/recover",{"root":"demo","name":"Recovered partition","mode":"extract"},expected=202)
                    wait("/api/archive-jobs/"+child["job"])
                    require((root/"Recovered partition"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n","Recovered partition file bytes differ")
                    require(src.read_bytes()==lost,"Lost partition input changed")
                    print("PASS: installed confined TestDisk missing partition, independent TSK slice and managed verified writer")
                # A larger sparse raw image is catalogued with 4Kn geometry
                # while actual filesystem parsing remains explicitly gated.
                import struct
                large=root/"large-sparse.img"
                with large.open("wb") as f:
                    f.truncate(128*1024**2+4096)
                    mbr=bytearray(4096);struct.pack_into("<B3sB3sII",mbr,446,0,b"\0"*3,0x83,b"\0"*3,1,100)
                    mbr[510:512]=b"\x55\xaa";f.seek(0);f.write(mbr)
                item=request("/api/images/register-job",{"root":"demo","filename":large.name,"label":"Large 4Kn","sector":4096,"tags":["geometry"]},expected=202)
                wait("/api/archive-jobs/"+item["job"])
                layout=request("/api/images/"+item["image"]+"/inspect")
                require(not layout["supported"] and layout["partitions"][0]["bytes"]==409600,"Large geometry or safe gate mismatch")
                q=request("/api/images/"+item["image"]+"/verify-job",{},expected=202)
                wait("/api/archive-jobs/"+q["job"])
                print("PASS: packaged large sparse image indexing, 4Kn partition metadata and queued checksum; unsupported filesystem recovery blocked")

                for name,mode,extra in (("Package extraction","extract",{}),("Package metadata","metadata",{}),
                                        ("Package signatures","deep",{"types":["pdf","png"],"free_only":True})):
                    recovery=request("/api/images/"+job+"/recover",{"root":"demo","name":name,"mode":mode,**extra},expected=202)["job"]
                    result=wait("/api/archive-jobs/"+recovery)
                    if "--allow-missing-tools" not in sys.argv:
                        require("native TSK/PhotoRec worker bytes verified" in result["detail"],"Native application recovery worker did not run")
                require((root/"Package metadata"/"_OST.TXT").read_bytes()==b"Deleted but still recoverable on fixture-a\n","Metadata bytes differ")
                candidates=list((root/"Package signatures").glob("*.png"))
                require(len(candidates)==1 and candidates[0].read_bytes()==raw_fixture.png(),"PNG signature bytes differ")
                pdfs=list((root/"Package signatures").glob("*.pdf"))
                require(len(pdfs)==1 and pdfs[0].read_bytes()==raw_fixture.PDF,"PDF signature bytes differ")
                require(request("/api/images/"+job+"/verify",{})["matches"],"Recovery altered the image")
                request("/api/logout",{})
                request("/api/images",expected=401)
                print("PASS: "+("source-checkout (native binary presence bypassed)" if "--allow-missing-tools" in sys.argv else "packaged runtime")+" HTTPS, static UI, authorization, import, image, detached extraction, both recovery modes, digest and sign-out")
            except Exception:
                log.seek(0)
                print(log.read()[-6000:],file=sys.stderr)
                raise
            finally:
                process.terminate()
                try:process.wait(timeout=8)
                except subprocess.TimeoutExpired:process.kill();process.wait()

if __name__=="__main__":main()
