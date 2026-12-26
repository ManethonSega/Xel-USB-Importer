"""Approved disposable T07 actual broker process/kernel qualification.

No physical source, user server, production service, or arbitrary path.
The root observer generates only loop-backed fixtures, launches a separate
CAP_SYS_ADMIN-only broker, and launches a capability-free directory consumer.
The labels C/D+ describe separate inherited-lease laboratory cases, not the
ordinary deployed acquisition routes.
"""
import array
import contextlib
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import socket
import sqlite3
import stat
import struct
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict,replace

from xel_importer import storage
from xel_importer.c_authority import Destination,record_token,trusted_json
from xel_importer.c_profile import CDeploymentReview,ScopedWriterChecker,checked_destination
from xel_importer.c_source import BlockIdentity, verify_fd
from xel_importer.devices import SourceDenied
from xel_importer.dplus_hotplug import current_boot_id
from xel_importer.mount_worker import MountRequest, scoped_mount
from xel_importer.mount_cleanliness import NtfsLabEvidence
from xel_importer.mount_view import MountView,mount_view,verify_mount_view
from xel_importer.native_process import NativeReleaseUnconfirmed
from xel_importer.native_reader import Slice,seal_image
from lab_run225_cifs import cifs
from qualify_run18_rsync import prepare as prepare_run18,manifest as independent_manifest,digest as independent_digest
from lab_run225_inventory_scale import WORKLOADS,prepare as prepare_scale,file_path,directories,PAYLOAD_WORKLOADS,prepare_payload
from lab_run225_slice_mapping import (RSYNC_DIRS,RSYNC_FILES,RSYNC_MTIMES,denied_exclusive,
                                     generate_filesystem,read_record,require)


def send_fd(channel,fd,metadata):
    raw=json.dumps(metadata,separators=(',',':')).encode()
    channel.sendmsg([raw],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[fd]))])


def receive_fd(channel):
    channel.settimeout(45)
    raw,anc,flags,_=channel.recvmsg(8192,socket.CMSG_SPACE(array.array('i').itemsize),socket.MSG_CMSG_CLOEXEC)
    fds=[]
    try:
        for level,kind,data in anc:
            if (level,kind)!=(socket.SOL_SOCKET,socket.SCM_RIGHTS):
                raise RuntimeError('Unexpected broker ancillary data')
            values=array.array('i');values.frombytes(data[:len(data)-len(data)%values.itemsize]);fds.extend(values)
        require(not flags&(socket.MSG_TRUNC|socket.MSG_CTRUNC) and len(fds)==1,'Expected one broker directory FD')
        metadata=json.loads(raw)
        return fds.pop(),metadata
    finally:
        for fd in fds:os.close(fd)


