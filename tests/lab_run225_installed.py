"""Install the exact companion files and start their entry points in a device-free lab.

No checkout path enters the guest. The full import fixture covers the data plane
separately. Here the unmodified host CLI must actually own the preference socket,
keep its journal on restart and respect the C guest restriction.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import uuid

from audit_run225_archive import (check_receipt, checkout, inventory, read_member,
                                  require, required_members)


def install_files(dest, files, reference):
    require(files == reference and files, 'Companion files differ')
    for key in files:
        p = Path(key)
        require(not p.is_absolute() and '..' not in p.parts and str(p) == key and p.name,
                'Invalid companion path')
    dest.mkdir(mode=0o755)
    for name, data in files.items():
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as handle:
            handle.write(data)
        path.chmod(0o444)


def install(archive, suffix, dest):
    members = required_members(suffix)
    with tarfile.open(str(archive)+suffix, 'r:gz') as package:
        inventory(package, checkout, members)
        files = {item.name:read_member(package,item) for item in package.getmembers()}
    install_files(dest,files,{name:checkout(name) for name in members})


def sandbox(base):
    args = ['--pull=never','--network=none','--cap-drop=ALL','--user=0:10001','--read-only',
            '--security-opt=no-new-privileges','--cpus=1','--memory=512m','--pids-limit=32',
            '--tmpfs=/etc/xel-dplus-host:rw,nosuid,nodev,noexec,mode=755,size=1m',
            '--tmpfs=/run:rw,nosuid,nodev,noexec,mode=755,size=8m',
            '--tmpfs=/var/lib/xel-dplus-mounted:rw,nosuid,nodev,noexec,mode=700,size=8m',
            '--env=PYTHONPATH=/installed','--env=XEL_REQUIRE_TOOL_MANIFEST=1',
            '--env=XEL_C_DISPOSABLE_MOUNT_STATE=/var/lib/xel-importer',
            '--workdir=/installed','--entrypoint=python']
    for src,dst in [('companion','/installed'),('empty','/sys')]:
        args += ['--mount',f'type=bind,src={base/src},dst={dst},readonly']
    return args


def docker(*args, check=True):
    result=subprocess.run(['docker',*args],capture_output=True,text=True,timeout=60)
    if check and result.returncode:
        print(result.stderr,file=sys.stderr)
        result.check_returncode()
    return result


START = """
import os, stat, time, sys
from pathlib import Path
import xel_importer
from xel_importer.engine_identity import checked_tool
assert Path(xel_importer.__file__).parent == Path('/installed/xel_importer')
assert not any(stat.S_ISBLK(p.lstat().st_mode) for p in Path('/dev').iterdir())
assert not list(Path('/sys/class/block').iterdir())
assert all(int(v.strip(),16)==0 for k,v in (l.split(':',1) for l in Path('/proc/self/status').read_text().splitlines() if ':' in l) if k in ('CapBnd','CapEff','CapPrm','CapInh','CapAmb'))
for tool in ('rsync','blkid','xel-fs-reader'):print(checked_tool(tool))
for path in ('/run/xel-dplus','/run/xel-dplus/slots','/run/xel-dplus-mounted'):
    Path(path).mkdir(mode=0o700 if path.endswith('mounted') else 0o755)
if Path('deployment/dplus/xel_dplus_host.py').exists():
    for source,name in [('host-policy.default.json','policy.json'),('mounted.example.json','mounted.json')]:
        (Path('/etc/xel-dplus-host')/name).write_bytes((Path('deployment/dplus')/source).read_bytes())
print('ready',flush=True)
time.sleep(240)
"""
CLIENT = """
from xel_importer.dplus_hotplug import manager_request
import json,sys
print(json.dumps(manager_request(json.loads(sys.argv[1]))))
"""
SERVICE = """
from pathlib import Path
import subprocess,sys,time
log=open('/run/lifecycle.log','a')
server=subprocess.Popen([sys.executable,'-B','-m','deployment.dplus.xel_dplus_host','mounted-disposable'],stdout=log,stderr=log)
endpoint=Path('/run/xel-dplus/manager/control.sock')
for _ in range(150):
    if server.poll() is not None:raise RuntimeError('Supervisor stopped during startup')
    if endpoint.is_socket() and endpoint.stat().st_mode & 0o777==0o660:break
    time.sleep(.05)
