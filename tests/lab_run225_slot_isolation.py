"""Exploratory T06 UID/GID and simultaneous exclusive lease lab.

Only new loop-backed files in an ephemeral hosted runner, no real USB source,
host-installation or actual authority route. The fixed candidate slot model
provides distinct UID/GID/alias; the observer proves Linux DAC and kernel
exclusive lease behavior independently of worker reports.
"""
import errno
import hashlib
import os
from pathlib import Path
from dataclasses import replace
import re
import select
import stat
import subprocess
import sys
import tempfile

from xel_importer.dplus_generations import GenerationBinding
from xel_importer.dplus_hotplug import HostHotplugPolicy, admit
from test_dplus_hotplug import source, policy_row

from lab_run225_slice_mapping import denied_exclusive, require

WORKER = r"""
import errno,itertools,os,sys
fd=os.open(sys.argv[1],os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW)
try:
    try: bad=os.open(sys.argv[2],os.O_RDONLY|os.O_NOFOLLOW)
    except OSError as exc: assert exc.errno==errno.EACCES
    else:
        os.close(bad)
        raise RuntimeError('Cross-slot node accessible')
    try: bad=os.open(sys.argv[1],os.O_RDWR|os.O_NOFOLLOW)
    except OSError as exc: assert exc.errno==errno.EACCES
    else:
        os.close(bad)
        raise RuntimeError('Worker opened writable node')
    for line in itertools.chain(['ready'],iter(sys.stdin.readline,'')):
        if line.strip() not in ('ready','read'): raise RuntimeError('Unknown lab command')
        print(os.pread(fd,512,0).hex(),flush=True)
finally: os.close(fd)
"""


def main():
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('CI')=='true' and os.geteuid()==0,
            'Dedicated ephemeral hosted lab required')
    policy=HostHotplugPolicy.parse(policy_row(allowed_ports=['auto']))
    a=source()
    b=replace(a,host_name='sdc',sysfs_path=a.sysfs_path.replace('1-2','1-3').replace('/sdb','/sdc'),
              dev=(8,32),diskseq=92,port='usb1/3')
    left,_=admit(policy,a);right,_=admit(policy,b)
    bindings=(GenerationBinding(0,left),GenerationBinding(1,right))
    with tempfile.TemporaryDirectory(prefix='xel-run225-slot-') as name:
        base=Path(name);base.chmod(0o711)
        processes=[];loops=[];paths=[];payloads=[]
        try:
            for index,binding in enumerate(bindings):
                payload=bytes((index+71,))*512;payloads.append(payload)
                file=base/f'backing-{index}.img';file.write_bytes(payload*2048);file.chmod(0o400)
                loop=subprocess.check_output(['losetup','--find','--show','--read-only',str(file)],
                                             text=True,timeout=10).strip()
                require(re.fullmatch(r'/dev/loop[0-9]+',loop) is not None,'Unexpected loop node')
                loop=Path(loop); sysfs=Path('/sys/class/block')/loop.name
                require((sysfs/'loop/backing_file').read_text().strip()==str(file),'Wrong generated loop')
                loops.append((loop,file,hashlib.sha256(file.read_bytes()).hexdigest()))
                require((sysfs/'ro').read_text().strip()=='1','Generated loop not read-only')
                node=base/binding.node
                prior=os.getegid();os.setegid(binding.gid)
                try: os.mknod(node,stat.S_IFBLK|0o440,loop.stat().st_rdev)
                finally: os.setegid(prior)
                actual=node.lstat()
                require(stat.S_ISBLK(actual.st_mode) and actual.st_rdev==loop.stat().st_rdev and
                        actual.st_uid==0 and actual.st_gid==binding.gid and stat.S_IMODE(actual.st_mode)==0o440,
                        'Unexpected mapped alias identity')
                paths.append(node)
            for index,binding in enumerate(bindings):
                p=subprocess.Popen([sys.executable,'-u','-c',WORKER,str(paths[index]),str(paths[1-index])],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=None,text=True,
                    user=binding.uid,group=binding.gid,extra_groups=[10001],env={'LC_ALL':'C'})
                processes.append(p)
                require(bool(select.select([p.stdout],[],[],10)[0]),'Worker startup timed out')
                require(p.stdout.readline().strip()==payloads[index].hex(),'Worker source bytes differ')
            for path in paths: denied_exclusive(path)
            processes[0].stdin.close();require(processes[0].wait(timeout=10)==0,'A release failed')
            fd=os.open(paths[0],os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW)
            try: require(os.pread(fd,512,0)==payloads[0],'A reacquired source differs')
            finally: os.close(fd)
            denied_exclusive(paths[1])
            processes[1].stdin.write('read\n');processes[1].stdin.flush()
            require(bool(select.select([processes[1].stdout],[],[],10)[0]),'B read timed out')
            require(processes[1].stdout.readline().strip()==payloads[1].hex(),'B changed after A release')
            processes[1].stdin.close();require(processes[1].wait(timeout=10)==0,'B release failed')
            fd=os.open(paths[1],os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW)
            try: require(os.pread(fd,512,0)==payloads[1],'B reacquired source differs')
            finally: os.close(fd)
            print('PASS: two simultaneous exclusive kernel leases, distinct worker credentials, cross-slot/write denial, independent A release and uninterrupted B',flush=True)
        finally:
            for process in processes:
                if process.poll() is None: process.kill();process.wait(timeout=10)
            for loop,file,expected in loops:
                sysfs=Path('/sys/class/block')/loop.name
                require((sysfs/'loop/backing_file').read_text().strip()==str(file),'Refusing detach of unknown mapping')
                subprocess.run(['losetup','--detach',str(loop)],check=True,timeout=10)
                require(hashlib.sha256(file.read_bytes()).hexdigest()==expected,'Generated source hash changed')
            print('PASS: generated sources unchanged and exact owned loops released',flush=True)


if __name__=='__main__': main()
