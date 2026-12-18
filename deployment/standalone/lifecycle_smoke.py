"""Real, device-free installed-runtime lifecycle check; stdlib + installed app."""
from contextlib import contextmanager
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from offline_smoke import run, require
from xel_importer.db import Database

def main():
    with tempfile.TemporaryDirectory(prefix="xel-lifecycle-") as tmp:
        base=Path(tmp);state=base/"state";restored=base/"restored";password="disposable-lifecycle-only"
        def cli(s,*args,ok=True,**kw):
            p=subprocess.run([sys.executable,"-m","xel_importer","--state",str(s),*args],capture_output=True,timeout=35,**kw)
            require((p.returncode==0)==ok,"Unexpected CLI exit: "+args[0]+": "+p.stderr.decode(errors="replace")[-500:])
            return p
        cli(state,"init","--demo",input=(password+"\n"+password+"\n").encode())
        ca,ca_key,cert,key,csr=[base/n for n in ("ca.crt","ca.key","tls.crt","tls.key","tls.csr")]
        run("openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=Xel Lifecycle CA",
            "-addext","basicConstraints=critical,CA:TRUE","-keyout",str(ca_key),"-out",str(ca))
        run("openssl","req","-newkey","rsa:2048","-nodes","-subj","/CN=127.0.0.1","-keyout",str(key),"-out",str(csr))
        ext=base/"ext.cnf";ext.write_text("subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
        run("openssl","x509","-req","-in",str(csr),"-CA",str(ca),"-CAkey",str(ca_key),"-CAcreateserial",
            "-days","1","-extfile",str(ext),"-out",str(cert))
        @contextmanager
        def server(s,mode):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
            origin=f"https://127.0.0.1:{port}";jar=http.cookiejar.CookieJar()
            client=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(ca))),urllib.request.HTTPCookieProcessor(jar))
            proc=subprocess.Popen([sys.executable,"-m","xel_importer","--state",str(s),"serve","--mode",mode,"--origin",origin,"--cert",str(cert),"--key",str(key)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            def request(path,payload=None,status=200):
                req=urllib.request.Request(origin+path,data=None if payload is None else json.dumps(payload).encode(),
                        headers={} if payload is None else {"Content-Type":"application/json","Origin":origin,"X-Xel-Request":"1"})
                try:r=client.open(req,timeout=10)
                except urllib.error.HTTPError as exc:r=exc
                with r:
                    data=r.read();require(r.code==status,f"{path} expected {status}, got {r.code}")
                    return json.loads(data)
            try:
                for _ in range(100):
                    require(proc.poll() is None,"Service exited unexpectedly")
                    try:request("/api/setup",status=401);break
                    except urllib.error.URLError:time.sleep(.1)
                else:raise RuntimeError("Service startup timeout")
                request("/api/login",{"username":"xel","password":password})
                yield request
            finally:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
        with server(state,"demo") as request:
            request("/api/import-settings",{"min_free_bytes":0})
            source=request("/api/sources")["sources"][0]["id"]
            request("/api/sources/decision",{"connection":source,"decision":"remember"})
            job=request("/api/images",{"connection":source,"root":"demo","name":"Retained image"},202)["job"]
            for _ in range(300):
                r=request("/api/archive-jobs/"+job)
                if r["state"] not in ("queued","running"):break
                time.sleep(.05)
            require(r["state"]=="completed",str(r["state"]))
            original=r["image"]["sha256"]
            request("/api/activation",{"requested":True})
            require(not request("/api/activation")["effective"],"Manual request bypassed gate")
            cli(state,"backup","--to",str(base/"blocked"),ok=False)
        image=state/"demo-archive"/"Retained image"/"disk.img";mp=image.with_name("disk.map")
        before=(hashlib.sha256(image.read_bytes()).hexdigest(),hashlib.sha256(mp.read_bytes()).hexdigest())
        cli(state,"backup","--to",str(base/"backup"))
        cli(restored,"restore","--from-backup",str(base/"backup"))
        cli(restored,"restore","--from-backup",str(base/"backup"),ok=False)
        with server(restored,"demo") as request:
            diag=request("/api/diagnostics")
            require(diag["destinations"]["pending_review"]==1,"Root review lost")
            require(not request("/api/activation")["requested"],"Activation request inherited")
            request("/api/images/"+job+"/verify",{},403)
        cli(restored,"review-root","--id","demo")
        with server(restored,"demo") as request:
            require(request("/api/images/"+job+"/verify",{})["matches"],"Restored image checksum mismatch")
            require(request("/api/jobs/"+job+"/report")["image"]["sha256"]==original,"Restored report mismatch")
        cli(restored,"switch-mode","--from-mode","demo","--to-mode","C","--backup-to",str(base/"to-C"))
        for old,new in (("C","D+"),("D+","C")):
            with server(restored,old) as request:
                require(not request("/api/setup")["live_usb"],"Physical gate enabled")
                require(request("/api/sources")["sources"]==[],"Physical devices exposed")
                require(request("/api/activation",{"requested":True})["effective"] is False,"Activation bypass")
                cli(restored,"switch-mode","--from-mode",old,"--to-mode",new,"--backup-to",str(base/("active-"+old)),ok=False)
            cli(restored,"switch-mode","--from-mode",old,"--to-mode",new,"--backup-to",str(base/("to-"+new+"-"+old)))
        cli(restored,"review-root","--id","demo")
        with server(restored,"C") as request:
            require(request("/api/images/"+job+"/verify",{})["map_matches"],"Retained image map changed")
            require(not request("/api/activation")["effective"],"Hardware gate changed after switch")
        after=(hashlib.sha256(image.read_bytes()).hexdigest(),hashlib.sha256(mp.read_bytes()).hexdigest())
        require(before==after,"Original retained evidence changed")
        print("PASS: stopped backup, clean restore, reboot, root/source review, report and map continuity, local C to D+ to C switching, active-service exclusion and manual activation fail-closed")

if __name__=="__main__":main()