else:raise RuntimeError('Missing installed control socket')
Path('/run/owned-supervisor').write_text(str(server.pid))
server.wait(timeout=50)
assert server.returncode==0 and not endpoint.exists()
Path('/run/owned-supervisor').unlink()
"""


def exercise(base, image, method, *, lifecycle=None):
    import time
    container = 'xel-installed-'+uuid.uuid4().hex
    options=sandbox(base)
    if lifecycle is not None:
        require(method=='D+' and os.environ.get('XEL_CLEAN_BUNDLE'),'Installed clean D+ only')
        options.extend(lifecycle.mounts())
    launched = docker('run','-d','--name',container,*options,image,'-B','-c',START)
    require(launched.stdout.strip(),'Missing container')
    def execute(*args, user='0:10001', check=True):
        return docker('exec','--user',user,container,'python','-B',*args,check=check)
    def wait_for(test):
        for _ in range(80):
            if test():return
            time.sleep(.15)
        raise RuntimeError('Installed service deadline')
    try:
        wait_for(lambda:'ready' in docker('logs',container).stdout.splitlines())
        if method=='C':
            denied=execute('-m','xel_importer.c_mounted_service',check=False)
            require(denied.returncode!=0 and 'Requires an isolated disposable VM' in denied.stderr,
                    'C must refuse a non-VM before device discovery')
            print('PASS: installed C companion loads verified tools and refuses a non-VM')
            return
        init=('-m','deployment.dplus.xel_dplus_host','initialize-mounted-disposable')
        execute(*init)
        require(execute(*init,check=False).returncode!=0,'Journal reinitialization accepted')
        def ask(op, expected, **fields):
            reply=json.loads(execute('-c',CLIENT,json.dumps(dict(op=op,**fields)),user='10001:10001').stdout)
            require(reply==dict(ok=True,protocol='generation-v2',enabled=expected,active=False,
                                state='waiting' if expected else 'disabled'),'Incorrect supervisor state')
        def running():
            return execute('-c',"from pathlib import Path;print(Path('/run/owned-supervisor').is_file())").stdout.strip()=='True'
        for before,after in [(False,True),(True,False),(False,None)]:
            docker('exec','-d',container,'python','-B','-c',SERVICE)
            wait_for(running)
            ask('slots-status',before)
            if lifecycle is not None:
                lifecycle.visit(container,before,after)
            elif after is not None:
                ask('slots-set-enabled',after,enabled=after)
            ask('slots-status',before if after is None else after)
            execute('-c',"""import os,signal
from pathlib import Path
pid=int(Path('/run/owned-supervisor').read_text())
assert pid>1 and b'deployment.dplus.xel_dplus_host' in Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\\0')
os.kill(pid,signal.SIGTERM)""")
            wait_for(lambda:not running())
        print('PASS: installed D+ CLI, disabled default, Enable, restart, Disable, restart, journal retained')
    except BaseException:
        print(docker('logs',container,check=False).stderr,file=sys.stderr)
        print(execute('-c',"print(open('/run/lifecycle.log').read())",check=False).stdout,file=sys.stderr)
        raise
    finally:
        docker('rm','-f',container)


def main(archive,revision,receipt):
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','Hosted lab only')
    archive=Path(archive)
    info=check_receipt(archive,revision,receipt)
    image=info['image_id']
    print(json.dumps(info,sort_keys=True),flush=True)
    subprocess.run(['docker','load','-i',str(archive)],check=True,timeout=300)
    for method,suffix in [('C','.c-config.tar.gz'),('D+','.dplus-disabled.tar.gz')]:
        with tempfile.TemporaryDirectory() as work:
            base=Path(work)
            install(archive,suffix,base/'companion')
            (base/'empty/class/block').mkdir(parents=True)
            exercise(base,image,method)


if __name__=='__main__':main(*sys.argv[1:])
