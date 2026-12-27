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
import stat
import struct
import subprocess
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


def linux_exclude(row):
    p=Path(row['sysfs']); devices=set()
    for node in [p,*[n for n in p.iterdir() if (n/'partition').exists()]]:
        devices.add((node/'dev').read_text().strip())
        if any((node/'holders').iterdir()):raise Denied('Disk in use by another storage layer')
        if linux_props(node).get('UDISKS_IGNORE')!='1':raise Denied('Install exact-port automount suppression before enabling this source')
    for path in ('/proc/self/mountinfo','/proc/1/mountinfo'):
        if any(line.split()[2] in devices for line in Path(path).read_text().splitlines()):raise Denied('Mounted source refused on Linux')
    for line in Path('/proc/swaps').read_text().splitlines()[1:]:
        s=os.stat(line.split()[0])
        if stat.S_ISBLK(s.st_mode) and f'{os.major(s.st_rdev)}:{os.minor(s.st_rdev)}' in devices:raise Denied('Swap device refused')
    # Imported ZFS pools do not necessarily expose block holders. Be
    # conservative on any ZFS-enabled PC until the pool exclusion is proven.
    if Path('/sys/module/zfs').exists():raise Denied('Native Linux authority not qualified on a ZFS host')


def linux_open(row):
    if not row['ignored']:raise Denied('Linux source lacks pre-mount guard')
    linux_exclude(row)
    fd=os.open(row['node'],os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        def verify():
            same(linux_geometry(fd),row['geom'])
            p=Path('/sys/class/block')/Path(row['node']).name
            same(str(p.resolve(strict=True)),row['sysfs'])
            same(int((p/'diskseq').read_text()),row['geom'][1])
        # Recheck ancestry and source exclusions while the exclusive handle is held.
        verify();linux_exclude(row)
        block=linux_set_readonly(fd,row['geom'],verify)
        # Whole-disk read-only must cover the existing partitions too.
        for p in Path(row['sysfs']).iterdir():
            if (p/'partition').exists() and (p/'ro').read_text().strip()!='1':raise Denied('Partition protection unavailable')
        return block,lambda:os.close(fd)
    except BaseException:os.close(fd);raise


def windows_rows():
    system=Path(os.environ['SystemRoot'])/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    script=r'''
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$pages=@(Get-CimInstance Win32_PageFileUsage | ForEach-Object {$_.Name.Substring(0,2)})
@(
Get-Disk | Where-Object {$_.BusType -eq 'USB'} | ForEach-Object {
 $d=$_; $p=@(Get-Partition -DiskNumber $d.Number -ErrorAction Stop)
 $excluded=($d.IsBoot -or $d.IsSystem -or $d.IsClustered -or $d.IsOffline -or ($d.PartitionStyle -eq 'RAW'))
 foreach($part in $p){
  if($part.IsBoot -or $part.IsSystem -or ($part.DriveLetter -and (([string]$part.DriveLetter+':') -in $pages))){$excluded=$true}
  foreach($access in $part.AccessPaths){if($access -notmatch '^[A-Za-z]:\\$' -and $access -notmatch '^\\\\\?\\Volume\{[0-9a-fA-F-]+\}\\$'){$excluded=$true}}
 }
 [PSCustomObject]@{port=[string]$d.Location;serial=([string]$d.SerialNumber).Trim();unique=[string]$d.UniqueId;path=[string]$d.Path;number=[int]$d.Number;size=[uint64]$d.Size;label=[string]$d.FriendlyName;excluded=[bool]$excluded;readonly=[bool]$d.IsReadOnly}
}
)|ConvertTo-Json -Compress
'''
    result=subprocess.run([str(system),'-NoProfile','-NonInteractive','-Command',script],capture_output=True,check=True,timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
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


def windows_set_readonly(h,expected,verify):
    same(windows_geometry(h),expected);verify()
    k,w=_windows_api();n=w.DWORD()
    # The Windows hosted VHD trial rejected Version=16 with ERROR_INVALID_PARAMETER.
    # Use the actual SET_DISK_ATTRIBUTES input size; no fallback or mutation
    # of other attributes. Persist=TRUE, READ_ONLY value and mask only.
    value=struct.pack('<IB3xQQ16x',40,1,2,2)
    buf=ctypes.create_string_buffer(value)
    if not k.DeviceIoControl(h,0x7c0f4,buf,len(value),None,0,ctypes.byref(n),None):raise ctypes.WinError(ctypes.get_last_error())
    same(windows_geometry(h),expected);verify()


def windows_open(row):
    # Open the exact OS-returned device interface, never a caller's disk number.
    if not row['path'].startswith('\\\\?\\'):raise Denied('Windows device interface unavailable')
    def current():
        matches=[r for r in windows_rows() if r['port']==row['port'] and r['serial']==row['serial']]
        if len(matches)!=1 or matches[0].get('excluded'):raise Denied('Source association ambiguous or in use by the system')
        same(tuple(matches[0][k] for k in ('path','number','size','unique')),tuple(row[k] for k in ('path','number','size','unique')))
    expected=(row['number'],row['size'],7,row['serial']) # STORAGE_BUS_TYPE USB
    current()
    if not row['readonly']:
        h,close=windows_handle(row['path'],True)
        try:windows_set_readonly(h,expected,current)
        finally:close()
    h,close=windows_handle(row['path'])
    try:
        current()
        def verify():same(windows_geometry(h),expected)
        block=ProtectedBlock(h,verify)
        return block,close
    except BaseException:close();raise


def rows():return windows_rows() if os.name=='nt' else linux_rows()


def identity(row):
    return tuple(row.get(k) for k in ('port','serial','size','node','sysfs','geom','path','unique','number'))


class Monitor:
    def __init__(self, approvals, authority):
        self.approved=policy_rows(approvals);self.authority=authority;self.active={}
    def refresh(self):
        try:observed=rows()
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):observed=[]
        accepted={}
        for r in observed:
            if (r['port'],r['serial']) not in self.approved or r.get('excluded'):continue
            if sum(x['serial']==r['serial'] or x['port']==r['port'] for x in observed)!=1:continue
            accepted[source_key(r)]=r
        for key,(old,source,close) in list(self.active.items()):
            try:
                same(identity(old),identity(accepted[key]));source.check()
            except (KeyError,OSError,RuntimeError):
                self.authority.withdraw(key);close();del self.active[key]
        for key,row in accepted.items():
            if key in self.active:continue
            try:
                block,close=(windows_open(row) if os.name=='nt' else linux_open(row))
                try:
                    source=Source(key,row['label'],block);self.authority.publish(source)
                except BaseException:close();raise
                self.active[key]=(row,source,close)
            except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as exc:
                print('Source unavailable:',type(exc).__name__,str(exc)[:160],flush=True)
    def close(self):
        for key,(_,_,close) in list(self.active.items()):self.authority.withdraw(key);close()
        self.active.clear()


def linux_guard_rules(approvals):
    pairs=policy_rows(approvals)
    # Input is administrator-reviewed udev ID_PATH, never a glob or regex.
    for port,serial in sorted(pairs):
        if not re.fullmatch(r'[A-Za-z0-9_:.\-]+',port) or not re.fullmatch(r'[A-Za-z0-9_:.\-]+',serial):raise Denied('Port/serial cannot safely be represented in a udev rule')
        yield f'SUBSYSTEM=="block", ENV{{ID_BUS}}=="usb", ENV{{ID_PATH}}=="{port}", ENV{{ID_SERIAL_SHORT}}=="{serial}", ENV{{UDISKS_IGNORE}}="1"'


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
    system=Path(os.environ['SystemRoot'])/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    script=r"""
$ErrorActionPreference='Stop'
$trusted=@('S-1-5-18','S-1-5-32-544')
foreach($p in @($env:XEL_AUTHORITY_POLICY, (Split-Path -Parent $env:XEL_AUTHORITY_POLICY))){
 $acl=Get-Acl -LiteralPath $p
 $owner=$acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
 if($owner -notin $trusted){throw 'Authority ACL owner not administrator or SYSTEM'}
 foreach($r in $acl.Access){
  $sid=$r.IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value
  if($r.AccessControlType -eq 'Allow' -and $sid -notin $trusted){throw 'Authority policy directory must have administrator/SYSTEM permissions only'}
 }
}
"""
    env=dict(os.environ);env['XEL_AUTHORITY_POLICY']=str(expected)
    subprocess.run([str(system),'-NoProfile','-NonInteractive','-Command',script],env=env,check=True,timeout=10,capture_output=True)
    return expected


def main():
    parser=argparse.ArgumentParser(description='Xel restricted native source authority (disposable-media development)')
    parser.add_argument('--inventory',action='store_true')
    parser.add_argument('--guard-rules',action='store_true')
    parser.add_argument('--policy',type=Path)
    args=parser.parse_args()
    if args.inventory:
        print(json.dumps([{k:r[k] for k in ('port','serial','label','size')} for r in rows()],indent=2));return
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
