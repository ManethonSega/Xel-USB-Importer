"""Generated D+ source and real unprivileged peer, HTTPS app and CIFS target.

Uses the normal profile, registry, queue and server. Simulates host admission
on a disposable loop, without a Docker runtime or a physical USB attachment.
"""
import contextlib
import json
import os
from pathlib import Path
import select
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import replace

from xel_importer.c_authority import Server, record_token
from xel_importer.c_source import verify_fd
from xel_importer.dplus_authority import DplusPolicy,DplusAuthority,DYNAMIC_SOCKET,HELPER_UID
from xel_importer.dplus_profile import DeploymentGrantBroker,DeploymentReview,PROFILE
from xel_importer.dplus_hotplug import HostHotplugPolicy,admit,current_boot_id
from xel_importer.dplus_mounted import serve_once
from xel_importer.mount_worker import MountRequest
from xel_importer.native_reader import Slice
from xel_importer.mounted_session import MountedProtectedWorker
from xel_importer.protected_worker import ProtectedWorker


def route(record):
    return MountRequest('D+',record_token(record),current_boot_id(),Slice(0,record.size,record.sector),'auto')


def helper(fd,node,policy,peer,mounted,slot=None,revoke_fd=None):
    if (slot is None)!=(revoke_fd is None):raise ValueError('Slot requires a dedicated revocation channel')
    binding=None
    review=DeploymentReview.load()
    if slot is not None:
        binding,review=next((b,r) for b,r in review.entries if b.slot==slot)
        assert os.getegid()==binding.gid and Path(node).name==binding.node
    status=dict(s.split(':',1) for s in Path('/proc/self/status').read_text().splitlines() if ':' in s)
    assert os.geteuid()==(binding.uid if binding else HELPER_UID) and status['NoNewPrivs'].strip()=='1' and all(
        int(status[k],16)==0 for k in ('CapEff','CapBnd','CapInh','CapPrm','CapAmb'))
    channel=socket.socket(fileno=fd)
    config=replace(DplusPolicy.parse(policy),peer_uid=peer)
    record=review.request.record()
    assert config.matches(record)
    if binding is not None:
        channel.settimeout(15)
        if channel.recv(33)!=review.slot_pin(binding.slot):
            raise RuntimeError('Startup review differs from independent supervisor')
        channel.settimeout(None)
    broker=DeploymentGrantBroker(PROFILE,config,None,None,binding=binding,slot_review=review if binding else None)
    name,preflight,job=review.import_review
    class Inventory:
        def scan(self):return [record]
    class Monitor:
        def changed(self):return False
    def guard():
        def live():return revoke_fd is None or not select.select([revoke_fd],[],[],0)[0]
        return (live() and review.request.boot_id==current_boot_id() and
                Path(record.path,'diskseq').read_text().strip()==str(record.diskseq) and
                Path(record.path,'ro').read_text().strip()=='1' and live())
    def factory(r,checks,timeout):
        source=os.open(node,os.O_RDONLY|os.O_NOFOLLOW|os.O_EXCL|os.O_NONBLOCK|os.O_CLOEXEC)
        try:
            verify_fd(source,r)
            if not mounted or job not in broker.issued:
                return ProtectedWorker(source,r,checks,timeout,lab_stderr=True)
            scope=dict(epoch=review.epoch,job=job,root=review.root,operator=review.operator)
            return MountedProtectedWorker(source,r,checks,request=route(r),config=scope,root=None,writer=None,
                                          supervisor=channel,review=review,timeout=timeout,lab_stderr=True)
        finally:os.close(source)
    authority=DplusAuthority(config,Inventory(),Monitor(),guard=guard,policy_current=guard,ticket=None,
                             destination=None,worker_factory=factory,grant_broker=broker)
    authority.cid=review.epoch
    assert authority.status()['protected']==1
    with channel,Server(binding.socket_path if binding else DYNAMIC_SOCKET,authority) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            print('ready',flush=True)
            assert sys.stdin.readline()=='stop\n'
            assert not authority.leases and authority.consumed=={preflight,job}
        finally:
            authority.stop();server.shutdown();thread.join(5)


