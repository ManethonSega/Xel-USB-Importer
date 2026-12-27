"""Actual CI reinstall/HTTPS/restart/retention lab for the verified archive."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from guest_install import prepare
from argparse import Namespace

def call(*args, **kwargs):
    return subprocess.run(args,check=True,text=True,**kwargs)

def main(bundle):
    for mode in ("C","D+"):
        install(bundle,mode)

def install(bundle,mode):
    with tempfile.TemporaryDirectory(prefix="xel-guest-") as tmp:
        base=Path(tmp);base.chmod(0o755)
        state=base/"state";state.mkdir(mode=0o700);os.chown(state,10001,10001)
        tls=base/"tls";tls.mkdir(mode=0o755)
        call("openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","2","-subj","/CN=127.0.0.1",
             "-addext","subjectAltName=IP:127.0.0.1","-keyout",str(tls/"server.key"),"-out",str(tls/"server.pem"),capture_output=True)
        (tls/"ca.pem").write_bytes((tls/"server.pem").read_bytes())
        os.chown(tls/"server.key",10001,10001);(tls/"server.key").chmod(0o600)
        (tls/"server.pem").chmod(0o644);(tls/"ca.pem").chmod(0o644)
        config=base/"install.json"
        prepare(Namespace(mode=mode,bundle=Path(bundle).absolute(),state=state,tls=tls,output=config,origin="https://127.0.0.1:8765",cpu=2,ram=4,archive=None,loopback_lab=True))
        compose=("docker","compose","-p","xel-run10-lab","-f",str(config))
        def compose_call(*args,**kwargs):return call(*compose,*args,**kwargs)
        password="disposable-lab-password-2026"
        check="""import ssl,urllib.request,json
ctx=ssl.create_default_context(cafile='/tls/ca.pem')
req=urllib.request.Request('https://127.0.0.1:8765/')
assert b'Xel USB Importer' in urllib.request.urlopen(req,context=ctx,timeout=5).read()
"""
        try:
            compose_call("run","-T","--rm","--no-deps","web","init","--username","xel",input=password+"\n"+password+"\n",capture_output=True)
            for cycle in range(2):
                compose_call("up","-d","--no-build","--pull","never")
                for attempt in range(30):
                    r=subprocess.run([*compose,"exec","-T","web","python","-c",check],text=True,capture_output=True)
                    if r.returncode==0:break
                    time.sleep(1)
                else:raise RuntimeError("HTTPS clean guest check failed: "+r.stderr)
                check_auth="""import ssl,urllib.request,json
ctx=ssl.create_default_context(cafile='/tls/ca.pem')
url='https://127.0.0.1:8765/api/'
body=json.dumps({'username':'xel','password':'disposable-lab-password-2026'}).encode()
req=urllib.request.Request(url+'login',body,{'Content-Type':'application/json','Origin':'https://127.0.0.1:8765','X-Xel-Request':'1'})
r=urllib.request.urlopen(req,context=ctx,timeout=5)
cookie=r.headers['Set-Cookie'].split(';')[0]
d=json.load(urllib.request.urlopen(urllib.request.Request(url+'diagnostics',headers={'Cookie':cookie}),context=ctx,timeout=5))
assert d['activation']['effective'] is False
assert d['target_qualification']['decision']=='NO-GO'
assert len(d['target_qualification']['checks'])==12
assert d['resources']['match'],d['resources']
assert all(v=='matches' for v in d['tool_integrity'].values()),d['tool_integrity']
assert d['setup_steps'][0]['status']=='Blocked'
"""
                check_auth+="\nassert d['mode']=="+repr(mode)
                compose_call("exec","-T","web","python","-c",check_auth)
                compose_call("stop")
            assert (state/"state.sqlite").is_file()
            compose_call("down")
            assert (state/"state.sqlite").is_file()
            print("PASS:",mode,"verified offline Compose guest, trusted TLS, login, resource read-back, tool fingerprints, blocked source access, restart and uninstall retention")
        finally:compose_call("down")

if __name__=="__main__":main(sys.argv[1])
