"""Opt-in standalone native source monitor. NO filesystem parser, job DB or
archive path reaches this process. Run only from a separately trusted admin
installation, with a policy authored by that administrator. No auto elevation.

Only exact approved port+serial pairs may be protected. Linux additionally
requires a matching UDisks suppression rule, no mounts/holders and an exclusive
kernel claim. Windows deliberately permits earlier OS mounting, then applies
only the read-only attribute on the opened device interface. Never clears it.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import subprocess
import sys
import time
from .block_reader import ProtectedBlock, _windows_api
from .live import Authority, Broker, Source, encode
from .paths import Denied


def same(a,b):
    if a!=b:raise Denied('Device association changed')


def policy_rows(policy):
    if not isinstance(policy,list) or not policy:raise Denied('Explicit source ports and serials required')
    pairs=set()
    for row in policy:
        if not isinstance(row,dict) or set(row)!={'port','serial'}:raise Denied('Invalid source approval')
        pair=(row['port'],row['serial'])
        if any(not isinstance(x,str) or not x or len(x)>512 or not x.isprintable() for x in pair):raise Denied('Invalid source approval')
        if any(pair[0]==p[0] or pair[1]==p[1] for p in pairs):raise Denied('Ambiguous approved port or serial')
        pairs.add(pair)
    return pairs


def source_key(row):
    return hashlib.sha256(encode([row['port'],row['serial'],row['size']])).hexdigest()


def linux_geometry(fd):
    import fcntl
    s=os.fstat(fd)
    if not stat.S_ISBLK(s.st_mode):raise Denied('Not a kernel block handle')
    def get(code,fmt):return struct.unpack(fmt,fcntl.ioctl(fd,code,bytes(struct.calcsize(fmt))))[0]
    return s.st_rdev,get(0x80081280,'=Q'),get(0x80081272,'=Q'),get(0x1268,'=I')


def linux_set_readonly(fd,expected,verify):
    import fcntl
    same(linux_geometry(fd),expected);verify()
    # BLKROSET on an already pinned exclusively claimed descriptor. This is
    # the only state-changing syscall; there is no corresponding clear path.
    fcntl.ioctl(fd,0x125d,struct.pack('=i',1))
    same(linux_geometry(fd),expected);verify()
    return ProtectedBlock(fd,verify)


def linux_props(sysfs):
    binary=next((str(p) for p in (Path('/usr/bin/udevadm'),Path('/bin/udevadm')) if p.is_file()),None)
    if not binary:raise Denied('udev inventory unavailable')
    text=subprocess.run([binary,'info','--query=property','--path',str(sysfs)],check=True,
                        timeout=5,capture_output=True,text=True,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'}).stdout
    if len(text)>65536:raise Denied('Invalid udev inventory')
    return dict(line.split('=',1) for line in text.splitlines() if '=' in line)


def linux_rows():
    result=[]
    for entry in Path('/sys/class/block').iterdir():
        try:
            p=entry.resolve(strict=True)
            if (p/'partition').exists() or not p.is_relative_to('/sys/devices') or not re.fullmatch(r'sd[a-z]+',entry.name):continue
            interface=next((a for a in p.parents if (a/'bInterfaceClass').is_file()),None)
            if not interface or (interface/'bInterfaceClass').read_text().strip()!='08':continue
            props=linux_props(p)
            if props.get('ID_BUS')!='usb':continue
            port,serial=props.get('ID_PATH',''),props.get('ID_SERIAL_SHORT','')
            if not port or not serial:continue
            dev=os.makedev(*map(int,(p/'dev').read_text().split(':')))
            geom=(dev,int((p/'diskseq').read_text()),int((p/'size').read_text())*512,int((p/'queue/logical_block_size').read_text()))
            if not geom[1] or geom[2]<=0:continue
            result.append({'port':port,'serial':serial,'size':geom[2],'label':props.get('ID_MODEL',entry.name),
                           'node':str(Path('/dev')/entry.name),'sysfs':str(p),'geom':geom,'ignored':props.get('UDISKS_IGNORE')=='1'})
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):continue
    return result


def linux_exclude(row, *, partition_guard=True):
    p=Path(row['sysfs']); devices=set()
    for node in [p,*[n for n in p.iterdir() if (n/'partition').exists()]]:
        devices.add((node/'dev').read_text().strip())
        if any((node/'holders').iterdir()):raise Denied('Disk in use by another storage layer')
        if (node==p or partition_guard) and linux_props(node).get('UDISKS_IGNORE')!='1':raise Denied('Install exact-port automount suppression before enabling this source')
    for path in ('/proc/self/mountinfo','/proc/1/mountinfo'):
        if any(line.split()[2] in devices for line in Path(path).read_text().splitlines()):raise Denied('Mounted source refused on Linux')
    for line in Path('/proc/swaps').read_text().splitlines()[1:]:
        s=os.stat(line.split()[0])
        if stat.S_ISBLK(s.st_mode) and f'{os.major(s.st_rdev)}:{os.minor(s.st_rdev)}' in devices:raise Denied('Swap device refused')
    # Imported ZFS pools do not necessarily expose block holders. Be
    # conservative on any ZFS-enabled PC until the pool exclusion is proven.
    if Path('/sys/module/zfs').exists():raise Denied('Native Linux authority not qualified on a ZFS host')


LINUX_RECEIPTS=Path('/run/xel-device-authority')
LINUX_ENABLED=Path('/etc/xel-device-authority/enabled')


def require_linux_enabled():
    info=LINUX_ENABLED.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode&0o077:raise Denied('Invalid native source enable marker')


def linux_receipt(row):
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    return {'boot':boot,'sysfs':row['sysfs'],'geom':list(row['geom']),'port':row['port'],'serial':row['serial']}


def receipt_path(row):
    LINUX_RECEIPTS.mkdir(mode=0o700,exist_ok=True)
    st=LINUX_RECEIPTS.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o077:raise Denied('Invalid kernel-event receipt directory')
    return LINUX_RECEIPTS/(str(row['geom'][1])+'.json')


def require_linux_receipt(row):
    path=receipt_path(row)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o077 or st.st_size>4096:raise Denied('Invalid kernel-event receipt')
        same(json.loads(os.read(fd,4096)),linux_receipt(row))
    finally:os.close(fd)


def linux_claim(row):
    fd=os.open(row['node'],os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    def verify():
        same(linux_geometry(fd),row['geom'])
        p=Path('/sys/class/block')/Path(row['node']).name
        same(str(p.resolve(strict=True)),row['sysfs'])
        same(int((p/'diskseq').read_text()),row['geom'][1])
    try:verify();return fd,verify
    except BaseException:os.close(fd);raise


def linux_guard_event(name, approvals):
    # This entry is called by the administrator-installed udev rule for the
    # disk add event, before UDisks receives the processed event. It acts only
    # on the approved serial+port and exact kernel diskseq for that event.
    require_linux_enabled()
    if not re.fullmatch(r'sd[a-z]+',name) or os.environ.get('ACTION')!='add' or os.environ.get('DEVTYPE')!='disk':raise Denied('Not an eligible disk add event')
    matches=[r for r in linux_rows() if r['node']=='/dev/'+name]
    if len(matches)!=1:raise Denied('Device event not identified')
    row=matches[0]
    if (row['port'],row['serial']) not in policy_rows(approvals) or not row['ignored']:
        raise Denied('Device event outside approved pre-mount policy')
    same(os.environ.get('DISKSEQ'),str(row['geom'][1]));same(os.environ.get('ID_PATH'),row['port']);same(os.environ.get('ID_SERIAL_SHORT'),row['serial'])
    linux_exclude(row,partition_guard=False)
    fd,verify=linux_claim(row)
    try:
        linux_exclude(row,partition_guard=False);require_linux_enabled();linux_set_readonly(fd,row['geom'],verify).check()
        p=receipt_path(row)
        # Never overwrite an earlier receipt or bless a different device.
        try:
            with os.fdopen(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'w') as f:
                json.dump(linux_receipt(row),f);f.flush();os.fsync(f.fileno())
        except FileExistsError:require_linux_receipt(row)
    finally:os.close(fd)


def linux_open(row):
    require_linux_enabled()
    if not row['ignored']:raise Denied('Linux source lacks pre-mount guard')
    require_linux_receipt(row);linux_exclude(row)
    fd,verify=linux_claim(row)
    try:
        # Late discovery is never an excuse to set the RO flag after mounting.
        require_linux_receipt(row);linux_exclude(row)
        block=ProtectedBlock(fd,verify)
        for p in Path(row['sysfs']).iterdir():
            if (p/'partition').exists() and (p/'ro').read_text().strip()!='1':raise Denied('Partition protection unavailable')
        return block,lambda:os.close(fd)
    except BaseException:os.close(fd);raise


def system_powershell(script, *, extra_env=None, **kwargs):
    """Use only the system PowerShell and system module/library paths.
    Frozen Python's DLL directory is inherited by children on Windows:
    do not allow its bundled DLLs or a caller's PS7 module path to alter
    the system Storage or Security module. Restore the frozen search path
    afterwards for the authority's own runtime.
    """
    root=Path(os.environ['SystemRoot'])
    system=root/'System32'
    ps=system/'WindowsPowerShell'/'v1.0'
    env=dict(os.environ)
    env['PATH']=os.pathsep.join(map(str,(system,root,ps)))
    env['PSModulePath']=str(ps/'Modules')
    if extra_env:env.update(extra_env)
    prefix="[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); [Console]::InputEncoding=[Text.UTF8Encoding]::new($false);\n"
    frozen=getattr(sys,'frozen',False)
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.SetDllDirectoryW.argtypes=[ctypes.c_wchar_p];k.SetDllDirectoryW.restype=ctypes.c_int
    if frozen and not k.SetDllDirectoryW(None):raise ctypes.WinError(ctypes.get_last_error())
    try:
        return subprocess.run([str(ps/'powershell.exe'),'-NoProfile','-NonInteractive','-Command',prefix+script],
                              env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),**kwargs)
    finally:
        if frozen and not k.SetDllDirectoryW(str(sys._MEIPASS)):raise ctypes.WinError(ctypes.get_last_error())


def windows_rows():
    script=r'''
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$pages=@(Get-CimInstance Win32_PageFileUsage | ForEach-Object {$_.Name.Substring(0,2)})
@(
Get-Disk | Where-Object {$_.BusType -eq 'USB'} | ForEach-Object {
 $d=$_; $p=@(); if($d.PartitionStyle -ne 'RAW'){$p=@(Get-Partition -DiskNumber $d.Number -ErrorAction Stop)}; $volumes=@()
 $excluded=($d.IsBoot -or $d.IsSystem -or $d.IsClustered -or $d.IsOffline)
 foreach($part in $p){
  if($part.IsBoot -or $part.IsSystem -or ($part.DriveLetter -and (([string]$part.DriveLetter+':') -in $pages))){$excluded=$true}
  foreach($access in $part.AccessPaths){if($access -match '^[A-Za-z]:\\$' -or $access -match '^\\\\\?\\Volume\{[0-9a-fA-F-]+\}\\$'){$volumes+=,[string]$access};if($access -notmatch '^[A-Za-z]:\\$' -and $access -notmatch '^\\\\\?\\Volume\{[0-9a-fA-F-]+\}\\$'){$excluded=$true}}
 }
 [PSCustomObject]@{port=[string]$d.Location;serial=([string]$d.SerialNumber).Trim();unique=[string]$d.UniqueId;path=[string]$d.Path;number=[int]$d.Number;size=[uint64]$d.Size;label=[string]$d.FriendlyName;excluded=[bool]$excluded;readonly=[bool]$d.IsReadOnly;volumes=@($volumes)}
}
)|ConvertTo-Json -Compress
'''
    result=system_powershell(script,capture_output=True,check=True,timeout=20)
    data=json.loads(result.stdout.decode('utf-8-sig') or '[]')
    if isinstance(data,dict):data=[data]
    if not isinstance(data,list):raise Denied('Windows storage inventory unavailable')
    return [r for r in data if r.get('port') and r.get('serial') and r.get('unique') and r.get('path') and type(r.get('number')) is int and type(r.get('size')) is int and r['size']>0 ]


def windows_handle(path,write=False):
    k,w=_windows_api()
    k.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,ctypes.c_void_p,w.DWORD,w.DWORD,w.HANDLE];k.CreateFileW.restype=w.HANDLE
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    h=k.CreateFileW(path,0xc0000000 if write else 0x80000000,3,None,3,0,None)
    if h==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
    return h,lambda:k.CloseHandle(h)


def win_query(h,code,inp=b'',size=256):
    k,w=_windows_api();n=w.DWORD();buf=ctypes.create_string_buffer(size)
    i=ctypes.create_string_buffer(inp) if inp else None
    if not k.DeviceIoControl(h,code,i,len(inp),buf,size,ctypes.byref(n),None):raise ctypes.WinError(ctypes.get_last_error())
    return buf.raw[:n.value]


def windows_geometry(h):
    d=struct.unpack('<III',win_query(h,0x2d1080,size=12))
    if d[0]!=7 or d[2] not in (0,0xffffffff):raise Denied('Not a whole Windows disk')
    length,=struct.unpack('<Q',win_query(h,0x7405c,size=8))
    # StorageDeviceProperty (not a user-controlled string) verifies native bus
    # and descriptor serial on the same handle used for the mutation.
    desc=win_query(h,0x2d1400,struct.pack('<II',0,0)+b'\0'*4,4096)
    if len(desc)<36:raise Denied('Incomplete Windows storage descriptor')
    serialoff,bus=struct.unpack_from('<II',desc,24)
    serial=desc[serialoff:].split(b'\0',1)[0].decode('ascii','strict').strip() if 0<serialoff<len(desc) else ''
    return d[1],length,bus,serial


def windows_volume_readonly(volume):
    # FILE_READ_ONLY_VOLUME is a mounted filesystem property, independent of
    # the disk attribute. The raw attribute alone failed the hosted write trial.
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.GetVolumeInformationW.argtypes=[w.LPCWSTR,w.LPWSTR,w.DWORD,ctypes.POINTER(w.DWORD),ctypes.POINTER(w.DWORD),ctypes.POINTER(w.DWORD),w.LPWSTR,w.DWORD]
    k.GetVolumeInformationW.restype=w.BOOL
    flags=w.DWORD()
    if not k.GetVolumeInformationW(volume,None,0,None,None,ctypes.byref(flags),None,0):raise ctypes.WinError(ctypes.get_last_error())
    if not flags.value&0x80000:raise Denied('Mounted filesystem does not confirm read-only protection')


def windows_provider_protect(row):
    # Storage provider updates the mounted volume stack; the raw IOCTL is
    # deliberately NOT used (a disposable hosted trial changed a marker after
    # the raw attribute succeeded). Never pass a request-supplied path or number.
    script=r"""
