from test_r5_recovery import *
from xel_importer import performance
import statistics as st
def transfers():
    b=64
    data=[bytes([i])*usb.CHUNK for i in range(b)]
    # Delay each ordered read by 10 ms and each output write by 8 ms.
    def read(p,n):
        time.sleep(.010)
        return data[p//usb.CHUNK][:n]
    real=os.write
    def write(fd,data):
        time.sleep(.008)
        return real(fd,data)
    for action in ('image','copy','recover'):
        ref=None
        for width in (1,4,4,1,1,4):
            row=dict(action=action,job='a'*32,total=b*usb.CHUNK,done=0)
            with tempfile.TemporaryDirectory() as d,patch.object(usb.performance,'limits',return_value=dict(cpu=width,affinity=4,memory_bytes=2**30,memory_used=2**24)):
                fd=os.open(d,os.O_DIRECTORY)
                with patch.object(usb.os,'write',write):
                    start=time.monotonic();cpu=time.process_time()
                    result=usb.verified_file(fd,'file',row['total'],read,row,lambda:None)
                    elapsed=time.monotonic()-start;cpu=time.process_time()-cpu
                os.close(fd)
                if result:result=result[:2]  # The publication inode differs for each output.
                if ref is None:ref=(result,row['digest'])
                assert (result,row['digest'])==ref
                assert (Path(d)/'file').read_bytes()==b''.join(data)
                print(action,width,*[round(x,4) for x in (elapsed,cpu,b/elapsed,row['timings']['read'],row['timings']['writer_wait'],row['timings']['verify'])],flush=True)
transfers()
