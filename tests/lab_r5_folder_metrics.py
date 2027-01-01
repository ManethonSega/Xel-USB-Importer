"""Measure server request latency, read calls, verified reads and process CPU.
Use the same ISO and successful output checks as test_r5_explorer.
Read counters count the bytes requested, including cached or repeated bytes.
"""
from collections import Counter
import time
from unittest.mock import patch
from fastapi.testclient import TestClient
from xel_importer.verified_image import VerifiedImage
from test_r5_explorer import Explorer

def measure(mode):
    base=VerifiedImage.read
    send=TestClient.post
    stats=Counter()
    def read(self,offset,length):
        start=time.monotonic()
        result=base(self,offset,length)
        stats['read']+=time.monotonic()-start
        stats['bytes']+=len(result)
        return result
    def request(self,url,*args,**kw):
        data=kw.get('json',{})
        if data.get('action')!='browse' or not ('connection' in data or 'image' in data):
            return send(self,url,*args,**kw)
        kind='image' if 'image' in data else 'drive'
        stats.clear()
        started=time.monotonic()
        cpu=time.process_time()
        result=send(self,url,*args,**kw)
        elapsed=time.monotonic()-started
        used=time.process_time()-cpu
        assert result.status_code==200
        print(mode,kind,'depth',len(data.get('parts',[])),round(elapsed,4),round(used,4),
              stats['bytes'],round(stats['read'],5),round(stats['bytes']/1048576/elapsed,3),flush=True)
        return result
    with patch.object(VerifiedImage,'read',read),patch.object(TestClient,'post',request):
        Explorer().exercise(mode,metrics=stats)

if __name__=='__main__':
    print('mode source depth path_length elapsed_s CPU_s requested_bytes read_s requested_MiB/s')
    for mode in ('C','D+','Combined'):measure(mode)