$ErrorActionPreference='Stop'
$r=[Console]::In.ReadLine() | ConvertFrom-Json
$d=@(Get-Disk | Where-Object { $_.Path -ceq $r.path -and $_.Location -ceq $r.port -and ([string]$_.SerialNumber).Trim() -ceq $r.serial -and $_.UniqueId -ceq $r.unique -and $_.Number -eq $r.number -and $_.Size -eq $r.size -and $_.BusType -eq 'USB' })
if($d.Count -ne 1 -or $d[0].IsBoot -or $d[0].IsSystem -or $d[0].IsClustered -or $d[0].IsOffline){throw 'Source object unavailable'}
$pages=@(Get-CimInstance Win32_PageFileUsage | ForEach-Object {$_.Name.Substring(0,2)})
foreach($p in $(if($d[0].PartitionStyle -ne 'RAW'){@(Get-Partition -DiskNumber $d[0].Number)}else{@()})){
 if($p.IsSystem -or $p.IsBoot -or ($p.DriveLetter -and (([string]$p.DriveLetter+':') -in $pages))){throw 'System source refused'}
 foreach($a in $p.AccessPaths){if($a -notmatch '^[A-Za-z]:\\$' -and $a -notmatch '^\\\\\?\\Volume\{[0-9a-fA-F-]+\}\\$'){throw 'Mounted directory excluded'}}
}
Set-Disk -InputObject $d[0] -IsReadOnly $true -ErrorAction Stop
"""
    system_powershell(script,input=json.dumps(row).encode('ascii')+b'\n',capture_output=True,check=True,timeout=30)


def windows_open(row):
    if not row['path'].startswith('\\\\?\\'):raise Denied('Windows device interface unavailable')
    def current():
        matches=[r for r in windows_rows() if r['port']==row['port'] and r['serial']==row['serial']]
        if len(matches)!=1 or matches[0].get('excluded'):raise Denied('Source association ambiguous or in use by the system')
        same(tuple(matches[0][k] for k in ('path','number','size','unique')),tuple(row[k] for k in ('path','number','size','unique')))
        return matches[0]
    expected=(row['number'],row['size'],7,row['serial'])
    h,close=windows_handle(row['path'])
    try:
        same(windows_geometry(h),expected);observed=current()
        if not observed['readonly']:
            windows_provider_protect(observed)
        observed=current()
        if not observed['readonly']:raise Denied('Windows storage provider did not report read-only')
        volumes=tuple(observed['volumes'] or [])
        def verify():
            same(windows_geometry(h),expected)
            for volume in volumes:windows_volume_readonly(volume)
        block=ProtectedBlock(h,verify)
        return block,close
    except BaseException:close();raise


def rows():return windows_rows() if os.name=='nt' else linux_rows()


def identity(row):
    return tuple(row.get(k) for k in ('port','serial','size','node','sysfs','geom','path','unique','number','volumes'))


class Monitor:
    def __init__(self, approvals, authority):
        self.approved=policy_rows(approvals);self.authority=authority;self.active={}
    def refresh(self):
        try:
            if os.name!='nt':require_linux_enabled()
            observed=rows();complete=True
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):observed=[];complete=False
        accepted={}
        for r in observed:
            if (r['port'],r['serial']) not in self.approved or r.get('excluded'):continue
            if sum(x['serial']==r['serial'] or x['port']==r['port'] for x in observed)!=1:continue
            accepted[source_key(r)]=r
        with self.authority.lock:
            # Explicitly released sources stay held until the authority is deliberately restarted.
            held=set(self.authority.released)
        for key,(old,source) in list(self.active.items()):
            try:
                same(identity(old),identity(accepted[key]));source.check()
            except (KeyError,OSError,RuntimeError):
                self.authority.withdraw(key);source.retire();del self.active[key]
        for key,row in accepted.items():
            if key in self.active or key in held:continue
            try:
                block,close=(windows_open(row) if os.name=='nt' else linux_open(row))
                try:
                    source=Source(key,row['label'],block,closer=close);self.authority.publish(source)
                except BaseException:close();raise
                self.active[key]=(row,source)
            except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as exc:
                print('Source unavailable:',type(exc).__name__,str(exc)[:160],flush=True)
    def close(self):
        for key,(_,source) in list(self.active.items()):self.authority.withdraw(key);source.retire()
        self.active.clear()


def linux_guard_rules(approvals):
    pairs=policy_rows(approvals)
    # Input is administrator-reviewed udev ID_PATH, never a glob or regex.
    for port,serial in sorted(pairs):
        if not re.fullmatch(r'[A-Za-z0-9_:.\-]+',port) or not re.fullmatch(r'[A-Za-z0-9_:.\-]+',serial):raise Denied('Port/serial cannot safely be represented in a udev rule')
        rule=f'SUBSYSTEM=="block", ENV{{ID_BUS}}=="usb", ENV{{ID_PATH}}=="{port}", ENV{{ID_SERIAL_SHORT}}=="{serial}", ENV{{UDISKS_IGNORE}}="1"'
        yield rule
        yield rule + ', ACTION=="add", ENV{DEVTYPE}=="disk", RUN+="/opt/xel-device-authority/XelDeviceAuthority --policy /etc/xel-device-authority/authority.json --guard-event %k"' 


def windows_policy_path(path):
    # The administrator must create a non-reparse, admin-only authority
    # directory and policy under Program Files. Never run this service from
    # the ordinary user's package directory. The explicit local secret must
    # not be readable by other local accounts.
    root=Path(os.environ['ProgramFiles'])/'XelDeviceAuthority'
    expected=root/'authority.json'
    if path.absolute()!=expected:raise Denied('Use the protected Program Files XelDeviceAuthority authority.json policy')
    if any(getattr(x.lstat(),'st_file_attributes',0)&0x400 for x in (expected,root,root.parent)):
        raise Denied('Authority policy reparse path refused')
    script=r"""
