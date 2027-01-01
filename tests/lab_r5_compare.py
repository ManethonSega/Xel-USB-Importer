"""Set R5_BASELINE to managed_usb.py exported from the original R5 release."""
from xel_importer import managed_usb as new
from importlib.util import spec_from_file_location,module_from_spec
import tempfile,time,os,statistics,hashlib
from pathlib import Path
spec=spec_from_file_location('xel_importer.r4_usb',os.environ['R5_BASELINE'])
old=module_from_spec(spec)
spec.loader.exec_module(old)
b=48
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/'source'
    sha=hashlib.sha256()
    with src.open('wb') as f:
        for i in range(b):
            block=bytes([i])*new.CHUNK
            f.write(block)
            sha.update(block)
    with src.open('rb') as f:
        def read(p,n):
            return os.pread(f.fileno(),n,p)
        for action in ('copy','recover','image'):
            times={'before':[],'after':[]}
            for r in range(5):
                for name,obj in ([('before',old),('after',new)][::(-1)**r]):
                    row={'action':action,'job':'a'*32,'total':b*new.CHUNK,'done':0}
                    with tempfile.TemporaryDirectory(dir=d) as dest:
                        fd=os.open(dest,os.O_DIRECTORY)
                        cpu=time.process_time()
                        start=time.monotonic()
                        obj.verified_file(fd,'disk.img',row['total'],read,row,lambda:None)
                        elapsed=time.monotonic()-start
                        cpu=time.process_time()-cpu
                        os.close(fd)
                        assert row['digest']==sha.hexdigest()
                        assert Path(dest,'disk.img').stat().st_size==row['total']
                        times[name].append((elapsed,cpu,b/elapsed,b/row['timings']['read'],row['timings']['writer_wait'],row['timings']['verify']))
            for name,s in times.items():
                print(action,name,[round(n,3) for n in map(statistics.median,zip(*s))],flush=True)