def run(area,mount,uid,gid,record,current,state,name,web,*,mounted):
    from test_dplus_hotplug import policy_row,source
    host=HostHotplugPolicy.parse(policy_row(allowed_majors=[7],destinations={'root':[1]}))
    request,policy=admit(host,source(dev=record.dev,diskseq=record.diskseq,size=record.size,
                                     sector=record.sector,sysfs_path=record.path))
    reviewed=request.record()
    assert current() and reviewed.dev[0]==7 and HELPER_UID!=uid
    epoch,preflight,job=(uuid.uuid4().hex for _ in range(3))
    st=mount.stat()
    settings=dict(state=str(state),epoch=epoch,job=job,root='root',operator=1,parts=[],name=name,
                  root_path=str(mount),parent=[st.st_dev,st.st_ino],share='//127.0.0.1/archive')
    row=dict(version=1,purpose='disposable-dplus-browser',request=request.row(),epoch=epoch,
             operator=1,expires=time.time()+600,root='root',parts=[],parent=settings['parent'],image=None)
    row['import']=dict(name=name,preflight=preflight,job=job)
    private=area/'private';private.mkdir(mode=0o700)
    assert not PROFILE.parent.exists() and not DYNAMIC_SOCKET.parent.parent.exists()
    with contextlib.ExitStack() as cleanup:
        for folder in (PROFILE.parent,DYNAMIC_SOCKET.parent.parent,DYNAMIC_SOCKET.parent):
            folder.mkdir(mode=0o755)
            cleanup.callback(folder.rmdir)
        os.chown(DYNAMIC_SOCKET.parent,HELPER_UID,HELPER_UID)
        with PROFILE.open('x') as out:json.dump(row,out)
        cleanup.callback(PROFILE.unlink)
        PROFILE.chmod(0o644)
        review=DeploymentReview.load()
        alias=Path(cleanup.enter_context(tempfile.TemporaryDirectory(prefix='xel-dplus-slot-',dir='/tmp')))
        alias.chmod(0o711)
        node=alias/'sdz'
        os.mknod(node,stat.S_IFBLK|0o440,os.makedev(*record.dev))
        os.chown(node,0,11002)
        local,remote=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        cleanup.enter_context(local);cleanup.enter_context(remote)
        local.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
        local.settimeout(240)
        command=['/usr/bin/setpriv','--no-new-privs','--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all',
                 '--clear-groups','--reuid=10002','--regid=11002',sys.executable,'-B',str(Path.cwd()/'lab_run225_dplus_mount.py'),
                 str(remote.fileno()),str(node),json.dumps(policy),str(uid),str(int(mounted))]
        proc=subprocess.Popen(command,pass_fds=(remote.fileno(),),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        remote.close()
        cleanup.callback(DYNAMIC_SOCKET.unlink,missing_ok=True)
        try:
            assert select.select([proc.stdout],[],[],20)[0] and proc.stdout.readline()=='ready\n'
            os.chown(DYNAMIC_SOCKET,HELPER_UID,gid);DYNAMIC_SOCKET.chmod(0o660)
            def serve_claim():
                from xel_importer.active_transfer import transfer_scope,pulse
                def live():
                    if proc.poll() is not None or not current() or DeploymentReview.load()!=review:return False
                    pulse(review)
                    return True
                # Match ReviewedSlot.serve: an idle preview never starts renewal.
                if not select.select([local],[],[],240)[0]:raise TimeoutError('No D+ claim')
                with transfer_scope(review):
                    return serve_once(local,proc.pid,HELPER_UID,reviewed,route(reviewed),private,settings,(uid,gid),live)
            if not mounted:web(job)
            else:
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=1) as pool:
                    receipt=pool.submit(serve_claim)
                    try:web(job)
                    finally:
                        if not receipt.done():local.shutdown(socket.SHUT_RDWR)
                    receipt.result(timeout=30)
            proc.communicate('stop\n',timeout=15)
            assert proc.returncode==0 and current()
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=10)


if __name__=='__main__':
    if len(sys.argv) not in (6,8):raise SystemExit(2)
    extra=tuple(map(int,sys.argv[6:]))
    helper(int(sys.argv[1]),sys.argv[2],json.loads(sys.argv[3]),int(sys.argv[4]),bool(int(sys.argv[5])),*extra)
