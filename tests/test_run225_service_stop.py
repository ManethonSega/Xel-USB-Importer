import socket
import unittest
from unittest.mock import patch, Mock
from xel_importer.devices import SourceDenied
from xel_importer.mounted_session import wait_view


class ServiceStopTests(unittest.TestCase):
    def test_supervisor_waits_for_terminal_web_lease_and_bounds_stalls(self):
        from xel_importer.dplus_peer import PeerBackend
        peer=object.__new__(PeerBackend)
        peer.slot=Mock()
        peer.signal=Mock(closed=False)
        peer.process=Mock()
        peer.process.poll.return_value=None
        b=peer.slot.binding
        busy=dict(state='docker-hotplug',protected=1,busy=1)
        idle=dict(busy,busy=0)
        with patch('xel_importer.c_authority.probe',side_effect=[busy,busy,idle]) as query:
            peer.drain()
            self.assertEqual(query.call_count,3)
            query.assert_called_with(b.socket_path,expected_uid=b.uid)
            peer.signal.close.assert_not_called()
        with patch('xel_importer.c_authority.probe',return_value=busy), \
                patch('xel_importer.dplus_peer.time.monotonic',side_effect=[0,31]):
            peer.drain()
            peer.signal.close.assert_called_once()
            peer.slot.revoke.assert_called_once()

    def test_missing_control_or_concurrent_stop_denies_authorization(self):
        import sqlite3
        from xel_importer.queue_mount import active_reservation
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE jobs(id,user_id,operation,state,connection_id);
        CREATE TABLE job_controls(job_id,request);
        CREATE TABLE connections(id,attached);
        CREATE TABLE connection_details(connection_id,device_id);
        CREATE TABLE reservations(job_id,bytes,root_id);
        INSERT INTO jobs VALUES('j',1,'import','running','c');
        INSERT INTO connections VALUES('c',1);
        INSERT INTO connection_details VALUES('c','disk');
        INSERT INTO reservations VALUES('j',42,'target');
        """)
        self.assertIsNone(active_reservation(db,'j',1,'c'))
        db.execute("INSERT INTO job_controls VALUES('j',NULL)")
        self.assertEqual(active_reservation(db,'j',1,'c'),('running',42,'target','disk'))
        for action in ('cancel','pause'):
            db.execute("UPDATE job_controls SET request=?",(action,))
            self.assertIsNone(active_reservation(db,'j',1,'c'))

    def test_reconnected_guest_suggests_same_folder_without_reusing_epoch(self):
        from xel_importer.c_mounted_service import suggested_name
        from types import SimpleNamespace
        record=SimpleNamespace(port='left',model='sample',serial_hint=None,size=1024,sector=512,diskseq=1)
        name=suggested_name(record)
        record.diskseq+=1
        self.assertEqual(name,suggested_name(record))
        record.port='right'
        self.assertNotEqual(name,suggested_name(record))

    def test_release_discards_only_one_late_view_and_requires_receipt(self):
        import array,os
        from xel_importer.mounted_session import release_receipt
        for reply,expected in [(b'released',True),(b'partial',False)]:
            with open('/dev/null','rb') as fd:
                a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
                with a,b:
                    b.sendmsg([b'{}'],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[fd.fileno()]))])
                    b.send(reply)
                    before=len(os.listdir('/proc/self/fd'))
                    self.assertIs(release_receipt(a,True),expected)
                    self.assertEqual(len(os.listdir('/proc/self/fd')),before)

    def test_pending_view_closed_before_broker_may_unmount(self):
        import array, os
        from xel_importer.mounted_session import release_receipt
        a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        with a,b:
            a.settimeout(2)
            b.settimeout(2)
            reader,writer=os.pipe()
            with os.fdopen(reader,"rb") as stream, os.fdopen(writer,"wb") as out:
                b.sendmsg([b'{}'],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[out.fileno()]))])
                out.close()
                os.set_blocking(reader,False)
                self.assertIsNone(stream.read(1))
                # The queued right is the only remaining writer. The broker
                # must receive proof it closed before returning the final ack.
                class Endpoint:
                    def recvmsg(inner,*args):
                        if inner.received:
                            self.assertEqual(stream.read(1),b'')
                            self.assertEqual(b.recv(32),b'drained')
                            b.send(b'released')
                        inner.received=True
                        return a.recvmsg(*args)
                    received=False
                    send=a.send
                self.assertTrue(release_receipt(Endpoint(),True))

    def test_broker_requires_close_confirmation_only_for_a_late_view(self):
        from xel_importer.mounted_session import _await_release, NativeReleaseUnconfirmed
        channel=Mock()
        channel.recv.return_value=b'release'
        _await_release(channel)
        self.assertEqual(channel.recv.call_count,1)
        with patch("xel_importer.mounted_session.select.select",return_value=([channel],[],[])):
            channel.recv.side_effect=[b'cancel',b'drained']
            _await_release(channel)
            for stale in (b'',b'partial',b'release',b'drained-extra'):
                channel.recv.side_effect=[b'cancel',stale]
                with self.assertRaises(NativeReleaseUnconfirmed):
                    _await_release(channel)
        with patch("xel_importer.mounted_session.select.select",return_value=([],[],[])):
            channel.recv.side_effect=[b'cancel']
            with self.assertRaises(NativeReleaseUnconfirmed):
                _await_release(channel)

    def test_legal_receipts_on_idle_disable_and_preview_withdrawal(self):
        from xel_importer.dplus_peer import validate_receipts
        review=Mock(import_review=('folder','p','j'))
        for receipts in ([],['p'],['j','p']):
            validate_receipts(review,receipts)
        for receipts in (['j'],['p','p'],['other'],['j','p','other']):
            with self.assertRaises(SourceDenied):validate_receipts(review,receipts)

    def test_withdraw_before_broker_ready(self):
        a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        with a,b,patch('xel_importer.mounted_session.receive_view') as receive:
            alive=Mock(side_effect=[True,False])
            with self.assertRaises(SourceDenied):
                wait_view(a,alive)
            self.assertEqual(alive.call_count,2)
            receive.assert_not_called()

    def test_recheck_on_ready(self):
        a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        with a,b,patch('xel_importer.mounted_session.receive_view') as receive:
            b.send(b'ready')
            with self.assertRaises(SourceDenied):
                wait_view(a,Mock(side_effect=[True,False]))
            receive.assert_not_called()
            self.assertEqual(wait_view(a,lambda:True),receive.return_value)
