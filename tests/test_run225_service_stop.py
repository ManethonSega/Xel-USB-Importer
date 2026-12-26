import socket
import unittest
from unittest.mock import patch, Mock
from xel_importer.devices import SourceDenied
from xel_importer.mounted_session import wait_view


class ServiceStopTests(unittest.TestCase):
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