def child(args):
    source_fd,channel_fd,root,expected_parent=map_arg(args)
    channel=socket.socket(fileno=channel_fd)
    pid,uid,_=struct.unpack('3i',channel.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    require((pid,uid)==(expected_parent,0),'Non-root or unexpected broker launcher')
    raw=channel.recv(8192)
    require(len(raw)<8192,'Oversized laboratory request')
    row=json.loads(raw)
    identity=row['record'];identity['dev']=tuple(identity['dev']);identity['partitions']=()
    record=BlockIdentity(**identity)
    request=MountRequest(row['method'],row['generation'],row['boot_id'],Slice(**row['scope']),row['filesystem'])
    revoked=False;ready=False
    def authorized():return not revoked and not select.select([channel],[],[],0)[0]
    try:
        proof=NtfsLabEvidence(**row['ntfs_evidence']) if row.get('ntfs_evidence') else None
        with scoped_mount(source_fd,record,request,authorized,root,probe_tool=shutil.which('blkid'),ntfs_lab_evidence=proof) as (directory,mapping,revalidate):
            revalidate()
            send_fd(channel,directory,{'name':mapping.name,'dev':mapping.dev,'diskseq':mapping.diskseq,'view':asdict(mount_view(directory))})
            ready=True
            # Any other bytes or parent disappearance revoke this private
            # broker. There is intentionally no arbitrary operation protocol.
            value=channel.recv(16)
            revoked=True
            require(value==b'release','Broker control revoked or disconnected')
    except NativeReleaseUnconfirmed:
        raise
    except SourceDenied:
        if not ready or not revoked:raise
        # The context rechecks the revoked lease before leaving; reaching
        # this handler means cleanup completed without unconfirmed release.
    finally:os.close(source_fd)
    channel.send(b'released');channel.close()


def map_arg(args):
    require(len(args)==4,'Invalid private broker launcher arguments')
    return int(args[0]),int(args[1]),args[2],int(args[3])


READER=r"""
import json,os,stat,sys
from pathlib import Path
from xel_importer.source_tree import DirectoryReader
from xel_importer.mount_view import MountView
fd=int(sys.argv[1]);evidence=MountView(**json.loads(sys.argv[2]))
fields=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
assert os.geteuid()==65534 and fields['NoNewPrivs'].strip()=='1'
assert all(int(fields[k].strip(),16)==0 for k in ('CapEff','CapPrm','CapBnd','CapInh','CapAmb'))
assert os.readlink('/proc/self/ns/mnt')==sys.argv[3]
reader=DirectoryReader(fd,block_protected=True,driver_qualified=True,mount_evidence=evidence)
try:
    entries=list(reader.inventory())
    assert any(e['path']==('sample.txt',) and e['kind']=='file' for e in entries)
    sample=reader.read(('sample.txt',),0,64)
    assert sample==b'Xel known mounted fixture bytes\n',sample
    try: bad=os.open('sample.txt',os.O_RDWR|os.O_NOFOLLOW,dir_fd=fd)
    except OSError as exc: assert exc.errno in (13,30)
    else:
        os.close(bad); raise RuntimeError('Unexpected writable open')
    print('PASS: capability-free mounted reader, known bytes, write denied',flush=True)
finally:reader.close()
"""


def build_partition_image(payload,output,sector,filesystem):
    """Stream a generated regular fixture into the exact guarded MBR image."""
    size=payload.stat().st_size
    require(size>0 and size%sector==0 and size//sector<2**32,'Invalid fixture partition geometry')
    prefix=bytearray(sector*2048);prefix[510:512]=b'\x55\xaa'
    struct.pack_into('<B3xB3xII',prefix,446,0,{'ext4':0x83,'fat16':0x06,'fat32':0x0c,'exfat':0x07,'ntfs':0x07}[filesystem],len(prefix)//sector,size//sector)
    digest=hashlib.sha256();copied=0
    with payload.open('rb') as src, output.open('xb') as dest:
        dest.write(prefix);digest.update(prefix)
        while block:=src.read(1024*1024):
            copied+=len(block);require(copied<=size,'Fixture grew during wrapping')
            dest.write(block);digest.update(block)
        require(copied==size,'Fixture size changed during wrapping')
        suffix=b'S'*sector*4
        dest.write(suffix);digest.update(suffix)
    output.chmod(0o400)
    require(independent_digest(output)==digest.hexdigest(),'Wrapped fixture differs on independent readback')
    return Slice(len(prefix),size,sector),digest.hexdigest()


@contextlib.contextmanager
def generated_workspace(prefix,dir):
    """Keep generated evidence if the enclosed operation cannot confirm exit."""
    path=tempfile.mkdtemp(prefix=prefix,dir=dir)
    try:yield path
    except BaseException:
        print('Retained generated workspace after failed qualification:',path,flush=True)
        raise
    else:shutil.rmtree(path)


def run_consumer(argv,fds,revoke,timeout,env):
    """Cooperatively revoke before terminating a consumer with rsync children."""
    process=subprocess.Popen(argv,pass_fds=fds,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
    try:
        try:out,err=process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            revoke()
            try:out,err=process.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                try:process.communicate(timeout=10)
                except subprocess.TimeoutExpired as last:raise NativeReleaseUnconfirmed('Consumer exit unconfirmed') from last
                raise NativeReleaseUnconfirmed('Consumer required forced stop; independent mapping release required') from exc
            raise RuntimeError(f'Consumer deadline expired; revoked and exited ({process.returncode})') from exc
        return subprocess.CompletedProcess(argv,process.returncode,out,err)
    finally:
        if process.poll() is None:
            revoke()
            try:process.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill();process.communicate(timeout=10)
        process.stdout.close();process.stderr.close()


class Trial:
    def __init__(self,base,method,sector,filesystem='ext4',workload='fixture'):
        self.base=base;self.method=method;self.sector=sector;self.filesystem=filesystem
        self.workload=workload;self.benchmark_manifest=None
        label=method.replace('+','plus')+'-'+filesystem
        self.source_fd=self.directory=self.process=self.channel=None
        self.loop=None;self.mapping=None
        self.file=base/('source-'+label+'.img')
        self.root=base/('broker-'+label)
        self.root.mkdir(mode=0o700)
        if workload=='run18-33':
            require(filesystem=='ext4' and sector==512,'Exact original workload filesystem required')
            corpus=base/'run18-corpus';corpus.mkdir()
            prepare_run18(corpus)
            self.benchmark_manifest=json.loads((corpus/'expected.json').read_text())
            require(sum(row[0]=='file' for row in self.benchmark_manifest.values())==33 and
                    sum(row[1] for row in self.benchmark_manifest.values() if row[0]=='file')==33579034,
                    'Original corpus file count or logical byte size differs')
            payload=corpus/'source.img'
            require(independent_digest(payload)==(corpus/'image.sha256').read_text(),'Original image digest differs')
        elif workload in WORKLOADS:
            require(filesystem=='ext4' and sector==512,'Exact generated scale source required')
            payload=prepare_scale(base,workload)
        elif workload in PAYLOAD_WORKLOADS:
            require(filesystem=='ext4' and sector==512,'Exact generated payload workload required')
            payload,self.benchmark_manifest=prepare_payload(base,workload)
        else:
            require(workload=='fixture','Unknown generated workload')
            payload,_=generate_filesystem(base,label,filesystem,as_path=True)
        self.scope,self.expected=build_partition_image(payload,self.file,sector,filesystem)
        if workload in PAYLOAD_WORKLOADS:
            # Only disposable generated inputs; the independent file manifest
            # and sealed wrapped source are retained for the whole trial.
            payload.unlink();shutil.rmtree(base/'payload-tree')
        loop=subprocess.check_output(['losetup','--find','--show','--read-only','--sector-size',str(sector),
                                      str(self.file)],text=True,timeout=15).strip()
        require(re.fullmatch(r'/dev/loop[0-9]+',loop) is not None,'Unexpected disposable loop name')
        self.loop=Path(loop)
        try:
            self.check_owned()
            self.record=read_record(self.loop,'Generated R22.5 source '+method)
            self.source_fd=os.open(self.loop,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
            verify_fd(self.source_fd,self.record)
        except BaseException:
            if self.source_fd is not None:os.close(self.source_fd);self.source_fd=None
            self.check_owned() # do not detach an unowned or changed loop
            subprocess.run(['losetup','--detach',str(self.loop)],check=True,timeout=10)
            raise

    def check_owned(self):
        require((Path('/sys/class/block')/self.loop.name/'loop'/'backing_file').read_text().strip()==str(self.file),
                'Unexpected source backing, refuse access or detach')

    def live_route(self):
        # Exercise the actual supervisor and broker before separately repeating
        # whole and selected transfers with the independent snapshot oracle.
        from xel_importer import engine_identity, mounted_session
        from xel_importer.mount_view import verify_mount_view
        from unittest.mock import patch
        record=self.record
        parent=MountRequest(self.method,record_token(record),current_boot_id(),
                            Slice(0,record.size,record.sector),'auto')
        checked=[]
        def stop(args,env,uid,gid,directory,read,payload,authorized):
            require(payload['route']==[self.filesystem,self.scope.start,self.scope.length,self.scope.sector],
                    'Supervisor opened a different volume')
            require(authorized() and os.fstat(directory).st_ino>0,'Missing protected directory')
            verify_mount_view(directory,mounted_session.MountView(**payload['view']))
            checked.append(True)
            raise SourceDenied('Deliberate cancellation before copy')
        with patch.object(engine_identity,'TOOL_HASHES',Path.cwd()/'native-tool-sha256.txt'), \
                patch.dict(os.environ,PATH=os.environ['XEL_LAB_READER_DIR']+':/usr/bin:/bin'), \
                patch.object(mounted_session,'start_consumer',stop):
            try:
                mounted_session.supervise(self.source_fd,record,parent,self.root,{},65534,65534,lambda:True)
            except NativeReleaseUnconfirmed:raise
            except SourceDenied as exc:
                require(str(exc)=='Deliberate cancellation before copy' and checked==[True],
                        'Live auto route failed: '+str(exc))
            else:raise AssertionError('Cancellation ignored')
        verify_fd(self.source_fd,record)
        print('PASS: supervised automatic partition, cancellation and release',self.method,self.filesystem,flush=True)

    def start(self):
        from xel_importer.mount_worker import detected_volumes
        from xel_importer import engine_identity
        from xel_importer.ntfs_probe import live_marker
        from unittest.mock import patch
        actual=detected_volumes(self.source_fd,self.record,lambda:True)
        require(actual==((self.scope,self.filesystem),),'Independent partition routing disagrees with formatter')
        if self.filesystem!='ext4':self.live_route()
        if self.filesystem=='ntfs':
            with patch.object(engine_identity,'TOOL_HASHES',Path.cwd()/'native-tool-sha256.txt'), \
                    patch.dict(os.environ,PATH=os.environ['XEL_LAB_READER_DIR']+':/usr/bin:/bin'):
                require(live_marker(self.source_fd,self.record,self.scope,lambda:True)=='clean',
                        'Bounded NTFS marker required in addition to independent snapshot')
            print('PASS: live non-root NTFS metadata and hibernation inspection',self.method,flush=True)
        parent,child_channel=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        self.channel=parent
        try:
            self.process=subprocess.Popen(['/usr/bin/setpriv','--bounding-set=-all,+sys_admin','--inh-caps=-all',
                '--ambient-caps=-all','--no-new-privs','--pdeathsig','KILL',sys.executable,'-B',__file__,
                '--broker',str(self.source_fd),str(child_channel.fileno()),str(self.root),str(os.getpid())],
                pass_fds=(self.source_fd,child_channel.fileno()),stdin=subprocess.DEVNULL,
                env={'PATH':'/usr/sbin:/usr/bin:/bin','PYTHONPATH':os.getcwd()+':'+str(Path(__file__).parent.resolve()),'LC_ALL':'C'})
        finally:child_channel.close()
        request={'record':asdict(self.record),'method':self.method,'generation':record_token(self.record),
                 'boot_id':current_boot_id(),'scope':asdict(self.scope),'filesystem':self.filesystem}
        if self.filesystem=='ntfs':request['ntfs_evidence']=asdict(self.ntfs_evidence())
        parent.send(json.dumps(request).encode())
        self.directory,self.mapping=receive_fd(parent)
        require(stat.S_ISDIR(os.fstat(self.directory).st_mode),'Broker exported something other than mounted directory')
        name=self.mapping['name'];require(re.fullmatch(r'loop[0-9]+',name) and name!=self.loop.name,'Unexpected mapping')
        actual=read_record(Path('/dev')/name,'Independent observer')
        require(actual.dev==tuple(self.mapping['dev']) and actual.diskseq==self.mapping['diskseq']
                and actual.size==self.scope.length,'Independent scoped loop mismatch')
        actual_namespace=os.readlink(f'/proc/{self.process.pid}/ns/mnt')
        require(actual_namespace not in (os.readlink('/proc/self/ns/mnt'),os.readlink('/proc/1/ns/mnt')),
                'Independent namespace identity did not change')
        mountinfo=Path(f'/proc/{self.process.pid}/mountinfo').read_text().splitlines()
        matching=[line for line in mountinfo if line.split()[2]==':'.join(map(str,actual.dev))]
        require(len(matching)==1 and {'ro','nodev','nosuid','noexec'}<=set(matching[0].split()[5].split(',')) and int(matching[0].split()[0])==self.mapping['view']['mount'],
                'Independent mount flags or identity differ')
        require(not any(line.split()[2]==':'.join(map(str,actual.dev)) for line in Path('/proc/self/mountinfo').read_text().splitlines()),
                'Private mount leaked into observer namespace')
        verify_mount_view(self.directory,MountView(**self.mapping['view']))
        verify_fd(self.source_fd,self.record);denied_exclusive(self.loop)
        print(f'PASS: {self.method} {self.filesystem} separate capability-only broker, exact mounted partition, private namespace',flush=True)

    def ntfs_evidence(self):
        # Independent root observer snapshots only the generated bounded
        # partition while retaining the exclusive read-only source lease.
        verify_fd(self.source_fd,self.record)
        data=os.pread(self.source_fd,self.scope.length,self.scope.start)
        require(len(data)==self.scope.length,'Short NTFS fixture snapshot')
        verify_fd(self.source_fd,self.record)
        fd=seal_image(data)
        script="""
import os,sys,shutil
from pathlib import Path
from xel_importer import engine_identity
from xel_importer.native_reader import Slice,ntfs_mount_marker
status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
assert os.geteuid()==65534 and status['NoNewPrivs'].strip()=='1'
assert all(int(status[k].strip(),16)==0 for k in ('CapEff','CapPrm','CapBnd','CapInh','CapAmb'))
engine_identity.TOOL_HASHES=Path(sys.argv[4])
os.environ['XEL_REQUIRE_TOOL_MANIFEST']='1'
actual=shutil.which('xel-fs-reader')
assert engine_identity.status('xel-fs-reader',actual)=='matches',('lab parser identity',actual,engine_identity.status('xel-fs-reader',actual))
fd=int(sys.argv[1]); print(ntfs_mount_marker(fd,Slice(0,int(sys.argv[2]),int(sys.argv[3])),lambda:True),flush=True)
"""
        try:
            result=subprocess.run(['/usr/bin/setpriv','--reuid=65534','--regid=65534','--clear-groups',
                '--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all','--no-new-privs',
                sys.executable,'-B','-c',script,str(fd),str(self.scope.length),str(self.scope.sector),str(Path.cwd()/'native-tool-sha256.txt')],
                pass_fds=(fd,),capture_output=True,timeout=40,
                env={'PATH':os.environ['XEL_LAB_READER_DIR']+':/usr/bin:/bin','PYTHONPATH':os.getcwd(),'LC_ALL':'C'})
            require(result.returncode==0 and result.stdout==b'clean\n','Independent non-root NTFS parser refused: '+repr(result.stderr))
        finally:os.close(fd)
        return NtfsLabEvidence(record_token(self.record),self.scope.start,self.scope.length,self.scope.sector,
            hashlib.sha256(data).hexdigest(),'clean')

    def read(self):
        require(self.process.poll() is None,'Broker terminated before directory read')
        # Ordinary reader stays in the observer namespace. Only the exact
        # directory descriptor (not the raw FD or namespace) is inherited.
        result=subprocess.run(['/usr/bin/setpriv',
                '--reuid=65534','--regid=65534','--clear-groups','--bounding-set=-all','--inh-caps=-all',
                '--ambient-caps=-all','--no-new-privs',sys.executable,'-B','-c',READER,str(self.directory),json.dumps(self.mapping['view']),os.readlink('/proc/self/ns/mnt')],
                pass_fds=(self.directory,),capture_output=True,timeout=15,
                env={'PATH':'/usr/sbin:/usr/bin:/bin','PYTHONPATH':os.getcwd(),'LC_ALL':'C'})
        require(result.returncode==0,'Unprivileged reader failed: '+repr(result.stderr))
        print(result.stdout.decode().strip(),flush=True)

    def import_files(self,mode,share=None,engine='rsync'):
        require(self.process.poll() is None,'Broker terminated before import')
        if self.workload=='payload-dense-over4gib':
            dense=os.stat('dense.bin',dir_fd=self.directory,follow_symlinks=False)
            require(stat.S_ISREG(dense.st_mode) and dense.st_size>4*1024**3 and dense.st_blocks*512>=dense.st_size,
                    'Actual mounted dense input geometry differs')
        with generated_workspace('xel-run225-import-', '/mnt' if self.workload in PAYLOAD_WORKLOADS else '/run') as temp:
            base=Path(temp);os.chown(base,65534,65534);base.chmod(0o700)
            kind='cifs' if share is not None else 'local'
            output=oracle=base
            if share is not None:
                mount,server=share
                name=base.name+'-'+self.method.replace('+','plus')+'-'+mode
                output=mount/name;output.mkdir(mode=0o700)
                oracle=server/name
                require(oracle.is_dir(),'CIFS output not present on independent server')
            lease,keep=os.pipe2(os.O_CLOEXEC)
            def revoke():
                nonlocal keep
                if keep is not None:os.close(keep);keep=None
            scope=hashlib.sha256(json.dumps(asdict(self.scope),sort_keys=True).encode()).hexdigest()
            start=time.monotonic_ns()
            try:
                result=run_consumer(['/usr/bin/setpriv',
                    '--reuid=65534','--regid=65534','--clear-groups','--bounding-set=-all','--inh-caps=-all',
                    '--ambient-caps=-all','--no-new-privs',sys.executable,'-B',
                    str(Path(__file__).with_name('lab_run225_mounted_import.py').resolve()),str(self.directory),
                    str(lease),str(base),mode,record_token(self.record),scope,self.filesystem,json.dumps(self.mapping['view']),os.readlink('/proc/self/ns/mnt'),str(output),kind,self.workload,engine],(self.directory,lease),revoke,timeout=1200 if self.workload in PAYLOAD_WORKLOADS else 180 if self.benchmark_manifest is not None else 60,env={'PATH':'/usr/sbin:/usr/bin:/bin','PYTHONPATH':os.getcwd(),'LC_ALL':'C'})
            finally:os.close(lease);revoke()
            if result.returncode!=0:
                print('RUN225_MOUNTED_CASE_FAILURE '+json.dumps({'method_fixture':self.method,'filesystem':self.filesystem,
                    'sector':self.sector,'destination':kind,'selection':mode,'elapsed_seconds':(time.monotonic_ns()-start)/1e9,
                    'returncode':result.returncode},sort_keys=True),flush=True)
                # Generated fixture names only; distinguish stale client
                # enumeration from missing server-side content.
                for observation,root in (('server',oracle),('client',output)):
                    entries=(str(p.relative_to(root)) for p in root.rglob('*'))
                    sample=[];count=0
                    for item in entries:
                        if len(sample)<24:sample.append(item)
                        count+=1
                    print('Failed stage tree:',observation,count,sample,flush=True)
                with sqlite3.connect(base/'state'/'state.sqlite') as conn:
                    print('Failed manifest counts:',conn.execute('SELECT kind,status,COUNT(*) FROM import_plan_entries GROUP BY kind,status').fetchall(),flush=True)
                    print('Failed manifest sample:',conn.execute('SELECT dest_path,kind,status FROM import_plan_entries ORDER BY ordinal LIMIT 24').fetchall(),flush=True)
            if result.returncode<0 or b'NativeReleaseUnconfirmed' in result.stderr:
                raise NativeReleaseUnconfirmed('Mounted consumer release unconfirmed: '+repr(result.stderr))
            require(result.returncode==0,'Unprivileged mounted import failed: '+repr(result.stderr))
            print(result.stdout.decode().strip(),flush=True)
            if self.benchmark_manifest is not None:
                require(mode=='whole','Generated benchmark requires whole volume')
                expected=self.benchmark_manifest
                require(independent_manifest(oracle/'archive')==expected,'Generated corpus server-side manifest differs')
                if self.workload=='payload-dense-over4gib':
                    dense=(oracle/'archive'/'dense.bin').stat()
                    require(dense.st_size>4*1024**3 and dense.st_blocks*512>=dense.st_size,'Dense large-file output geometry differs')
                files={p:r[2] for p,r in expected.items() if r[0]=='file'}
                self.check_manifest_db(base,output,oracle,files)
                verify_fd(self.source_fd,self.record);denied_exclusive(self.loop)
                print('RUN225_ORIGINAL_CORPUS '+json.dumps({'method_fixture':self.method,'filesystem':self.filesystem,'workload':self.workload,
                    'engine':engine,'destination':kind,'verified_files':len(files),'verified_bytes':sum(r[1] for r in expected.values() if r[0]=='file'),
                    'elapsed_to_oracle_seconds':(time.monotonic_ns()-start)/1e9,
                    'scope':'mounted fixture only; child launch through independent oracle; excludes broker setup/release'},sort_keys=True),flush=True)
                return
            files=({p:b for p,b in RSYNC_FILES.items() if '\n' not in p} if mode=='whole' else
                   {'selected/keep.txt':RSYNC_FILES['selected/keep.txt']})
            dirs=set(RSYNC_DIRS if mode=='whole' else ('selected','selected/empty'))
            mtimes=RSYNC_MTIMES
            if self.filesystem!='ext4':
                files={'sample.txt':RSYNC_FILES['sample.txt']};dirs=set()
                # Exact kernel-observed timestamp only, no claim of native
                # timezone or precision for these FAT/exFAT fixtures.
                mtimes={'sample.txt':os.stat('sample.txt',dir_fd=self.directory,follow_symlinks=False).st_mtime_ns}
            archive=oracle/'archive';actual_files={};actual_dirs=set()
            for path in archive.rglob('*'):
                name=path.relative_to(archive).as_posix();st=path.lstat()
                require(name in files or name in dirs,'Unexpected published entry')
                require(st.st_mtime_ns==mtimes[name],'Independent timestamp mismatch')
                if stat.S_ISREG(st.st_mode):actual_files[name]=hashlib.sha256(path.read_bytes()).hexdigest()
                elif stat.S_ISDIR(st.st_mode):actual_dirs.add(name)
                else:raise RuntimeError('Unexpected published object')
            expected={p:hashlib.sha256(b).hexdigest() for p,b in files.items()}
            require(actual_files==expected and actual_dirs==dirs,'Independent archive manifest mismatch')
            self.check_manifest_db(base,output,oracle,expected)
            verify_fd(self.source_fd,self.record);denied_exclusive(self.loop)
            print('RUN225_MOUNTED_CASE '+json.dumps({'method_fixture':self.method,'filesystem':self.filesystem,
                'sector':self.sector,'destination':kind,'selection':mode,'verified_files':len(files),
                'verified_bytes':sum(len(v) for v in files.values()),'elapsed_to_oracle_seconds':(time.monotonic_ns()-start)/1e9,
                'scope':'child launch through independent oracle; excludes shared broker setup/release'},sort_keys=True),flush=True)
            print(f'PASS: {kind} {self.method} {self.filesystem} {self.sector} {mode}: independent {len(files)} hashes, {len(dirs)} directories, exact known mtimes, no excluded entry leakage',flush=True)

    def inventory_scale(self):
        require(self.workload in WORKLOADS and self.process.poll() is None,'Live generated scale broker required')
        with tempfile.TemporaryDirectory(prefix='xel-run225-scale-inventory-',dir='/mnt') as temp:
            base=Path(temp);os.chown(base,65534,65534);base.chmod(0o700)
            scope=hashlib.sha256(json.dumps(asdict(self.scope),sort_keys=True).encode()).hexdigest()
            lease,keep=os.pipe2(os.O_CLOEXEC)
            try:
                result=subprocess.run(['/usr/bin/setpriv','--reuid=65534','--regid=65534','--clear-groups',
                    '--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all','--no-new-privs',sys.executable,'-B',
                    str(Path(__file__).with_name('lab_run225_inventory_scale.py').resolve()),str(self.directory),
                    str(lease),str(base),record_token(self.record),scope,json.dumps(self.mapping['view']),
                    os.readlink('/proc/self/ns/mnt'),self.workload],pass_fds=(self.directory,lease),
                    capture_output=True,timeout=300,env={'PATH':'/usr/sbin:/usr/bin:/bin','PYTHONPATH':os.getcwd(),'LC_ALL':'C'})
            finally:os.close(lease);os.close(keep)
            require(result.returncode==0,'Actual scale inventory failed: '+repr(result.stderr))
            print(result.stdout.decode().strip(),flush=True)
            # Root observer independently checks every persisted path, not
            # just a count or the child's aggregate. No unbounded row list.
            files,depth=WORKLOADS[self.workload]
            dirs=directories(self.workload)
            count=text_bytes=0
            with sqlite3.connect(base/'state'/'state.sqlite') as conn:
                for raw,dest,kind,size,status in conn.execute(
                        'SELECT raw_path,dest_path,kind,bytes,status FROM import_plan_entries ORDER BY dest_path'):
                    path=tuple(bytes.fromhex(x).decode('utf-8','strict') for x in json.loads(raw))
                    require(json.loads(dest)==['volume-01',*path] and size==0 and status=='planned',
                            'Unexpected persisted scale metadata')
                    if kind=='dir':
                        require(path in dirs,'Unexpected directory in scale inventory');dirs.remove(path)
                    else:
                        require(kind=='file' and path==file_path(self.workload,count),'Missing, duplicate or wrong scale file path')
                        count+=1
                        text_bytes+=len('/'.join(path).encode('utf-8'))+1
            require(count==files and not dirs,'Independent scale inventory count differs')
            if self.workload=='inventory-long-listing':
                require(text_bytes>32*1024*1024,'Long path listing workload too small')
            verify_fd(self.source_fd,self.record);denied_exclusive(self.loop)
            print('RUN225_INVENTORY_ORACLE '+json.dumps(dict(workload=self.workload,method_fixture=self.method,
                independent_files=count,independent_directories=depth,raw_path_text_lower_bound_bytes=text_bytes,
                note='no serialized native listing or HTTP response'),sort_keys=True),flush=True)

    def recovery_case(self,share,tamper):
        require(self.filesystem=='ext4' and self.process.poll() is None,'Live generated ext4 broker required')
        with tempfile.TemporaryDirectory(prefix='xel-run225-reconcile-',dir='/run') as temp:
            base=Path(temp);os.chown(base,65534,65534);base.chmod(0o700)
            mount,server=share
            output=mount/base.name;output.mkdir(mode=0o700);oracle=server/base.name
            scope=hashlib.sha256(json.dumps(asdict(self.scope),sort_keys=True).encode()).hexdigest()
            def current():
                require(self.process.poll() is None,'Mounted generation broker exited during recovery')
                verify_fd(self.source_fd,self.record);denied_exclusive(self.loop)
                verify_mount_view(self.directory,MountView(**self.mapping['view']))
            def invoke(phase,pins):
                current()
                lease,keep=os.pipe2(os.O_CLOEXEC)
                try:
                    result=subprocess.run(['/usr/bin/setpriv','--reuid=65534','--regid=65534','--clear-groups',
                        '--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all','--no-new-privs',sys.executable,'-B',
                        str(Path(__file__).with_name('lab_run225_mounted_recovery.py').resolve()),phase,str(self.directory),
                        str(lease),str(base),record_token(self.record),scope,json.dumps(self.mapping['view']),
                        os.readlink('/proc/self/ns/mnt'),str(output),json.dumps(pins)],pass_fds=(self.directory,lease),
                        capture_output=True,timeout=60,env={'PATH':'/usr/sbin:/usr/bin:/bin','PYTHONPATH':os.getcwd(),'LC_ALL':'C'})
                finally:os.close(lease);os.close(keep)
                current()
                return result
            def pin(path):
                fd=os.open(path,storage.DIR_FLAGS)
                try:
                    st=os.fstat(fd)
                    require(st.st_uid==65534 and not st.st_mode&0o077,'Private generated recovery directory required')
                    return st.st_dev,st.st_ino,storage.mount_id(fd)
                finally:os.close(fd)
            def state():
                with sqlite3.connect(base/'state'/'state.sqlite') as conn:
                    row,=conn.execute("SELECT status,source_sha256,staged_sha256,attempt,stage_dev,stage_ino,output_dev,output_ino FROM import_plan_entries WHERE kind='file'").fetchall()
                    scope_row,=conn.execute("SELECT source_generation,scope_digest,state FROM import_plans").fetchall()
                    require(scope_row==(record_token(self.record),scope,'sealed'),'Persisted generation/scope changed')
                return row
            first=invoke('stage',[])
            require(first.returncode==0,'Actual recovery staging failed: '+repr(first.stderr))
            pins=[pin(output/'batch-0'),pin(output/'archive')]
            crashed=invoke('crash',pins)
            require(crashed.returncode==73,'Expected lost acknowledgement process exit: '+repr(crashed.stderr))
            expected=RSYNC_FILES['sample.txt'];digest=hashlib.sha256(expected).hexdigest()
            final=oracle/'archive'/'sample.txt'
            retained=state()
            require(retained[:3]==('publishing',digest,digest) and retained[3]==1
                    and retained[6:]==(None,None) and final.read_bytes()==expected
                    and not (oracle/'batch-0'/'sample.txt').exists(),'Independent interrupted publication evidence differs')
            before=final.stat().st_ino
            client=(output/'archive'/'sample.txt').stat()
            require(retained[4:6]==(client.st_dev,client.st_ino),'Retained published output not original stage inode')
            altered=bytes([expected[0]^0xff])+expected[1:]
            if tamper:
                with final.open('r+b') as out:
                    out.write(altered);out.flush();os.fsync(out.fileno())
                require(final.read_bytes()==altered and hashlib.sha256(altered).hexdigest()!=digest,
                        'Independent tamper injection changed no bytes')
            result=invoke('reconcile',pins)
            if tamper:
                require(result.returncode!=0 and b'Fresh source/output verification failed' in result.stderr,
                        'Changed retained output did not fail exact rehash: '+repr(result.stderr))
                require(state()==retained and final.read_bytes()==altered,
                        'Failed reconciliation changed retained artifact or status')
            else:
                require(result.returncode==0,'Fresh exact acknowledgement failed: '+repr(result.stderr))
                require(state()==('published',*retained[1:6],client.st_dev,client.st_ino) and final.read_bytes()==expected,
                        'Resumed publication status or independent bytes differ')
            require(final.stat().st_ino==before and pin(output/'batch-0')==pins[0] and pin(output/'archive')==pins[1]
                    and not (oracle/'batch-0'/'sample.txt').exists(),
                    'Recovery replaced retained identity or recreated staging output')
            verify_fd(self.source_fd,self.record);denied_exclusive(self.loop)
            print(f'PASS: {self.method} real CIFS lost acknowledgement, separate fresh process; '+('tampered output retained and denied' if tamper else 'exact output rehashed and acknowledged without rewrite'),flush=True)

    def check_manifest_db(self,base,output,oracle,expected):
        with sqlite3.connect(base/'state'/'state.sqlite') as conn:
            conn.row_factory=sqlite3.Row
            entries=conn.execute('SELECT * FROM import_plan_entries').fetchall()
            require(all(row['status']==('skipped' if row['kind']=='excluded' else 'published') for row in entries),
                    'Unexpected persisted manifest completion state')
            found=set()
            for row in entries:
                if row['kind']=='file':
                    name='/'.join(json.loads(row['dest_path'])[1:]);st=(output/'archive'/name).stat()
                    require(row['source_sha256']==row['staged_sha256']==expected[name] and
                            (row['output_dev'],row['output_ino'])==(st.st_dev,st.st_ino),
                            'Persisted hash or publication inode mismatch')
                    found.add(name)
            require(found==set(expected),'Persisted manifest file set differs')
        require(not any(p.is_file() for p in (oracle/'stage').rglob('*')),'Transferred source payload retained in stage')

    def release(self,*,crash=False):
        if self.directory is not None:os.close(self.directory);self.directory=None
        if crash:
            self.process.kill()
            require(self.process.wait(timeout=10)==-signal.SIGKILL,'Expected injected broker crash')
        else:
            self.channel.send(b'release');self.channel.settimeout(15)
            require(self.channel.recv(128)==b'released','Broker release unconfirmed')
            require(self.process.wait(timeout=10)==0,'Broker release exit mismatch')
        self.channel.close();self.channel=None
        self.confirm_mapping_gone()
        verify_fd(self.source_fd,self.record);denied_exclusive(self.loop)
        print(f'PASS: {self.method} independent scoped mapping release after {"SIGKILL" if crash else "revocation"}, source lease retained',flush=True)

    def confirm_mapping_gone(self):
        if self.mapping is None:return
        sys=Path('/sys/class/block')/self.mapping['name']/'loop'/'backing_file'
        deadline=time.monotonic()+5
        while sys.exists() and time.monotonic()<deadline:time.sleep(.05)
        if sys.exists():raise NativeReleaseUnconfirmed('Observer could not confirm released scoped mapping')
        # The exact mapping's release was observed. Its loop name can now
        # be reused by an unrelated later trial; never query it again.
        self.mapping=None

    def finish(self):
        if self.directory is not None:os.close(self.directory);self.directory=None
        if self.channel is not None:self.channel.close();self.channel=None
        if self.process is not None and self.process.poll() is None:
            try:self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.kill();self.process.wait(timeout=10)
        # Never release the original exclusive source or mark cleanup if the
        # detached consumer may still hold its private scoped mapping.
        self.confirm_mapping_gone()
        if self.source_fd is not None:os.close(self.source_fd);self.source_fd=None
        if self.loop is not None:
            self.check_owned()
            fd=os.open(self.loop,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
            try:
                verify_fd(fd,self.record)
                digest=hashlib.sha256()
                for offset in range(0,self.record.size,1024*1024):digest.update(os.pread(fd,min(1024*1024,self.record.size-offset),offset))
                require(digest.hexdigest()==self.expected,'Generated source hash changed')
            finally:os.close(fd)
            subprocess.run(['losetup','--detach',str(self.loop)],check=True,timeout=10)
            require(independent_digest(self.file)==self.expected,'Backing file changed')
            print(f'PASS: {self.method} source exclusive lease released/reacquired, original bytes unchanged',flush=True)


def check_c_destination(share,record):
    # Real mounted CIFS, independent writer child under peer UID/GID, and
    # actual root-owned JSON. No ordinary guest inventory/HTTPS claim.
    mount,server=share
    parent=mount/'c-profile-target';parent.mkdir(mode=0o700)
    def identity(path):
        st=path.stat();return [st.st_dev,st.st_ino]
    row=dict(version=1,purpose='disposable-c-browser',epoch='a'*32,
             observation=record_token(record),operator=1,expires=time.time()+180,root='archive',
             root_path=str(mount),source='//127.0.0.1/archive',root_identity=identity(mount),
             parts=['c-profile-target'],parent=identity(parent),name='output',preflight='preview',job='import')
    path=mount.parent/'c-profile.json'
    path.write_text(json.dumps(row));path.chmod(0o644)
    review=CDeploymentReview.parse(trusted_json(path))
    root=Destination('archive',str(mount),'//127.0.0.1/archive',(1,))
    require(checked_destination(review,root,65534,65534),'Actual C independent CIFS writer rejected valid target')
    require(not checked_destination(review,root,65533,65533),'Wrong writer unexpectedly authorized')
    require(not checked_destination(replace(review,parent=(0,1)),root,65534,65534),'Wrong parent authorized')
    require(not checked_destination(replace(review,root_identity=(0,1)),root,65534,65534),'Wrong root authorized')
    wrong='//127.0.0.1/not-archive'
    require(not checked_destination(replace(review,source=wrong),replace(root,source=wrong),65534,65534),'Wrong share authorized')
    checker=ScopedWriterChecker(review,root,65534,65534)
    try:
        assert checker.check() and checker.check()
        pid=checker.process.pid
        # Replace the named directory on the independent server without touching
        # any user data. The old inode is still retained under the moved name.
        prior=(server/'c-profile-target').stat()
        (server/'c-profile-target').rename(server/'c-profile-target-moved')
        (server/'c-profile-target').mkdir(mode=0o700)
        os.chown(server/'c-profile-target',prior.st_uid,prior.st_gid)
        require(not checker.check(),'Persistent checker accepted replaced exact CIFS parent')
        require(not checker.check(),'Failed persistent checker revived')
        require(checker.process.pid==pid,'Writer process was not persistent')
        require(not checked_destination(review,root,65534,65534),'Replaced exact CIFS parent authorized')
    finally:checker.close()
    require(checker.process.poll() is not None,'Independent checker release unconfirmed')
    print('PASS: actual root-owned C profile and persistent nonroot CIFS writer, wrong UID/root/share/parent and server-side replacement denied',flush=True)


def main():
    require(os.environ.get('CI')=='true' and os.environ.get('GITHUB_ACTIONS')=='true' and os.geteuid()==0,
            'Dedicated disposable CI only')
    trials=[]
    with tempfile.TemporaryDirectory(prefix='xel-run225-brokers-',dir='/run') as temp:
        base=Path(temp)
        try:
            with cifs(c_profile_scope=True) as share:
                for method,sector in (('C',512),('D+',4096)):
                    trial=Trial(base,method,sector);trials.append(trial)
                    if method=='C':check_c_destination(share,trial.record)
                    trial.start();trial.read()
                    trial.import_files('whole');trial.import_files('selected')
                    trial.import_files('whole',share);trial.import_files('selected',share)
                    trial.recovery_case(share,False);trial.recovery_case(share,True)
                trials[0].release()
                trials[1].read()  # A release must not disturb B's held mapping.
                trials[1].release(crash=True)
                # Independently formatted clean-media eligibility through the
                # actual broker, not a bypass of the cleanliness gate.
                for filesystem in ('fat16','fat32','exfat','ntfs'):
                    for method in ('C','D+'):
                        trial=Trial(base,method,512,filesystem);trials.append(trial)
                        trial.start();trial.read();trial.import_files('whole');trial.import_files('selected')
                        trial.import_files('whole',share);trial.import_files('selected',share)
                        trial.release()
        finally:
            for trial in trials:trial.finish()


def benchmark():
    require(os.environ.get('CI')=='true' and os.environ.get('GITHUB_ACTIONS')=='true' and os.geteuid()==0,
            'Dedicated disposable CI only')
    failures=[]
    with tempfile.TemporaryDirectory(prefix='xel-run225-bench-',dir='/run') as temp,cifs(c_profile_scope=True) as share:
        base=Path(temp)
        for rep in range(2):
            for method in (('C','D+') if rep==0 else ('D+','C')):
                for kind in (('local','cifs') if rep==0 else ('cifs','local')):
                    area=base/f'{rep}-{method.replace("+","plus")}-{kind}';area.mkdir()
                    trial=None;begin=None;status='failed'
                    try:
                        trial=Trial(area,method,512,workload='run18-33')
                        begin=time.monotonic()
                        trial.start()
                        for engine in (('rsync','directory') if rep==0 else ('directory','rsync')):
                            trial.import_files('whole',share if kind=='cifs' else None,engine=engine)
                        trial.release()
                        status='verified'
                    except Exception as exc:
                        failures.append((rep,method,kind,repr(exc)))
                        print('RUN225_BENCH_ERROR '+repr(failures[-1]),flush=True)
                    finally:
                        try:
                            if trial is not None:
                                # Source hash and confirmed detach are part of the gate.
                                trial.finish()
                        except BaseException:
                            status='cleanup-unconfirmed'
                            raise
                        finally:
                            print('RUN225_BENCH_TRIAL '+json.dumps(dict(repetition=rep,method_fixture=method,destination=kind,
                                workload='run18-original-33',engine='paired-directory-and-rsync-fixture',status=status,
                                elapsed_mount_to_release_and_source_oracle_seconds=None if begin is None else time.monotonic()-begin,
                                cache='uncontrolled; independent generated source; not a scored comparison'),sort_keys=True),flush=True)
    require(not failures,'Original corpus mounted benchmark failures: '+repr(failures))


def disk_workspace(required_bytes,required_inodes):
    require(os.environ.get('CI')=='true' and os.environ.get('GITHUB_ACTIONS')=='true' and os.geteuid()==0,
            'Dedicated disposable CI only')
    parent=Path('/mnt')
    st=parent.lstat();space=os.statvfs(parent)
    fd=os.open(parent,storage.DIR_FLAGS)
    try:
        matching=[line for line in Path('/proc/self/mountinfo').read_text().splitlines()
                  if int(line.split()[0])==storage.mount_id(fd)]
        require(len(matching)==1 and matching[0].split(' - ')[1].split()[0] in ('ext4','xfs','btrfs'),
                'Scale lab requires an independently identified disk-backed workspace')
    finally:os.close(fd)
    require(stat.S_ISDIR(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022
            and space.f_bavail*space.f_frsize>=required_bytes and space.f_favail>=required_inodes,
            'Insufficient trusted disk-backed space or inodes for isolated scale lab')
    return parent


def scale_inventory():
    parent=disk_workspace(3*1024**3,150000)
    for workload,method in (('inventory-100001','C'),('inventory-long-listing','D+')):
        with tempfile.TemporaryDirectory(prefix='xel-run225-scale-',dir=parent) as temp:
            trial=Trial(Path(temp),method,512,workload=workload)
            try:
                trial.start();trial.inventory_scale();trial.release()
            finally:trial.finish()


def payload_scale(workload):
    files,dirs,total,image_bytes=PAYLOAD_WORKLOADS[workload]
    # Peak construction: generated payload, original image and wrapped image.
    # Then delete only those generated inputs and retain source plus output.
    parent=disk_workspace(total+2*image_bytes+2*1024**3,max(5000,3*(files+dirs)))
    failures=[]
    for method,kind in (('C','local'),('D+','cifs')):
        disk_workspace(total+2*image_bytes+2*1024**3,max(5000,3*(files+dirs)))
        trial=None;begin=None;status='failed';cleanup_attempted=False
        def cleanup_trial():
            nonlocal status,cleanup_attempted
            if trial is None or cleanup_attempted:return
            cleanup_attempted=True
            try:trial.finish()
            except BaseException:
                status='cleanup-unconfirmed';raise
        with generated_workspace('xel-run225-payload-',parent) as temp:
            try:
                trial=Trial(Path(temp),method,512,workload=workload)
                if kind=='local':
                    begin=time.monotonic()
                    trial.start();trial.import_files('whole');trial.release()
                else:
                    with cifs(disk_backed=True) as share:
                        # Begin after separate server setup, as in the
                        # original corpus trial; mount/cleanup included.
                        begin=time.monotonic()
                        try:trial.start();trial.import_files('whole',share);trial.release()
                        finally:cleanup_trial() # verified source/mapping cleanup before SMB teardown
                status='verified'
            except Exception as exc:
                failures.append((method,kind,repr(exc)))
                print('RUN225_PAYLOAD_FAILURE '+repr(failures[-1]),flush=True)
                if status=='cleanup-unconfirmed':raise
                if isinstance(exc,NativeReleaseUnconfirmed):
                    status='consumer-release-unconfirmed';raise
            finally:
                try:cleanup_trial()
                finally:
                    print('RUN225_PAYLOAD_TRIAL '+json.dumps(dict(workload=workload,method_fixture=method,destination=kind,
                        files=files,logical_bytes=total,status=status,elapsed_mount_to_release_and_source_oracle_seconds=None if begin is None else time.monotonic()-begin,
                        scope='diagnostic mounted fixture; methods/destinations differ; not scored'),sort_keys=True),flush=True)
    require(not failures,'Generated payload fixture failures: '+repr(failures))


if __name__=='__main__':
    if sys.argv[1:2]==['--broker']:child(sys.argv[2:])
    elif sys.argv[1:]==['--benchmark']:benchmark()
    elif sys.argv[1:]==['--scale-inventory']:scale_inventory()
    elif len(sys.argv)==3 and sys.argv[1]=='--payload-scale':payload_scale(sys.argv[2])
    else:main()
