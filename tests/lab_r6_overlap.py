"""Measure command overlap on a warm generated source. Real tools, separate lab launchers."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile,hashlib,time,resource,statistics,os
from lab_r6_formats import fixtures
from lab_r6_socket import command
from lab_r6_cli import generated


def main():
    with tempfile.TemporaryDirectory() as work:
        payloads=fixtures(Path(work))
        stride=(1+max(map(len,payloads.values()))//1048576)*1048576
        data=bytes(1048576)+b''.join(v.ljust(stride,b'\0') for v in payloads.values())+b'\xff\xd8\xff'+bytes(1048576-3)
    known={hashlib.sha256(v).hexdigest() for v in payloads.values()}
    def scan():
        return {r[3] for r in command(os.environ['UE6'],'scan',data)}
    def photo():
        return {hashlib.sha256(d).hexdigest() for _,d in generated('photorec',data,'whole',lambda:True)}
    def cpu():
        usage=resource.getrusage(resource.RUSAGE_CHILDREN)
        return time.process_time()+usage.ru_utime+usage.ru_stime
    baseline=None
    rates={1:[],2:[]}
    for repeat in range(6):
        for count in ((1,2) if repeat%2==0 else (2,1)):
            t,used=time.monotonic(),cpu()
            with ThreadPoolExecutor(count) as pool:
                tasks=[pool.submit(fn) for fn in (scan,photo)]
                a,b=[f.result() for f in tasks]
            elapsed=time.monotonic()-t
            consumed=cpu()-used
            if baseline is None:baseline=a,b
            assert baseline==(a,b) and not known-(a|b)
            rates[count].append(elapsed)
            print('trial',repeat,'workers',count,'seconds',round(elapsed,4),'CPU seconds',round(consumed,4),
                  'originals',len(known),'Unearth',len(a),'PhotoRec',len(b),flush=True)
    for count,times in rates.items():
        print('workers',count,'seconds min median max',*[round(f(times),4) for f in (min,statistics.median,max)])


if __name__=='__main__':main()
