"""Measure cgroup v2 limits across independent processes in a packaged runtime."""
import os
import subprocess
import sys
import time

from xel_importer.performance import limits

def main():
    before=limits()
    assert before["cpu"]==2, before
    assert before["memory_bytes"]==4*2**30, before
    assert before["cpu_usage_usec"] is not None and before["memory_used"] is not None,before
    # Allocate/touch 32 MiB per process, then spin in three independent workers.
    # This measures aggregate usage, never intentionally drives the package OOM.
    work="import time; b=bytearray(32*2**20); b[::4096]=bytes([1])*8192; print('ready',flush=True); end=time.monotonic()+2; x=0\nwhile time.monotonic()<end:x+=1"
    children=[];start=time.monotonic()
    try:
        children=[subprocess.Popen([sys.executable,"-c",work],stdout=subprocess.PIPE,text=True) for _ in range(3)]
        for p in children:assert p.stdout.readline().strip()=="ready"
        loaded=limits()
        assert loaded["memory_used"]>=before["memory_used"]+48*2**20,(before,loaded)
        for p in children:assert p.wait(timeout=12)==0
        elapsed=time.monotonic()-start;after=limits()
        cpu=(after["cpu_usage_usec"]-before["cpu_usage_usec"])/1e6/elapsed
        assert 0<cpu<=2.25,(cpu,elapsed)
        print(f"PASS: cgroup aggregate 2 CPU / 4 GiB; three workers measured {cpu:.2f} CPU equivalents and {loaded['memory_used']-before['memory_used']} additional charged bytes")
    finally:
        for p in children:
            if p.poll() is None:p.kill();p.wait()
            if p.stdout:p.stdout.close()

if __name__=="__main__":main()
