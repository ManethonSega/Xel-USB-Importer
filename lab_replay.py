"""Simulate the previous and corrected CLI against one private disposable dataset."""
import contextlib, io, os, shlex, sys, runpy, json, types
from pathlib import Path
from unittest.mock import patch
assert not Path('/etc/truenas').exists()
assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
assert os.geteuid()==0
root=Path('/mnt/xel-lab-private')
root.mkdir(mode=0o700)
(root/'Apps').mkdir()
sys.path.insert(0,str(Path('deployment/truenas').absolute()))
from test_setup import Server
s=Server()
s.net[0].update(aliases=[],ipv4_dhcp=True,ipv6_auto=True)
s.net[0]['state']['link_address']=Path('/sys/class/net/xeltest0/address').read_text().strip()
raw_call=s.call
def call(op,*args,**kw):
    if op=='interface.has_pending_changes':return hasattr(s,'committed') and s.committed
    if op=='interface.commit':s.committed=True
    if op=='interface.rollback':
        s.net.pop()
        s.committed=False
    if op=='interface.checkin':s.committed=False
    return raw_call(op,*args,**kw)
s.call=call
stub=sys.modules['truenas_api_client']=types.ModuleType('truenas_api_client')
stub.Client=lambda **kw:contextlib.nullcontext(s)
launch=runpy.run_path
def verify(archive,run_name):
    if 'manager' not in sys.modules:
        sys.path.insert(0,archive)
        import manager
        sys.path.pop(0)
    m=sys.modules['manager']
    sys.modules['test_setup'].m=m
    m.MNT=root
    m.usb_inventory=lambda *_:'0000:06:00.0'
    m.healthy=lambda *_: True
    with patch('builtins.input',return_value='INSTALL'),patch.object(m.time,'sleep'):
        return launch(archive,run_name=run_name)
runpy.run_path=verify
def execute(file):
    sys.modules.pop('manager',None)
    sys.modules.pop('payload',None)
    cmd=shlex.split(Path(file).read_text())
    assert cmd[:4]==['sudo','/usr/bin/python3','-I','-c'] and len(cmd)==5
    with contextlib.redirect_stdout(io.StringIO()) as output:
        exec(cmd[4],{})
    return output.getvalue()
try:
    execute('package/Start-Xel.txt')
except SystemExit as exc:
    assert 'did not confirm the original connection' in str(exc),type(exc)
else:raise AssertionError('The old installer did not reproduce its error')
base=root/'Apps/xel-usb-importer'
def receipt():return json.loads((base/'receipt.json').read_text())
r=receipt()
assert not r['ready'] and not s.vms and not s.apps
folder=base/r['current']
seed=(folder/'seed.raw').read_bytes()
print('PASS: original shell launcher stopped at the bridge after extracting the actual guest')
result=execute('docs/Resume-Xel.txt')
assert receipt()['ready'] and receipt()['id']==r['id'] and receipt()['current']==r['current']
assert len(s.vms)==len(s.apps)==1 and len(s.vms[0]['devices'])==5
assert s.events.count('pool.dataset.create')==1 and s.events.count('interface.rollback')==1
assert s.events.count('interface.checkin')==1 and s.vms[0]['autostart']
assert seed==(folder/'seed.raw').read_bytes() and json.loads(seed.rstrip(b'\0'))['password'] in result
assert 'https://xel-test.local:8765/xel/' in result
print('PASS: actual resume launcher reused prior receipt, disks, password and certificate in simulated management')
