"""One simultaneous run in each direction using regular files and local socket pairs.
Use PYTHONPATH=. python3 tests/r3_dual.py from an environment set up for r3_pipeline.
The private card path uses both relays and TLS. No real drive, VM, bridge or NAS.
"""
import contextlib
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
from time import monotonic
import r3_pipeline as bench
from deployment.truenas import card_link,usb_service


def pair(stack):
    a,b=socket.socketpair()
    for s in a,b:
        s.settimeout(15)
        stack.enter_context(s)
    return a,b


def acquire(stack,pool,root,method,connection):
    image,files=bench.fixture(root/method)
    media=bench.Media(image,method)
    media.row.update(connection=connection)
    def take(key,*args):
        assert key==connection
        return bench.Media.acquire(media,bench.CONNECTION,*args)
    media.acquire=take
    server=SimpleNamespace(pool=media,authority=media,receipts=media.receipts,web_uid=os.getuid())
    front,back=pair(stack)
    tasks=[]
    if method=='C':
        raw,peer=pair(stack)
        local,remote=pair(stack)
        def tls(s,server):
            ctx=card_link.context(root,server)
            conn=ctx.wrap_socket(s,server_side=server,server_hostname=None if server else '127.0.0.1')
            assert conn.getpeercert(binary_form=True)==ctx.pin
            return stack.enter_context(conn)
        sr=pool.submit(tls,remote,True)
        a,b=tls(local,False),sr.result()
        def relay(client,upstream):
            with upstream:card_link.relay(client,upstream)
        tasks.append(pool.submit(relay,back,a))
        tasks.append(pool.submit(relay,b,raw))
        handler=bench.c_authority.Handler
    else:
        def identity(fd,path):
            assert os.path.samestat(os.fstat(fd),path.stat())
        stack.enter_context(patch.object(usb_service,'check',identity))
        stack.enter_context(patch.object(usb_service,'read_only',lambda fd:True))
        handler=usb_service.Handler
        peer=back
    tasks.append(pool.submit(handler,peer,None,server))
    client=bench.c_client
    with patch.object(socket,'socket',return_value=front),patch.object(type(front),'connect',lambda *_:None):
        reader=client.QualificationReader(client.ManagedObservation(bench.SIZE,512,bench.OBSERVATION),
            bench.JOB,1,'managed-read',lambda *_:True,expected_uid=os.getuid(),expected_connection=connection)
    assert reader.binary
    return reader,bench.sha(image),files,tasks


def run(root,first,second,pacer):
    with ThreadPoolExecutor(8) as pool,contextlib.ExitStack() as stack:
        card=acquire(stack,pool,root,'C','a'*32)
        standard=acquire(stack,pool,root,'D+','d'*32)
        ready=threading.Barrier(2)
        def execute(source,job):
            reader,digest,files,tasks=source
            dest=root/(reader.connection+job)
            dest.mkdir()
            try:
                ready.wait(5)
                before=monotonic()
                result=bench.run_job(reader,job,dest,pacer,digest,files)
                after=monotonic()
            finally:
                assert reader.close()
            for t in tasks:t.result(10)
            return before,after,result
        work=pool.submit(execute,card,first),pool.submit(execute,standard,second)
        result=[f.result(60) for f in work]
        overlap=min(t[1] for t in result)-max(t[0] for t in result)
        duration=max(t[1] for t in result)-min(t[0] for t in result)
        assert overlap>0
        print('PASS C',first,'D+',second,'overlap %.3fs wall %.3fs aggregate %.2f MB/s'%(
              overlap,duration,sum(t[2]['output_bytes'] for t in result)/1e6/duration),flush=True)


if __name__=='__main__':
    if not __debug__:raise SystemExit('Run with assertions enabled')
    if 'PACKAGE' in os.environ:
        bench.managed_rescue.ADAPTER=Path(os.environ['PACKAGE'])/'xel_importer/native/rescue_stream.so'
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
            '-subj','/CN=lab','-addext','subjectAltName=IP:127.0.0.1',
            '-keyout',str(root/'server.key'),'-out',str(root/'server.pem')],check=True,stderr=subprocess.DEVNULL)
        pacer=bench.performance.CopyPacer(bench.db.Database(root))
        run(root,'large','reader',pacer)
        run(root,'ddrescue','large',pacer)
