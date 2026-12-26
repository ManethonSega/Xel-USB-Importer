"""Supervisor protocol tests with controlled child, not actual TSK evidence."""
import os
import hashlib
import selectors
import socket
import struct
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xel_importer.native_reader import PersistentReadSession, ReadChannel, Slice, seal_image, _run, ImageReader
from xel_importer.native_reader import NativeEntry, NativeVolume
from xel_importer.devices import SourceDenied
from xel_importer.verified_image import VerifiedImage
from xel_importer.native_process import NativeReleaseUnconfirmed
from xel_importer.reviewed_import import ReviewedImportAdapter
from xel_importer.c_source import BlockIdentity
from xel_importer.db import Database
from xel_importer.auth import password_hash

CHILD="""#!/usr/bin/python3
import os,struct,sys,time
while True:
    data=sys.stdin.buffer.read(32)
    if not data:break
    token,inode,offset,n=struct.unpack('=QQQQ',data)
    if inode==90:token^=1
    if inode==91:time.sleep(2)
    if inode==92:sys.exit(2)
    if inode==93:n+=1
    if inode in (95,96,97):
        broker=int(sys.argv[1])
        request=struct.pack('=QQ',512 if inode==96 else 0,512)
        if inode==97:
            os.write(broker,request[:8]);os.close(broker);time.sleep(2)
        os.write(broker,request[:7]);os.write(broker,request[7:])
        result=b''
        while len(result)<512:
            result+=os.read(broker,512-len(result))
        sys.stdout.buffer.write(struct.pack('=QQQQQ',token,inode,offset,n,n)+result[:n]);sys.stdout.buffer.flush()
        continue
    sys.stdout.buffer.write(struct.pack('=QQQQQ',token,inode,offset,n,n)+b'x'*n)
    sys.stdout.buffer.flush()
    if inode==94:
        time.sleep(.05)
        sys.stdout.buffer.write(b"unexpected");sys.stdout.buffer.flush()
"""

class PersistentReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        tool=Path(self.temp.name)/"child";tool.write_text(CHILD);tool.chmod(0o700)
        self.fd=seal_image(b"\0"*4096);self.addCleanup(os.close,self.fd)
        self.tool=patch("xel_importer.native_reader.checked_tool",return_value=str(tool));self.tool.start();self.addCleanup(self.tool.stop)
        self.allowed=True
        self.reader=PersistentReadSession(self.fd,Slice(0,4096),lambda:self.allowed)
        self.addCleanup(self.reader.close);self.reader.start()

    def test_parser_exit_during_final_authorization_cannot_deliver(self):
        import time
        def approve():
            self.reader.process.stdin.close()
            self.reader.process.wait(timeout=3)
            return True
        self.reader.authorized=approve
        with self.assertRaises(SourceDenied):
            self.reader._check(time.monotonic()+5,verify=True)
        self.reader.close(abort=True)

    def test_multiple_reads_one_process(self):
        pid=self.reader.process.pid
        for offset in (0,10,20):
            self.assertEqual(self.reader.read(5,offset,10,10),b"x"*10)
            self.assertEqual(self.reader.process.pid,pid)
        self.assertEqual(self.reader.count,3)
        self.reader.close()
        self.assertIsNone(self.reader.process)

    def test_revocation_reaps(self):
        self.reader.read(5,0,1,1)
        self.allowed=False
        with self.assertRaises(SourceDenied):self.reader.read(5,1,1,1)
        self.assertIsNone(self.reader.process)
        self.assertTrue(self.reader.closed)

    def test_stale_token_rejected(self):
        with self.assertRaises(SourceDenied):self.reader.read(90,0,1,1)
        self.assertIsNone(self.reader.process)

    def test_timeout_reaps(self):
        with self.assertRaises(SourceDenied):self.reader.read(91,0,1,1,timeout=.1)
        self.assertIsNone(self.reader.process)

    def test_truncation_reaps(self):
        with self.assertRaises(SourceDenied):self.reader.read(92,0,1,1)
        self.assertIsNone(self.reader.process)

    def test_wrong_count_reaps(self):
        with self.assertRaises(SourceDenied):self.reader.read(93,0,1,1)
        self.assertIsNone(self.reader.process)

    def test_delayed_unsolicited_output_detected_at_close(self):
        try:self.assertEqual(self.reader.read(94,0,1,1),b"x")
        except SourceDenied:pass # May reject before close on a slow scheduling turn.
        else:
            with self.assertRaises(SourceDenied):self.reader.close()
        self.assertIsNone(self.reader.process)

    def test_preplayed_response_rejected(self):
        self.reader.close()
        tool=Path(self.temp.name)/"child"
        tool.write_text("#!/usr/bin/python3\nimport struct,sys,time\nsys.stdout.buffer.write(struct.pack('=QQQQQ',1,5,0,1,1)+b'x');sys.stdout.buffer.flush();time.sleep(2)\n")
        self.reader=PersistentReadSession(self.fd,Slice(0,4096),lambda:self.allowed)
        self.addCleanup(self.reader.close);self.reader.start()
        with self.assertRaises(SourceDenied):self.reader.read(5,0,1,1)
        self.assertIsNone(self.reader.process)

    def broker_session(self):
        self.reader.close()
        path=Path(self.temp.name)/"saved.img";data=b"a"*512+b"b"*512;path.write_bytes(data)
        fd=os.open(path,os.O_RDONLY);self.addCleanup(os.close,fd)
        src=VerifiedImage(fd,len(data),hashlib.sha256(data).digest(),lambda:self.allowed)
        self.reader=PersistentReadSession(src,Slice(0,512),lambda:self.allowed)
        self.addCleanup(self.reader.close);self.reader.start()

    def test_broker_rechecks_before_immediate_nonblocking_send(self):
        self.broker_session()
        original=self.reader.channel.source.read
        def withdraw(*args):
            data=original(*args)
            self.allowed=False
            return data
        calls=[]
        send=self.reader.channel.ready
        def observe(selector,events,reserve):
            if events&selectors.EVENT_WRITE:calls.append('write')
            return send(selector,events,reserve)
        with patch.object(self.reader.channel.source,'read',side_effect=withdraw), \
                patch.object(self.reader.channel,'ready',side_effect=observe):
            with self.assertRaises(SourceDenied):self.reader.read(95,0,10,10)
        self.assertEqual(calls,[])
        self.assertIsNone(self.reader.process)

    def test_ready_broker_reply_avoids_extra_selector_turn(self):
        self.broker_session()
        received=[]
        select=selectors.DefaultSelector.select
        def turns(selector,timeout=None):
            events=select(selector,timeout)
            received.extend(events)
            return events
        with patch.object(selectors.DefaultSelector,'select',turns):
            self.assertEqual(self.reader.read(95,0,10,10),b'a'*10)
        self.assertFalse(any(key.data=='broker' and mask&selectors.EVENT_WRITE for key,mask in received))

    def test_actual_verified_socket_broker_split_request(self):
        self.broker_session()
        self.assertEqual(self.reader.read(95,0,10,10),b"a"*10)
        self.reader.close()

    def test_actual_socket_outside_slice_denied(self):
        self.broker_session()
        with self.assertRaises(SourceDenied):self.reader.read(96,0,10,10)
        self.assertIsNone(self.reader.process)

    def test_actual_socket_truncated_frame_denied(self):
        self.broker_session()
        with self.assertRaises(SourceDenied):self.reader.read(97,0,10,10)
        self.assertIsNone(self.reader.process)

    def _one_shot_broker_source(self, requests):
        self.reader.close()
        path=Path(self.temp.name)/f"one-shot-{requests}.img"
        data=b"a"*512
        path.write_bytes(data)
        fd=os.open(path,os.O_RDONLY);self.addCleanup(os.close,fd)
        source=VerifiedImage(fd,len(data),hashlib.sha256(data).digest(),lambda:self.allowed)
        tool=Path(self.temp.name)/"child"
        tool.write_text("#!/usr/bin/python3\nimport os,struct,sys\n"
                        "for _ in range(%d):\n"
                        "    broker=int(sys.argv[1])\n"
                        "    os.write(broker,struct.pack('=QQ',0,512))\n"
                        "    data=b''\n"
                        "    while len(data)<512:\n"
                        "        chunk=os.read(broker,512-len(data))\n"
                        "        if not chunk:sys.exit(2)\n"
                        "        data+=chunk\n" % requests)
        return source

    def test_one_shot_cumulative_byte_budget_denies_before_source_read(self):
        source=self._one_shot_broker_source(3)
        with patch('xel_importer.native_reader.BROKER_FRAME_LIMITS',(1024,10),create=True), \
                patch.object(source,'read',wraps=source.read) as read:
            with self.assertRaisesRegex(SourceDenied,'broker budget'):
                _run(source,Slice(0,512),['read',5,0,1],lambda:True,0)
            self.assertEqual(read.call_count,2)

    def test_one_shot_cumulative_call_budget_denies_before_source_read(self):
        source=self._one_shot_broker_source(3)
        with patch('xel_importer.native_reader.BROKER_FRAME_LIMITS',(4096,2),create=True), \
                patch.object(source,'read',wraps=source.read) as read:
            with self.assertRaisesRegex(SourceDenied,'broker budget'):
                _run(source,Slice(0,512),['read',5,0,1],lambda:True,0)
            self.assertEqual(read.call_count,2)

    def test_one_shot_inventory_has_separate_bounded_budget(self):
        source=self._one_shot_broker_source(3)
        with patch('xel_importer.native_reader.BROKER_FRAME_LIMITS',(512,1),create=True), \
                patch('xel_importer.native_reader.BROKER_LIST_LIMITS',(1536,3),create=True):
            self.assertEqual(_run(source,Slice(0,512),['list'],lambda:True,0),b'')
        source=self._one_shot_broker_source(4)
        with patch('xel_importer.native_reader.BROKER_LIST_LIMITS',(1536,3),create=True), \
                patch.object(source,'read',wraps=source.read) as read:
            with self.assertRaisesRegex(SourceDenied,'broker budget'):
                _run(source,Slice(0,512),['list'],lambda:True,0)
            self.assertEqual(read.call_count,3)

    def test_persistent_session_cumulative_budget_denies_third_frame(self):
        # Exhaust each lifetime counter independently while the other has room.
        for limits in ((1024,10),(4096,2)):
            with self.subTest(limits=limits), \
                    patch('xel_importer.native_reader.BROKER_FRAME_LIMITS',(512,1),create=True), \
                    patch('xel_importer.native_reader.BROKER_SESSION_LIMITS',limits,create=True):
                self.broker_session()
                with patch.object(self.reader.source,'read',wraps=self.reader.source.read) as read:
                    self.assertEqual(self.reader.read(95,0,10,10),b'a'*10)
                    self.assertEqual(self.reader.read(95,10,10,10),b'a'*10)
                    with self.assertRaisesRegex(SourceDenied,'budget'):
                        self.reader.read(95,20,10,10)
                    self.assertEqual(read.call_count,2)
                    self.assertIsNone(self.reader.process)

    def test_one_shot_failed_reap_is_not_a_context_manager_wait(self):
        class Unreapable:
            pid=12345
            def poll(self):return None
            def wait(self,timeout):raise subprocess.TimeoutExpired("fake",timeout)
            def __enter__(self):raise AssertionError("Unbounded context-manager exit path")
        left,right=os.pipe();p=Unreapable();p.stdout=os.fdopen(left,"rb")
        with p.stdout,patch("xel_importer.native_reader.subprocess.Popen",return_value=p),patch("xel_importer.native_reader.telemetry.attach"),patch("xel_importer.native_reader.os.killpg"):
            try:
                with self.assertRaises(NativeReleaseUnconfirmed):_run(self.fd,Slice(0,4096),["read",5,0,1],lambda:True,1,timeout=0)
            finally:os.close(right)

    def test_unconfirmed_one_shot_release_is_latched(self):
        reader=ImageReader(b"\0"*4096,persistent=True)
        with patch("xel_importer.native_reader._run",side_effect=NativeReleaseUnconfirmed("unreaped")):
            with self.assertRaises(NativeReleaseUnconfirmed):reader.inventory()
        with self.assertRaises(NativeReleaseUnconfirmed):reader.close()
        self.assertIsNone(reader.fd)

    def test_failed_preflight_reap_quarantines_exact_reviewed_source(self):
        base=Path(self.temp.name);root=base/"destination";root.mkdir();st=root.stat()
        db=Database(base/"state")
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'fixture',?)",(password_hash("test-only-password"),))
            c.execute("INSERT INTO roots VALUES('root','Lab',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
        record=BlockIdentity("sda","/sys/devices/disposable",(8,0),12,4096,512,"usb1/2","Fixture","test",(),True,True,"LAB")
        cid="a"*32
        adapter=ReviewedImportAdapter(db,record,cid,1,"root",(),"output","b"*32,"c"*32,socket_path=base/"unused",authority_uid=1000,source_current=lambda r:r==record)
        with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
        self.assertTrue(adapter._local())
        with patch.object(adapter,"_open",return_value=ImageReader(b"\0"*4096,persistent=True)),patch("xel_importer.native_reader._run",side_effect=NativeReleaseUnconfirmed("unreaped")):
            with self.assertRaises(NativeReleaseUnconfirmed):adapter.inspect(cid,1)
        with db.connect() as c:
            self.assertEqual(c.execute("SELECT device_id FROM source_quarantine").fetchone()[0],adapter.connection.device)
            self.assertEqual([r[0] for r in c.execute("SELECT kind FROM source_events WHERE kind LIKE 'reviewed-preflight-%'")],["reviewed-preflight-start"])
        self.assertFalse(adapter._local())

    def test_unconfirmed_authority_close_is_distinct(self):
        from xel_importer.native_reader import AuthorityStream
        from unittest.mock import Mock
        stream=object.__new__(AuthorityStream)
        stream.reader=Mock()
        stream.reader.close.return_value=False
        with self.assertRaises(NativeReleaseUnconfirmed):stream.close()

    def test_acquire_response_lost_requires_release_acknowledgment(self):
        from xel_importer.c_client import QualificationReader,AuthorityReleaseUnconfirmed
        from xel_importer.c_authority import record_token
        from unittest.mock import Mock
        record=BlockIdentity("sda","/sys/disposable",(8,0),12,4096,512,"usb1/2","Fixture","test",(),True,True,"LAB")
        status={"state":"disposable-qualification","qualified":False,
                "sources":[{"observation":record_token(record),"read_only":True,"connection":"fixture"}]}
        for acknowledged in (False,True):
            sock=Mock();sock.getsockopt.return_value=struct.pack("3i",1,1000,1000)
            release={"released":True} if acknowledged else {"released":False}
            with patch("xel_importer.c_client.socket.socket",return_value=sock),patch.object(QualificationReader,"_request",side_effect=[status,SourceDenied("Lost acquire response"),release]):
                with self.assertRaises(SourceDenied if acknowledged else AuthorityReleaseUnconfirmed) as raised:
                    QualificationReader(record,"test-job",1,"root",lambda r:True,expected_uid=1000)
                self.assertEqual(isinstance(raised.exception,AuthorityReleaseUnconfirmed),not acknowledged)
                sock.close.assert_called_once()

    def test_interrupted_preflight_restart_quarantines_only_unreleased_source(self):
        base=Path(self.temp.name);root=base/"restart-output";root.mkdir();st=root.stat()
        db=Database(base/"restart-state")
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'fixture',?)",(password_hash("test-only-password"),))
            c.execute("INSERT INTO roots VALUES('root','Lab',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
        adapters=[]
        for n in range(2):
            record=BlockIdentity("sda","/sys/disposable/"+str(n),(8,n),12,4096,512,"usb1/2","Fixture","test",(),True,True,"LAB")
            cid=str(n)*32
            adapter=ReviewedImportAdapter(db,record,cid,1,"root",(),"output","preflight-"+str(n),"import-"+str(n),socket_path=base/"unused",authority_uid=1000,source_current=lambda r:True)
            adapters.append(adapter)
            with db.connect() as c:
                c.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
                c.execute("INSERT INTO source_events(connection_id,user_id,kind,detail,created) VALUES(?,1,'reviewed-preflight-start',?,0)",(cid,adapter.preflight_job))
                if n:c.execute("INSERT INTO source_events(connection_id,user_id,kind,detail,created) VALUES(?,1,'reviewed-preflight-released',?,1)",(cid,adapter.preflight_job))
        from xel_importer.jobs import source_release_unconfirmed
        with db.connect() as c:
            self.assertTrue(source_release_unconfirmed(c,adapters[0].connection.device))
            self.assertFalse(source_release_unconfirmed(c,adapters[1].connection.device))
        db.recover()
        with db.connect() as c:
            self.assertEqual([r[0] for r in c.execute("SELECT device_id FROM source_quarantine")],[adapters[0].connection.device])

    def test_broker_budget_denies_before_source_read(self):
        class Source:
            def read(self,*args):raise AssertionError("Denied broker read executed")
        left,right=socket.socketpair()
        with left,right,selectors.DefaultSelector() as sel:
            channel=ReadChannel(left,Source(),Slice(0,4096));sel.register(left,selectors.EVENT_READ)
            right.sendall(struct.pack("=QQ",0,512))
            def deny(n):raise SourceDenied("budget")
            with self.assertRaises(SourceDenied):channel.ready(sel,selectors.EVENT_READ,deny)

class AuthorityDispatchTests(unittest.TestCase):
    def setUp(self):
        from xel_importer.native_reader import AuthorityStream
        from unittest.mock import Mock
        self.source=object.__new__(AuthorityStream)
        self.source.reader=Mock();self.source.reader.close.return_value=True
        self.source.size=4*1024*1024
        self.reader=object.__new__(ImageReader)
        self.reader.fd=self.source;self.reader.authorized=lambda:True
        self.reader.persistent=True;self.reader.session=None;self.reader.stream_failed=False
        self.reader.native_release_unconfirmed=False;self.reader.deleted={}
        self.slice=Slice(0,self.source.size)
        self.reader.volumes=(NativeVolume('v','v','ext4',(
            NativeEntry(('small',),'file',7,None,None,5),
            NativeEntry(('exact',),'file',1048576,None,None,6),
            NativeEntry(('large',),'file',2097152,None,None,7)),self.slice,self.source.size),)
        self.addCleanup(self.reader.close)

    def test_authority_rotation_preserves_successful_frames_and_reaps_old_parser(self):
        self.reader.volumes=(NativeVolume('v','v','ext4',(
            NativeEntry(('small',),'file',30,None,None,95),),self.slice,self.source.size),)
        self.source.reader.read.return_value=b'a'*512
        with tempfile.TemporaryDirectory() as work:
            tool=Path(work)/'child';tool.write_text(CHILD);tool.chmod(0o700)
            with patch('xel_importer.native_reader.checked_tool',return_value=str(tool)), \
                    patch('xel_importer.native_reader.BROKER_FRAME_LIMITS',(512,1),create=True), \
                    patch('xel_importer.native_reader.BROKER_SESSION_LIMITS',(1024,2),create=True):
                self.assertEqual(self.reader.read('v',('small',),0,10),b'a'*10)
                first=self.reader.session
                self.assertEqual(self.reader.read('v',('small',),10,10),b'a'*10)
                self.assertIs(self.reader.session,first)
                self.assertEqual(self.reader.read('v',('small',),20,10),b'a'*10)
                self.assertIsNot(self.reader.session,first)
                self.assertIsNone(first.process)
                self.assertEqual(self.source.reader.read.call_count,3)
                self.reader.close()

    def test_small_authority_payloads_reuse_stream_across_fresh_one_shot_eof(self):
        with patch('xel_importer.native_reader._run',side_effect=[b'',b'']) as run,patch('xel_importer.native_reader.PersistentReadSession') as persistent:
            stream=persistent.return_value;stream.slice=self.slice;stream.count=0;stream.BUDGET=64;stream.needs_rotation.return_value=False
            stream.read.side_effect=[b'payload',b'x'*1048576]
            self.assertEqual(self.reader.read('v',('small',),0,1048576),b'payload')
            self.assertEqual(self.reader.read('v',('small',),7,1),b'')
            self.assertEqual(len(self.reader.read('v',('exact',),0,1048576)),1048576)
            self.assertEqual(self.reader.read('v',('exact',),1048576,1),b'')
            persistent.assert_called_once_with(self.source,self.slice,self.reader.authorized)
            stream.start.assert_called_once()
            stream.close.assert_not_called()
            self.assertEqual(stream.read.call_count,2)
            self.assertEqual([x.args[2] for x in run.call_args_list],
                             [['eof-ext4',5,7,1],['eof-ext4',6,1048576,1]])

    def test_multichunk_authority_reuses_stream_and_fresh_eof(self):
        with patch('xel_importer.native_reader._run',return_value=b'') as run,patch('xel_importer.native_reader.PersistentReadSession') as persistent:
            stream=persistent.return_value;stream.slice=self.slice;stream.count=1;stream.BUDGET=64;stream.needs_rotation.return_value=False
            stream.read.return_value=b'x'*1048576
            for offset in (0,1048576):
                self.assertEqual(len(self.reader.read('v',('large',),offset,1048576)),1048576)
            self.assertEqual(self.reader.read('v',('large',),2097152,1),b'')
            persistent.assert_called_once_with(self.source,self.slice,self.reader.authorized)
            stream.start.assert_called_once();stream.close.assert_not_called();self.assertEqual(stream.read.call_count,2)
            run.assert_called_once_with(self.source,self.slice,['eof-ext4',7,2097152,1],self.reader.authorized,0)
            self.reader.close();stream.close.assert_called_once()

    def test_empty_file_on_another_partition_closes_previous_stream_before_eof(self):
        from dataclasses import replace

        first, = self.reader.volumes
        first_slice = Slice(0, self.source.size // 2)
        second_slice = Slice(first_slice.length, first_slice.length)
        self.reader.volumes = (replace(first, slice=first_slice, size=first_slice.length),
                               NativeVolume('v2', 'v2', 'ext4', (
                                   NativeEntry(('empty',), 'file', 0, None, None, 5),
                               ), second_slice, second_slice.length))
        with patch('xel_importer.native_reader.PersistentReadSession') as persistent:
            stream = persistent.return_value
            stream.slice = first_slice
            stream.read.return_value = b'payload'
            self.assertEqual(self.reader.read('v', ('small',), 0, 7), b'payload')

            def eof(*args):
                stream.close.assert_called_once()
                self.assertIsNone(self.reader.session)
                return b''

            with patch('xel_importer.native_reader._run', side_effect=eof) as run:
                self.assertEqual(self.reader.read('v2', ('empty',), 0, 1), b'')
            run.assert_called_once_with(self.source, second_slice, ['eof-ext4', 5, 0, 1],
                                        self.reader.authorized, 0)

    def test_stream_close_failure_prevents_release_and_retry(self):
        with patch('xel_importer.native_reader._run') as run,patch('xel_importer.native_reader.PersistentReadSession') as persistent:
            stream=persistent.return_value;stream.slice=self.slice;stream.count=1;stream.BUDGET=64;stream.needs_rotation.return_value=False
            stream.read.return_value=b'x'*1048576
            self.reader.read('v',('large',),0,1048576)
            stream.close.side_effect=SourceDenied('unconfirmed child closure')
            with self.assertRaises(SourceDenied):self.reader.close()
            with self.assertRaises(SourceDenied):self.reader.read('v',('large',),1048576,1048576)
            self.assertTrue(self.reader.stream_failed);run.assert_not_called()
            stream.close.side_effect=None # Controlled fake only; allow cleanup.

    def test_single_chunk_fresh_eof_growth_denied_without_retry(self):
        with patch('xel_importer.native_reader._run',return_value=b'x') as run,patch('xel_importer.native_reader.PersistentReadSession') as persistent:
            stream=persistent.return_value;stream.slice=self.slice;stream.count=0;stream.BUDGET=64;stream.needs_rotation.return_value=False
            stream.read.return_value=b'payload'
            self.reader.read('v',('small',),0,1048576)
            with self.assertRaises(SourceDenied):self.reader.read('v',('small',),7,1)
            with self.assertRaises(SourceDenied):self.reader.read('v',('small',),0,1048576)
            self.assertEqual(run.call_count,1)
            self.assertIsNone(self.reader.session)
            stream.close.assert_called_once()

    def test_unreaped_payload_parser_during_eof_failure_latches_release_uncertainty(self):
        from unittest.mock import Mock

        stream = PersistentReadSession(self.source, self.slice, self.reader.authorized)
        stream.closed = True  # Abort already started; only the bounded reap remains.
        child = Mock(pid=12345)
        child.poll.return_value = None
        child.wait.side_effect = subprocess.TimeoutExpired('fixture child', 5)
        self.addCleanup(setattr, child.poll, 'return_value', -9)
        self.addCleanup(setattr, self.reader, 'native_release_unconfirmed', False)
        stream.process = child
        self.reader.session = stream
        with patch('xel_importer.native_reader.os.killpg'), patch(
                'xel_importer.native_reader._run', side_effect=SourceDenied('fresh EOF denied')) as run:
            with self.assertRaises(NativeReleaseUnconfirmed):
                self.reader.read('v', ('small',), 7, 1)
            with self.assertRaises(SourceDenied):
                self.reader.read('v', ('small',), 0, 7)
            run.assert_called_once()
            self.assertIs(self.reader.session, stream)
            self.source.reader.close.assert_not_called()

        # A later cleanup can close the authority, but cannot rewrite the
        # earlier unconfirmed release as successful.
        child.poll.return_value = -9
        with self.assertRaises(NativeReleaseUnconfirmed):
            self.reader.close()
        self.source.reader.close.assert_called_once()
        self.assertIsNone(self.reader.session)
        self.assertIsNone(self.reader.fd)


class PauseReleaseTests(unittest.TestCase):
    """Drive the real reader and lease close path at both pause boundaries."""

    def make_reader(self, grants, replies):
        from threading import RLock
        from unittest.mock import Mock
        from xel_importer.c_client import QualificationReader
        reader = object.__new__(QualificationReader)
        reader.lock = RLock()
        reader.record = Mock(size=512)
        reader._release_only = False
        reader.sock = Mock()
        reader.stream = stream = Mock()
        stream.readline.side_effect = replies
        reader.authorized = Mock(side_effect=grants)
        reader.released = False
        return reader, stream

    def test_pause_requires_explicit_release_before_renewal(self):
        from types import SimpleNamespace
        from xel_importer.reviewed_imaging import ReviewedImageAdapter
        from xel_importer.reviewed_native_acquisition import CaptureLease, ReleaseUnconfirmed
        for after in (False, True):
            for reply in (b'{"ok":true,"released":true}\n', b'{"ok":true,"released":false}\n',
                          b'', OSError("lost release"), b'{"ok":true}\n'):
                with self.subTest(after=after, reply=reply):
                    confirmed = reply == b'{"ok":true,"released":true}\n'
                    reader, stream = self.make_reader(
                        ([True] if after else []) + [RuntimeError("paused")],
                        ([b'{"ok":true}\n'] if after else []) + [reply])
                    lease = object.__new__(CaptureLease)
                    lease.fd, lease.control, lease.tainted = None, reader, False
                    adapter = object.__new__(ReviewedImageAdapter)
                    adapter.connection = SimpleNamespace(id="source")
                    adapter.attempt = SimpleNamespace(receipt="attempt")
                    adapter.lease, adapter.quarantined = lease, False
                    with self.assertRaises(SourceDenied):
                        reader.check()
                    reader.authorized.side_effect = None
                    reader.authorized.return_value = True
                    with self.assertRaises(SourceDenied):
                        reader.check()
                    with self.assertRaises(SourceDenied):
                        reader.read(0, 1)
                    self.assertEqual(stream.write.call_count, int(after))
                    stream.close.assert_not_called()
                    if confirmed:
                        adapter.close("source", "attempt")
                    else:
                        with self.assertRaises(ReleaseUnconfirmed):
                            adapter.close("source", "attempt")
                    self.assertEqual(adapter.quarantined, not confirmed)
                    self.assertIsNone(adapter.lease)
                    self.assertEqual(reader.close(), confirmed)
                    expected = [b'{"op":"check"}\n'] if after else []
                    self.assertEqual([c.args[0] for c in stream.write.call_args_list],
                                     expected + [b'{"op":"release"}\n'])
                    stream.close.assert_called_once()

    def test_broken_check_never_consumes_late_reply_as_release(self):
        for failure in (OSError("lost check"), b'', b'{"ok":false}\n', b'invalid\n'):
            with self.subTest(failure=failure):
                reader, stream = self.make_reader([True], [failure, b'{"ok":true,"released":true}\n'])
                with self.assertRaises(SourceDenied):
                    reader.check()
                self.assertFalse(reader.close())
                stream.write.assert_called_once_with(b'{"op":"check"}\n')
