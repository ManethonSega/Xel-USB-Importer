"""Reproduce the 64 MiB delayed test against the previous R5 in balanced order."""
import hashlib
import itertools
import os
from pathlib import Path
from statistics import median
import tempfile
import time
from unittest.mock import patch

from lab_r5_paired import previous, managed_usb

def main():
    variants={'prior':previous('prior'), 'updated':managed_usb}
    data=[bytes([i])*managed_usb.CHUNK for i in range(64)]
    expected=b''.join(data)
    sha=hashlib.sha256(expected).hexdigest()
    def read(pos,n):
        time.sleep(.010)
        return data[pos//managed_usb.CHUNK][:n]
    real=os.write
    def write(fd,b):
        time.sleep(.008)
        return real(fd,b)
    for action in ('image','copy','recover'):
        keys=list(itertools.product(variants,(1,4)))
        rates={key:[] for key in keys}
        for index in range(8):
            for version,width in keys[index%4:]+keys[:index%4]:
                api=variants[version]
                limits=dict(cpu=width,affinity=4,memory_bytes=2**30,memory_used=2**24)
                row=dict(action=action,job='a'*32,total=len(expected),done=0)
                with tempfile.TemporaryDirectory() as d,patch.object(api.performance,'limits',return_value=limits):
                    fd=os.open(d,os.O_DIRECTORY)
                    try:
                        with patch.object(api.os,'write',write):
                            start=time.monotonic()
                            api.verified_file(fd,'file',len(expected),read,row,lambda:None)
                            elapsed=time.monotonic()-start
                    finally:os.close(fd)
                    assert row['digest']==sha and (Path(d)/'file').read_bytes()==expected
                    rates[version,width].append(64/elapsed)
                    print('DELAY',action,version,width,index,round(64/elapsed,3),row['timings'])
        for key in keys:
            print('DELAY_MEDIAN',action,*key,round(median(rates[key]),3),'MiB/s')

if __name__=='__main__':
    main()
