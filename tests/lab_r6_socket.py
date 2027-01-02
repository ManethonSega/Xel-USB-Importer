"""Use Xel's read channel with an independently unpacked Unearth executable.
This checks the real socket and report parsers separately from the launcher sandbox.
"""
import hashlib
import json
from pathlib import Path
import selectors
import socket
import subprocess
import sys
import tempfile
import time

from xel_importer import native_reader as nr,unearth_recovery as ue,raw_fixture
from xel_importer.devices import SourceDenied
from test_r6_paths import fat12


def command(tool,verb,data,width=512,bad=None,revoke=False,fs=None,inspection=False,nested=False):
    class Source:
        calls=errors=total=0
        def read(self,p,n):
            if revoke and self.calls:
                raise SourceDenied('Revoked during read')
            assert 0<=p and 0<n<=1048576 and p+n<=len(data)
            self.calls+=1
            self.total+=n
            if bad is not None and p<=bad<p+n:
                self.errors+=1
                return None
            return data[p:p+n]
    src=Source()
    with tempfile.TemporaryDirectory() as work,selectors.DefaultSelector() as sel, tempfile.TemporaryFile() as logs,tempfile.TemporaryFile() as out:
        path=Path(work)
        args={'scan':['scan','broker','--dry-run','--quiet','--output','named','--report','report.json'],
              'free':['scan','broker','--dry-run','--quiet','--output','named','--report','report.json','--unallocated'],
              'undelete':['undelete','broker','--offset','0','--output','named','--report','report.json'],
              'lost':['info','broker','--scan','--json'],
              'image':['image','media','copy.img','--quiet','--sector-size',str(width),'--retry-bad','1']}[verb]
        if nested:args.append("--allow-nested")
        if inspection:args.append('--export-unverified-ext4')
        parent,child=socket.socketpair()
        with parent,child:
            channel=nr.ReadChannel(parent,src,nr.Slice(0,len(data),width))
            channel.media=verb=='image'
            sel.register(parent,selectors.EVENT_READ)
            with subprocess.Popen([tool,*args,'--broker-size',str(len(data))],cwd=path,
                                  stdin=child,stdout=out,stderr=logs) as worker:
                child.close()
                try:
                    deadline=time.monotonic()+180
                    while sel.get_map():
                        assert time.monotonic()<deadline
                        for _,events in sel.select(1):
                            channel.ready(sel,events)
                    worker.wait(10)
                finally:
                    if worker.poll() is None:worker.kill()
        logs.seek(0)
        if worker.returncode:
            raise RuntimeError(verb,worker.returncode,logs.read(300))
        assert not revoke and src.calls
        print(verb,'sector',width,'requests',src.calls,'bytes',src.total,'faults',src.errors,flush=True)
        if verb=='image':
            expected=bytearray(data)
            if bad is not None:
                expected[bad:bad+width]=bytes(width)
                assert src.errors>=3
            assert (path/'copy.img').read_bytes()==expected
        elif verb=='lost':
            out.seek(0)
            return json.load(out)['scan']
        elif verb=='undelete':
            print('report',fs,'inspection',inspection,(path/'report.json').read_text()[:620],flush=True)
            rows=ue.outputs(path,filesystem=fs,inspection=inspection)
            return [(name,len(body),hashlib.sha256(body).hexdigest(),how) for name,body,how in rows]
        else:
            rows=[]
            ue.signatures(path/'report.json',len(data),src.read,rows.extend)
            return rows


def exercise(tool):
    data,expected=fat12()
    rows=command(tool,'undelete',data,fs='fat12')
    print(rows[:3])
    assert any(r[2]==hashlib.sha256(expected).hexdigest() for r in rows)
    lost=command(tool,'lost',bytes(1048576)+data)
    print(lost)
    assert any(v['offset']==1048576 for v in lost)
    hits=command(tool,'scan',raw_fixture.whole_disk('fixture-a'))
    assert any(h[3]==hashlib.sha256(raw_fixture.png()).hexdigest() for h in hits),hits[:2]
    for width in (512,4096):
        command(tool,'image',data,width)
        command(tool,'image',data,width,width*3)
    for verb in ('undelete','scan','lost','image'):
        try:
            command(tool,verb,raw_fixture.whole_disk('fixture-a'),revoke=True,fs='fat16')
        except SourceDenied as exc:
            assert str(exc)=='Revoked during read'
            print('PASS revoked',verb)
        else:
            raise AssertionError(verb)


if __name__=='__main__':
    exercise(Path(sys.argv[1]).resolve())
