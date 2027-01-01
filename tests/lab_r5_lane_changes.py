"""Recheck copy/export order across live changes to the CPU budget."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from threading import current_thread
import hashlib
import os
import tempfile

from xel_importer import managed_usb as usb

def exercise(action):
    block=usb.CHUNK
    # Deliberately non-aligned tail. At each check a second of simulated
    # processing has elapsed, so a change can be observed at the next block.
    payload=b''.join(bytes([n])*block for n in range(24))+b'end'
    limits=dict(cpu=4,affinity=4,memory_bytes=2**30,memory_used=0)
    submitted=[]
    class Pool(ThreadPoolExecutor):
        def __init__(self,*args,**kw):
            self.label=kw['thread_name_prefix']
            super().__init__(*args,**kw)
        def submit(self,fn,*args,**kw):
            if self.label=='xel-stream' and args[0]=='hash':
                submitted.append(args[-1][0])
            return super().submit(fn,*args,**kw)
    class Clock:
        now=0
        @classmethod
        def monotonic(cls):return cls.now
        time=monotonic
    schedule=[4,3,1,1,2,2,3,3,1,3,3,3,2,1,1,3,3,3,1,1,4,4,4,4,4]
    def read(pos,n):
        assert current_thread().name=='MainThread'
        limits['cpu']=schedule[min(pos//block+1,len(schedule)-1)]
        return payload[pos:pos+n]
    def check():
        Clock.now+=1.1
    row=dict(action=action,job='c'*32,total=len(payload),done=0)
    with (tempfile.TemporaryDirectory() as work,patch.object(usb,'ThreadPoolExecutor',Pool),
          patch.object(usb,'time',Clock),patch.object(usb.performance,'limits',return_value=limits)):
        fd=os.open(work,os.O_DIRECTORY)
        try:
            usb.verified_file(fd,'target',len(payload),read,row,check)
        finally:os.close(fd)
        assert row['done']==len(payload) and row['digest']==hashlib.sha256(payload).hexdigest()
        assert (Path(work)/'target').read_bytes()==payload
    assert submitted==[0,1,6,7,10,11,16,17],submitted
    print('PASS',action,'ordered digest after CPU budget changes, concurrent hash blocks',submitted)

if __name__=='__main__':
    for action in ('copy','recover'):exercise(action)
