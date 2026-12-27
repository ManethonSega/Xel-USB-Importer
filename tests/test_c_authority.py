"""Run 12 disposable policy, socket and worker-boundary tests.
No host block device is used here. The separate CI loop lab tests the real ABI.
"""
from dataclasses import replace
from pathlib import Path
import base64
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from xel_importer.c_authority import (Authority, AuthorityConfig, Destination, Ticket,
                                      Server, probe, protect_record, _unmounted_everywhere)
from xel_importer.c_client import QualificationReader
from xel_importer.c_source import BlockIdentity, GuestPolicy, LinuxInventory, SourceDenied, protect_fd, BLKROSET


def record(**kwargs):
    r=BlockIdentity("sda","/sys/devices/disposable",(8,0),12,1048576,512,"usb1/2","Fixture",
                    "reader",(),True,True,"TARGET_QUALIFICATION_REQUIRED")
    return replace(r,**kwargs)


class FixtureWorker:
    def __init__(self,r,authorized,**kwargs):
        self.record=r;self.authorized=authorized;self.released=False;self.credentials=kwargs
        if not authorized(r).allowed():raise SourceDenied("Denied")
    def read(self,offset,length):
        if self.released or not self.authorized(self.record).allowed():raise SourceDenied("Denied")
        if type(offset) is not int or offset<0 or offset+length>self.record.size:raise SourceDenied("Bounds")
        return b"x"*length
    def close(self):self.released=True


