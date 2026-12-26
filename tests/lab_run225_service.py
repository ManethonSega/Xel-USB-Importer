"""Measure the optional guest service capability boundary without opening any devices."""
from pathlib import Path
import os
import subprocess

CHECK = """
from pathlib import Path
import os,sys
fields=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
uid,mask=map(int,sys.argv[1:])
assert os.geteuid()==uid and fields['NoNewPrivs'].strip()=='1'
assert all(int(fields[k],16)==mask for k in ('CapEff','CapPrm','CapBnd'))
assert all(int(fields[k],16)==0 for k in ('CapAmb','CapInh'))
print('PASS: child uid',uid,'capability mask',hex(mask))
"""

if __name__ == '__main__':
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    config=Path('deployment/c/xel-c-mounted.conf.example').read_text()
    caps=[line.split('=',1)[1] for line in config.splitlines() if line.startswith('CapabilityBoundingSet=')]
    assert caps==['','CAP_SYS_ADMIN CAP_SETUID CAP_SETGID CAP_DAC_READ_SEARCH CAP_CHOWN CAP_KILL CAP_SETPCAP']
    launch=['sudo','systemd-run','--quiet','--wait','--pipe','--collect','-p','NoNewPrivileges=yes',
            '-p','CapabilityBoundingSet='+caps[-1],'-p','PrivateDevices=yes',
            '/usr/bin/setpriv','--no-new-privs','--inh-caps=-all','--ambient-caps=-all']
    for args,uid,mask in ((['--bounding-set=-all,+sys_admin'],0,1<<21),
                         (['--bounding-set=-all','--clear-groups','--reuid=10001','--regid=10001'],10001,0)):
        subprocess.run(launch+args+['/usr/bin/python3','-I','-S','-c',CHECK,str(uid),str(mask)],
                       timeout=30,check=True)