$ErrorActionPreference='Stop'
$trusted=@('S-1-5-18','S-1-5-32-544')
foreach($p in @($env:XEL_AUTHORITY_POLICY, (Split-Path -Parent $env:XEL_AUTHORITY_POLICY))){
 $acl=Get-Acl -LiteralPath $p
 $owner=$acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
 if($owner -notin $trusted){throw 'Authority ACL owner not administrator or SYSTEM'}
 foreach($r in $acl.GetAccessRules($true,$true,[System.Security.Principal.SecurityIdentifier])){
  $sid=$r.IdentityReference.Value
  if($r.AccessControlType -eq 'Allow' -and $sid -notin $trusted){throw 'Authority policy directory must have administrator/SYSTEM permissions only'}
 }
}
"""
    result=system_powershell(script,extra_env={'XEL_AUTHORITY_POLICY':str(expected)},timeout=15,capture_output=True)
    if result.returncode:
        raise Denied('Authority ACL verification failed: '+result.stderr.decode('utf-8','replace')[:400])
    return expected


def main():
    parser=argparse.ArgumentParser(description='Xel restricted native source authority (disposable-media development)')
    parser.add_argument('--inventory',action='store_true')
    parser.add_argument('--new-policy',type=Path)
    parser.add_argument('--port',type=int,default=35429)
    parser.add_argument('--receipt',action='store_true')
    parser.add_argument('--guard-rules',action='store_true')
    parser.add_argument('--guard-event')
    parser.add_argument('--policy',type=Path)
    args=parser.parse_args()
    if args.inventory:
        print(json.dumps([{k:r[k] for k in ('port','serial','label','size')} for r in rows()],indent=2));return
    if args.new_policy:
        approvals=json.loads(args.new_policy.read_text(encoding='utf-8'));policy_rows(approvals)
        if not 1024<=args.port<=65535:raise Denied('Use a valid local port')
        print(json.dumps({'approvals':approvals,'port':args.port,'key':secrets.token_hex(32)}));return
    if not args.policy:raise Denied('An administrator-authored policy is required')
    # The launcher is not an elevation boundary. Require a protected policy.
    if os.name!='nt':
        if os.geteuid()!=0:raise Denied('Native source authority requires administrator permission')
        p=args.policy.absolute()
        for path in (p,*p.parents):
            info=path.lstat()
            if stat.S_ISLNK(info.st_mode) or info.st_uid!=0 or info.st_mode&0o022:raise Denied('Untrusted authority policy')
    p=windows_policy_path(args.policy) if os.name=='nt' else args.policy
    policy=json.loads(p.read_text(encoding='utf-8'))
    if set(policy)!={'approvals','port','key'}:raise Denied('Invalid policy fields')
    if args.receipt:
        print(json.dumps({k:policy[k] for k in ('port','key')}));return
    if args.guard_event:
        if os.name=='nt':raise Denied('Linux guard only')
        linux_guard_event(args.guard_event,policy['approvals']);return
    if args.guard_rules:
        if os.name=='nt':raise Denied('Linux guard rules only')
        print('\n'.join(linux_guard_rules(policy['approvals'])));return
    if os.name=='nt' and not ctypes.windll.shell32.IsUserAnAdmin():raise Denied('Native source authority requires administrator permission')
    if type(policy['port']) is not int or not 1<=policy['port']<=65535:raise Denied('Invalid local authority port')
    authority=Authority();monitor=Monitor(policy['approvals'],authority)
    broker=Broker(authority,port=policy['port'],key=bytes.fromhex(policy['key'])).start()
    try:
        while True:monitor.refresh();time.sleep(2)
    finally:monitor.close();broker.close()

if __name__=='__main__':main()