class CAuthorityTests(unittest.TestCase):
    def setUp(self):
        uid=os.getuid() or 65534
        gid=os.getgid() or 65534
        self.config=AuthorityConfig(uid,gid,uid+1,gid+1,(Destination("archive","/mnt/xel","//nas/archive",(1,)),))
        self.inventory=Mock(); self.inventory.scan.return_value=[record()]
        self.monitor=Mock(); self.monitor.changed.return_value=False
        self.guard=Mock(return_value=True);self.policy=Mock(return_value=True)
        self.destination=Mock(return_value=True);self.now=time.time()
        self.ticket={}
        self.protect=Mock()
        self.authority=Authority(self.config,self.inventory,self.monitor,guard=self.guard,policy_current=self.policy,
                            ticket=lambda:self.ticket,destination=self.destination,protect=self.protect,
                            worker_factory=FixtureWorker,clock=lambda:self.now)
        self.addCleanup(self.authority.stop)

    def issue(self, **kw):
        cid=self.authority.status()["sources"][0]["connection"]
        self.ticket={"connection":cid,"job":"job1","operator":1,"destination":"archive","expires":self.now+300,**kw}
        return cid

    def acquire(self,cid):
        return self.authority.acquire(cid,"job1",1,"archive")

    def test_strict_root_config_and_ticket_shape(self):
        data={"purpose":"disposable-guest-qualification","peer_uid":10001,"peer_gid":10001,"worker_uid":10002,"worker_gid":10002,
              "destinations":[{"id":"archive","path":"/mnt/xel","source":"//nas/archive","operators":[1]}]}
        self.assertEqual(AuthorityConfig.parse(data).destinations[0].id,"archive")
        for change in ({"purpose":"production"},{"peer_uid":0},{"peer_gid":True},{"worker_uid":10001},{"worker_gid":10001},{"unknown":True}):
            with self.assertRaises(ValueError):AuthorityConfig.parse({**data,**change})
        for d in ("/dev/sda","/mnt/../etc","/mnt/xel/"):
            with self.assertRaises(ValueError):Destination.parse({**data["destinations"][0],"path":d})
        self.issue()
        for change in ({"expires":self.now},{"expires":self.now+901},{"expires":float("nan")},
                       {"connection":"/dev/sda"},{"operator":True},{"extra":1}):
            with self.assertRaises(ValueError):Ticket.parse({**self.ticket,**change},self.now)

    def test_writable_protection_attempt_once_and_no_restore_on_change(self):
        writable=record(eligible=False,read_only=False,reason="BLOCK_READ_ONLY_REQUIRED")
        self.inventory.scan.return_value=[writable]
        self.protect.side_effect=lambda *a:setattr(self.inventory.scan,"return_value",[record()])
        result=self.authority.status()
        self.assertEqual(result["protected"],1)
        self.assertEqual(self.protect.call_count,1)
        self.inventory.scan.return_value=[writable]
        self.assertEqual(self.authority.status()["protected"],0)
        self.assertEqual(self.protect.call_count,1)
        self.inventory.scan.return_value=[replace(writable,diskseq=13)]
        self.authority.status()
        self.assertEqual(self.protect.call_count,2)

    def test_never_protect_mounted_unapproved_or_unverified_guest(self):
        for reason in ("SOURCE_IN_USE","PORT_NOT_APPROVED"):
            self.inventory.scan.return_value=[record(read_only=False,eligible=False,reason=reason)]
            self.assertEqual(self.authority.status()["protected"],0)
        self.inventory.scan.return_value=[record(read_only=False,eligible=False,reason="BLOCK_READ_ONLY_REQUIRED")]
        self.guard.return_value=False
        self.assertEqual(self.authority.status()["state"],"blocked")
        self.protect.assert_not_called()

    def test_protection_failure_not_retried_on_same_attachment(self):
        self.inventory.scan.return_value=[record(read_only=False,eligible=False,reason="BLOCK_READ_ONLY_REQUIRED")]
        self.protect.side_effect=SourceDenied("Kernel refusal")
        for _ in range(3):self.assertEqual(self.authority.status()["protected"],0)
        self.assertEqual(self.protect.call_count,1)

    def test_all_independent_gates_and_exact_claim(self):
        cid=self.issue()
        for args in ((cid,"wrong",1,"archive"),(cid,"job1",2,"archive"),(cid,"job1",1,"other"),("/dev/sda","job1",1,"archive")):
            with self.assertRaises(SourceDenied):self.authority.acquire(*args)
        self.destination.return_value=False
        with self.assertRaises(SourceDenied):self.acquire(cid)
        self.destination.return_value=True
        self.ticket["operator"]=2
        with self.assertRaises(SourceDenied):self.authority.acquire(cid,"job1",2,"archive")
        self.ticket["operator"]=1
        self.ticket["expires"]=self.now-1
        with self.assertRaises(SourceDenied):self.acquire(cid)

    def test_exclusive_single_use_ticket_revoke_release(self):
        cid=self.issue()
        worker=self.acquire(cid)
        self.assertEqual(worker.credentials["worker_uid"],self.config.worker_uid)
        self.assertEqual(worker.read(1,4),b"xxxx")
        with self.assertRaises(SourceDenied):self.acquire(cid)
        self.ticket={}
        with self.assertRaises(SourceDenied):worker.read(1,4)
        self.authority.release(cid,worker)
        self.assertTrue(worker.released)
        self.assertEqual(self.authority.status()["busy"],0)

    def test_same_ticket_cannot_reopen_after_release(self):
        cid=self.issue()
        worker=self.acquire(cid)
        self.authority.release(cid,worker)
        with self.assertRaises(SourceDenied):self.acquire(cid)

    def test_event_generation_monitor_loss_and_policy_change(self):
        cid=self.issue();worker=self.acquire(cid)
        self.inventory.scan.return_value=[record(diskseq=13)]
        with self.assertRaises(SourceDenied):worker.read(0,1)
        self.authority.release(cid,worker)
        nextid=self.issue();self.assertNotEqual(cid,nextid)
        worker=self.acquire(nextid)
        self.monitor.changed.side_effect=SourceDenied("Event loss")
        with self.assertRaises(SourceDenied):worker.read(0,1)
        self.monitor.changed.side_effect=None
        self.assertEqual(self.authority.status()["state"],"blocked")
        self.authority.release(nextid,worker)

    def test_guest_authority_first_observation_invalidates_held_lease(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.inventory.sysfs=Path(temp.name)
        stable=record(path=temp.name+"/devices/disposable")
        self.inventory.scan.return_value=[stable]
        loop=frozenset({("/devices/virtual/block/loop27","disk")})
        for transient in ([],[replace(stable,diskseq=13)],
                          [replace(stable,read_only=False,eligible=False,reason="BLOCK_READ_ONLY_REQUIRED")]):
            with self.subTest(transient=transient):
                cid=self.issue()
                worker=self.acquire(cid)
                try:
                    self.monitor.changed.side_effect=[False,loop,loop,False]
                    self.inventory.scan.side_effect=[transient,[stable],[stable],[stable]]
                    self.authority.status()
                    self.monitor.changed.side_effect=None
                    self.inventory.scan.side_effect=None
                    with self.assertRaises(SourceDenied):
                        worker.read(1,4)
                    self.assertNotIn(cid,self.authority.current)
                    self.protect.assert_not_called()
                finally:
                    self.authority.release(cid,worker)

    def test_guest_authority_rescans_bounded_loop_burst_during_lease(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.inventory.sysfs=Path(temp.name)
        self.inventory.scan.return_value=[record(path=temp.name+"/devices/disposable")]
        cid=self.issue()
        worker=self.acquire(cid)
        loop=frozenset({("/devices/virtual/block/loop27","disk")})
        self.monitor.changed.side_effect=[False,loop,loop,False]
        self.authority.status()
        self.monitor.changed.side_effect=None
        self.assertIn(cid,self.authority.current)
        self.assertEqual(worker.read(1,4),b"xxxx")
        self.authority.release(cid,worker)

    def test_unrelated_block_removal_preserves_active_connection(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.inventory.sysfs=Path(tmp.name)
        a=record(path=str(self.inventory.sysfs/"devices/disposable/a"),serial_hint="duplicate")
        b=record(name="sdb",path=str(self.inventory.sysfs/"devices/disposable/b"),dev=(8,16),
                 diskseq=13,port="usb1/3",serial_hint="duplicate")
        self.inventory.scan.return_value=[a,b]
        cid=self.issue();worker=self.acquire(cid)
        old_b=next(c for c,r in self.authority.current.items() if r==b)
        self.inventory.scan.return_value=[a]
        self.monitor.changed.side_effect=[frozenset({("/devices/disposable/b","disk")}),False]
        self.authority.status()
        self.monitor.changed.side_effect=None
        self.assertNotIn(old_b,self.authority.current)
        self.assertEqual(self.authority.current.get(cid),a)
        self.assertEqual(worker.read(1,4),b"xxxx")
        self.authority.release(cid,worker)

    def test_ambiguous_event_with_visible_removal_revokes_other_connection(self):
        a=record(path="/sys/devices/disposable/a")
        b=record(name="sdb",path="/sys/devices/disposable/b",dev=(8,16),
                 diskseq=13,port="usb1/3")
        self.inventory.scan.return_value=[a,b]
        cid=self.issue();worker=self.acquire(cid)
        self.inventory.scan.return_value=[a]
        self.monitor.changed.side_effect=[True,False]
        self.authority.status()
        self.monitor.changed.side_effect=None
        with self.assertRaises(SourceDenied):worker.read(1,4)
        self.authority.release(cid,worker)

    def test_guard_and_destination_revocation_during_lease(self):
        cid=self.issue();worker=self.acquire(cid)
        self.destination.return_value=False
        with self.assertRaises(SourceDenied):worker.read(0,1)
        self.destination.return_value=True
        self.policy.return_value=False
        with self.assertRaises(SourceDenied):worker.read(0,1)
        self.authority.release(cid,worker)

    def test_journal_before_open_and_confirmed_release(self):
        from xel_importer.c_authority import AuthorityJournal
        with tempfile.TemporaryDirectory() as tmp:
            fd=os.open(tmp,os.O_RDONLY|os.O_DIRECTORY)
            try:
                AuthorityJournal.initialize(fd)
                with AuthorityJournal(fd) as journal:
                    self.authority.journal=journal
                    def factory(r,checks,**kw):
                        # Independent view: the marker exists on disk before
                        # the authority can possibly open a device.
                        saved=json.loads((Path(tmp)/"holders.json").read_text())
                        self.assertEqual(len(saved["holders"]),1)
                        return FixtureWorker(r,checks,**kw)
                    self.authority.worker_factory=factory
                    cid=self.issue();worker=self.acquire(cid)
                    with patch.object(worker,"close",return_value=None):
                        with self.assertRaises(SourceDenied):self.authority.release(cid,worker)
                    self.assertEqual(len(json.loads((Path(tmp)/"holders.json").read_text())["holders"]),1)
                    self.authority.release(cid,worker)
                    self.assertFalse(json.loads((Path(tmp)/"holders.json").read_text())["holders"])
                with AuthorityJournal(fd) as restarted:
                    self.assertFalse(restarted.restart_blocked)
            finally:os.close(fd)

    def test_uncertain_start_is_durable_and_restart_blocks_even_changed_device(self):
        from xel_importer.c_authority import AuthorityJournal
        with tempfile.TemporaryDirectory() as tmp:
            fd=os.open(tmp,os.O_RDONLY|os.O_DIRECTORY)
            try:
                AuthorityJournal.initialize(fd)
                with AuthorityJournal(fd) as journal:
                    self.authority.journal=journal
                    self.authority.worker_factory=Mock(side_effect=SourceDenied("Uncertain startup"))
                    cid=self.issue()
                    with self.assertRaises(SourceDenied):self.acquire(cid)
                    self.assertEqual(self.authority.status()["busy"],1)
                with AuthorityJournal(fd) as restarted:
                    next_authority=Authority(self.config,self.inventory,self.monitor,guard=self.guard,
                        policy_current=self.policy,ticket=lambda:self.ticket,destination=self.destination,
                        protect=self.protect,worker_factory=Mock(),journal=restarted)
                    self.inventory.scan.return_value=[record(path="/sys/devices/changed",dev=(8,16),
                        port="usb2/17",diskseq=99,eligible=False,read_only=False,reason="BLOCK_READ_ONLY_REQUIRED")]
                    self.assertEqual(next_authority.status()["state"],"blocked")
                    self.protect.assert_not_called()
                    with self.assertRaises(SourceDenied):next_authority.acquire(cid,"job1",1,"archive")
                    next_authority.worker_factory.assert_not_called()
            finally:os.close(fd)

    def test_missing_corrupt_or_concurrently_owned_journal_cannot_start(self):
        from xel_importer.c_authority import AuthorityJournal
        with tempfile.TemporaryDirectory() as tmp:
            fd=os.open(tmp,os.O_RDONLY|os.O_DIRECTORY)
            try:
                with self.assertRaises((OSError,SourceDenied)):AuthorityJournal(fd)
                AuthorityJournal.initialize(fd)
                with AuthorityJournal(fd):
                    with self.assertRaises((OSError,SourceDenied)):AuthorityJournal(fd)
                with self.assertRaises((OSError,SourceDenied)):AuthorityJournal.initialize(fd)
                path=Path(tmp)/"holders.json";path.write_text("corrupt")
                with self.assertRaises((ValueError,SourceDenied)):AuthorityJournal(fd)
                path.unlink()
                with self.assertRaises((OSError,SourceDenied)):AuthorityJournal.initialize(fd)
            finally:os.close(fd)

    def test_journal_write_failure_prevents_open(self):
        from xel_importer.c_authority import AuthorityJournal
        with tempfile.TemporaryDirectory() as tmp:
            fd=os.open(tmp,os.O_RDONLY|os.O_DIRECTORY)
            try:
                AuthorityJournal.initialize(fd)
                with AuthorityJournal(fd) as journal:
                    self.authority.journal=journal
                    self.authority.worker_factory=Mock()
                    cid=self.issue()
                    with patch("xel_importer.c_authority.os.fsync",side_effect=OSError("Simulated state failure")):
                        with self.assertRaises((OSError,SourceDenied)):self.acquire(cid)
                    self.assertEqual(self.authority.status()["state"],"blocked")
                    self.authority.worker_factory.assert_not_called()
            finally:os.close(fd)

    def test_interrupted_protection_also_retains_source_holder_marker(self):
        from xel_importer.c_authority import AuthorityJournal
        with tempfile.TemporaryDirectory() as tmp:
            fd=os.open(tmp,os.O_RDONLY|os.O_DIRECTORY)
            try:
                AuthorityJournal.initialize(fd)
                with AuthorityJournal(fd) as journal:
                    self.authority.journal=journal
                    writable=record(eligible=False,read_only=False,reason="BLOCK_READ_ONLY_REQUIRED")
                    self.inventory.scan.return_value=[writable]
                    def uncertain(*args):
                        self.assertEqual(len(json.loads((Path(tmp)/"holders.json").read_text())["holders"]),1)
                        raise SourceDenied("Protection open/close uncertain")
                    self.protect.side_effect=uncertain
                    self.assertEqual(self.authority.status()["busy"],1)
                    self.inventory.scan.return_value=[record()]
                    cid=self.issue()
                    with self.assertRaises(SourceDenied):self.acquire(cid)
                with AuthorityJournal(fd) as restarted:self.assertTrue(restarted.restart_blocked)
            finally:os.close(fd)

    def test_worker_bounded_reply_and_revocation_during_partial_read(self):
        from xel_importer.protected_worker import ProtectedWorker, MAX_READ
        import time
        worker=object.__new__(ProtectedWorker)
        worker._active=Mock(return_value=True)
        worker.channel=Mock()
        payload=b'x'*MAX_READ
        worker.channel.recv.side_effect=lambda n:payload[:n]
        with patch('xel_importer.protected_worker.selectors.DefaultSelector') as selector:
            selector.return_value.__enter__.return_value.select.return_value=[True]
            self.assertEqual(worker._receive(MAX_READ,time.monotonic()+2),payload)
            worker.channel.recv.assert_called_once_with(MAX_READ)
            worker._active.side_effect=[True,False]
            worker.channel.recv.side_effect=[b'a',b'b']
            with self.assertRaises(SourceDenied):worker._receive(2,time.monotonic()+2)
            with self.assertRaises(SourceDenied):worker._receive(MAX_READ+1,time.monotonic()+2)

    def test_worker_one_bounded_frame_and_partial_header_denial(self):
        from xel_importer.protected_worker import ProtectedWorker, REPLY
        import threading
        worker=object.__new__(ProtectedWorker)
        worker.lock=threading.RLock()
        worker.record=Mock(size=99)
        worker.channel=Mock()
        worker.timeout=1
        worker.close=Mock()
        worker._active=Mock(return_value=True)
        with patch('xel_importer.protected_worker.selectors.DefaultSelector') as selector:
            selector.return_value.__enter__.return_value.select.return_value=[True]
            frame=REPLY.pack(6)+b'sample'
            worker.channel.recv.side_effect=[frame]
            self.assertEqual(worker.read(1,6),b'sample')
            worker.channel.recv.assert_called_once_with(len(frame))
            worker.channel.recv.side_effect=[frame[:1],frame[1:]]
            self.assertEqual(worker.read(1,6),b'sample')
            worker.channel.recv.side_effect=[REPLY.pack(0)]
            self.assertEqual(worker.read(0,0),b'')
            for invalid in ([REPLY.pack(77)],[frame[:3],b''],[REPLY.pack(5)+b'sample']):
                worker.channel.recv.side_effect=invalid
                with self.assertRaises(SourceDenied):worker.read(1,6)
            for checks in ([True,True,False],[True,True,True,False]):
                worker.channel.recv.side_effect=[frame[:3],frame[3:]]
                worker._active.side_effect=checks
                with self.assertRaises(SourceDenied):worker.read(1,6)
            self.assertEqual(worker.close.call_count,5)

    def test_worker_denies_full_reply_after_deadline_or_slow_final_check(self):
        from xel_importer.protected_worker import ProtectedWorker, MAX_READ, REPLY
        import threading
        for slow in ('select','receive','final'):
            with self.subTest(slow=slow),patch('xel_importer.protected_worker.time.monotonic') as clock, \
                    patch('xel_importer.protected_worker.selectors.DefaultSelector') as selector:
                worker=object.__new__(ProtectedWorker)
                worker.channel=Mock()
                worker.lock=threading.RLock()
                worker.record=Mock(size=MAX_READ)
                worker.timeout=.05
                worker.close=Mock()
                clock.return_value=0
                def active():
                    if slow=='final' and worker.channel.recv.call_count==2:clock.return_value=.08
                    return True
                worker._active=active
                def ready(timeout):
                    if slow=='select' and worker.channel.recv.call_count:clock.return_value=.08
                    return [True]
                selector.return_value.__enter__.return_value.select.side_effect=ready
                def receive(size):
                    # Force a split response so the second wait, receive
                    # and final check are exercised with valid framing.
                    if worker.channel.recv.call_count==1:return REPLY.pack(MAX_READ)
                    if slow=='receive':clock.return_value=.08
                    return b'x'*size
                worker.channel.recv.side_effect=receive
                with self.assertRaises(SourceDenied):worker.read(0,MAX_READ)
                worker.close.assert_called_once()

    def test_stop_or_exit_during_independent_check_denies_reply(self):
        from xel_importer.protected_worker import ProtectedWorker
        from xel_importer.c_source import LeaseChecks
        import threading
        for reason in ('exit','stop'):
            worker=object.__new__(ProtectedWorker)
            worker.record=record()
            worker.stop=threading.Event()
            worker.process=Mock()
            worker.process.poll.return_value=None
            def permitted(_):
                if reason=='exit':worker.process.poll.return_value=0
                else:worker.stop.set()
                return LeaseChecks(True,True,True,True,True)
            worker.authorized=permitted
            self.assertFalse(worker._active())

    def test_worker_start_exception_reaps_created_child(self):
        from xel_importer.protected_worker import ProtectedWorker
        from xel_importer.c_source import LeaseChecks
        process=Mock();process.poll.return_value=None;process.pid=123;process.wait.return_value=0
        parent=Mock();parent.settimeout.side_effect=OSError("Simulated channel setup failure")
        child=Mock();child.fileno.return_value=9
        with patch("xel_importer.protected_worker.verify_fd"),\
             patch("xel_importer.protected_worker.socket.socketpair",return_value=(parent,child)),\
             patch("xel_importer.protected_worker.subprocess.Popen",return_value=process),\
             patch("xel_importer.protected_worker.os.killpg"):
            with self.assertRaises((OSError,SourceDenied)):
                ProtectedWorker(4,record(),lambda r:LeaseChecks(True,True,True,True,True))
        process.wait.assert_called_once_with(timeout=5)

    def test_socket_peer_status_bounded_read_and_disconnect(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"s"
            try:server=Server(path,self.authority)
            except PermissionError:
                if os.environ.get("CI") or os.environ.get("XEL_REQUIRE_SOCKET_TEST"):
                    raise
                self.skipTest("Executor disallows AF_UNIX sockets; required in CI and bundled runtime")
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                status=probe(path,expected_uid=os.getuid())
                self.assertEqual(status["protected"],1);self.assertFalse(status["qualified"])
                self.assertNotIn("sources",status)
                self.assertEqual(probe(path,expected_uid=os.getuid()+1)["state"],"unavailable")
                if os.getuid()==0:return # root may inspect status but cannot acquire
                cid=self.issue()
                grant=Mock(return_value=True)
                reader=QualificationReader(record(),"job1",1,"archive",grant,path=path,expected_uid=os.getuid())
                self.assertEqual(reader.read(3,3),b"xxx")
                grant.return_value=False
                with self.assertRaises(SourceDenied):reader.read(0,1)
                for _ in range(50):
                    if not self.authority.leases:break
                    time.sleep(.02)
                self.assertFalse(self.authority.leases)
                cid=self.issue(job="job2")
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
                    conn.connect(str(path))
                    with conn.makefile("rwb") as stream:
                        def call(row):
                            stream.write(json.dumps(row).encode()+b"\n");stream.flush()
                            return json.loads(stream.readline())
                        self.assertTrue(call({"op":"acquire","connection":cid,"job":"job2","operator":1,"destination":"archive"})["ok"])
                        self.assertEqual(base64.b64decode(call({"op":"read","offset":0,"length":4})["data"]),b"xxxx")
                        self.assertFalse(call({"op":"read","offset":0,"length":1048577})["ok"])
                for _ in range(50):
                    if not self.authority.leases:break
                    time.sleep(.02)
                self.assertFalse(self.authority.leases)
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
                    conn.connect(str(path));conn.sendall(b'{"op":"open","path":"/dev/sda"}\n')
                    self.assertIn(b'"ok":false',conn.recv(1024))
            finally:
                server.shutdown();server.server_close();thread.join(2)

    def test_actual_regular_file_rejected_before_kernel_operation(self):
        r=record(eligible=False,read_only=False,reason="BLOCK_READ_ONLY_REQUIRED")
        self.inventory.scan.return_value=[r]
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/r.name;path.write_bytes(b"fixture")
            with patch("xel_importer.c_authority._unmounted_everywhere",return_value=True),patch("xel_importer.c_authority.protect_fd") as protect:
                with self.assertRaises(SourceDenied):protect_record(r,self.inventory,Path(tmp))
                protect.assert_not_called()
            self.assertEqual(path.read_bytes(),b"fixture")

    def test_one_way_kernel_flag_and_generation_checked(self):
        with patch("xel_importer.c_source.verify_identity") as identity,patch("xel_importer.c_source.verify_fd") as verify,\
             patch("xel_importer.c_source._ioctl_number",return_value=0),patch("xel_importer.c_source.fcntl.ioctl") as ioctl:
            protect_fd(4,record())
            identity.assert_called_once();verify.assert_called_once()
            self.assertEqual(ioctl.call_args.args[1],BLKROSET)
            self.assertEqual(list(ioctl.call_args.args[2]),[1])


if __name__=="__main__":unittest.main()
