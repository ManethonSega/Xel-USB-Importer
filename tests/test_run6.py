"""Run 6: disposable sysfs fixtures, never access actual block devices."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from dataclasses import replace

from xel_importer.c_source import GuestPolicy, LinuxInventory, ConnectionTracker, LeaseChecks, SourceLease, read_only_open, SourceDenied, block_event, merge_events, KernelMonitor
from deployment.c.host_preflight import inspect_controller
from xel_importer.app import create_app
from fastapi.testclient import TestClient
from xel_importer.c_adapter import CAdapter
from xel_importer.db import Database
from xel_importer.auth import password_hash


class SysfsFixture:
    def __init__(self, base):
        self.base = base
        self.sys = base / "sys"
        self.block = self.sys / "class/block"
        self.block.mkdir(parents=True)
        self.pci = self.sys / "devices/pci0000:00/0000:00:14.0"
        self.pci.mkdir(parents=True)
        (self.pci / "class").write_text("0x0c0330")
        self.device = self.pci / "usb1/1-2"
        self.interface = self.device / "1-2:1.0"
        self.interface.mkdir(parents=True)
        (self.device / "idVendor").write_text("1234")
        (self.device / "idProduct").write_text("abcd")
        (self.device / "devpath").write_text("2")
        (self.device / "serial").write_text("same-reader")
        (self.interface / "bInterfaceClass").write_text("08")
        self.disk = self.interface / "host0/target0:0:0/0:0:0:0/block/sda"
        self.disk.mkdir(parents=True)
        for key, value in {"dev":"8:0","diskseq":"12","size":"2048","ro":"1","queue/logical_block_size":"512","device/model":"Fixture disk"}.items():
            f = self.disk / key
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(value)
        (self.disk / "holders").mkdir()
        (self.block / "sda").symlink_to(self.disk)
        self.mountinfo = base / "mountinfo"
        self.mountinfo.write_text("1 0 0:1 / / rw - tmpfs tmpfs rw\n")
        self.swaps = base / "swaps"
        self.swaps.write_text("Filename Type Size Used Priority\n")
        self.policy = GuestPolicy("0000:00:14.0", frozenset({"usb1/2"}))
        self.inv = LinuxInventory(self.policy, self.sys, self.mountinfo, self.swaps)

    def partition(self):
        part = self.disk / "sda1"
        part.mkdir()
        (part / "partition").write_text("1")
        (part / "dev").write_text("8:1")
        (part / "size").write_text("1024")
        (part / "ro").write_text("1")
        (part / "holders").mkdir()
        (self.block / "sda1").symlink_to(part)
        return part


class SourceProviderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.fx = SysfsFixture(self.base)

    def test_inventory_read_only_partitions_and_mount_rejection(self):
        part = self.fx.partition()
        [record] = self.fx.inv.scan()
        self.assertTrue(record.eligible)
        self.assertEqual(record.size, 1048576)
        self.assertEqual(record.serial_hint,"same-reader")
        self.assertEqual(record.partitions[0].number, 1)
        self.fx.mountinfo.write_text("1 0 8:1 / /mnt/source ro - ext4 /dev/sda1 ro\n")
        self.assertFalse(self.fx.inv.scan()[0].eligible)
        self.fx.mountinfo.write_text("")
        (part / "ro").write_text("0")
        self.assertFalse(self.fx.inv.scan()[0].eligible)

    def test_policy_denies_other_port_writable_missing_sequence_and_nonusb(self):
        inv = LinuxInventory(GuestPolicy("0000:00:14.0", frozenset({"usb1/8"})), self.fx.sys,self.fx.mountinfo,self.fx.swaps)
        self.assertFalse(inv.scan()[0].eligible)
        (self.fx.disk / "ro").write_text("0")
        self.assertFalse(self.fx.inv.scan()[0].eligible)
        (self.fx.disk / "diskseq").unlink()
        self.assertEqual(self.fx.inv.scan(), [])
        (self.fx.disk / "diskseq").write_text("12")
        (self.fx.interface / "bInterfaceClass").write_text("03")
        self.assertEqual(self.fx.inv.scan(), [])

    def test_controller_and_holder_fail_closed(self):
        (self.fx.disk / "holders/dm-0").mkdir()
        self.assertFalse(self.fx.inv.scan()[0].eligible)
        (self.fx.disk / "holders/dm-0").rmdir()
        (self.fx.pci / "class").write_text("0x010000")
        self.assertEqual(self.fx.inv.scan(), [])

    def test_connection_epoch_invalidates_reused_path_and_events(self):
        tracker = ConnectionTracker()
        [r] = self.fx.inv.scan()
        a = tracker.reconcile([r])[0][0]
        self.assertEqual(tracker.reconcile([r])[0][0], a)
        (self.fx.disk / "diskseq").write_text("13")
        b = tracker.reconcile(self.fx.inv.scan())[0][0]
        self.assertNotEqual(a,b)
        c = tracker.reconcile(self.fx.inv.scan(),invalidate=True)[0][0]
        self.assertNotEqual(b,c)
        tracker.reconcile([])
        self.assertNotEqual(c,tracker.reconcile(self.fx.inv.scan())[0][0])

    def test_kernel_block_event_parser(self):
        path="/devices/pci0000:00/block/sda/sda1"
        def packet(action="remove",devpath=path,extra=""):
            return (f"{action}@{devpath}\0ACTION={action}\0DEVPATH={devpath}\0SUBSYSTEM=block\0DEVTYPE=partition\0"+extra).encode()
        self.assertEqual(block_event(packet()),(path,"partition"))
        for bad in (packet("move"),packet(devpath="/devices/../bad"),packet(extra="DEVPATH=/devices/other\0"),
                    packet()[:-1],packet().replace(b"remove@",b"add@",1),
                    packet().replace(b"DEVTYPE=partition",b"DEVTYPE=unknown")):
            with self.subTest(bad=bad):self.assertIs(block_event(bad),True)
        self.assertIsNone(block_event(packet().replace(b"SUBSYSTEM=block",b"SUBSYSTEM=usb")))
        scoped=frozenset({(path,"partition")})
        self.assertEqual(merge_events(False,scoped),scoped)
        self.assertIs(merge_events(scoped,True),True)
        self.assertIs(merge_events(True,scoped),True)

    def test_kernel_monitor_drains_scoped_events_and_fails_on_loss(self):
        import socket
        mon=KernelMonitor.__new__(KernelMonitor)
        mon.sock=Mock()
        def raw(path):
            return (f"remove@{path}\0ACTION=remove\0DEVPATH={path}\0SUBSYSTEM=block\0DEVTYPE=disk\0").encode()
        a="/devices/test/a";b="/devices/test/b"
        mon.sock.recvmsg.side_effect=[(raw(a),[],0,(123,1)),(raw(b),[],0,(0,1)),BlockingIOError()]
        self.assertEqual(mon.changed(),frozenset({(b,"disk")}))
        mon.sock.recvmsg.side_effect=[(raw(a),[],0,(0,1)),(b"bad",[],0,(0,1)),BlockingIOError()]
        self.assertIs(mon.changed(),True)
        for side in ([(raw(a),[],socket.MSG_TRUNC,(0,1))],[OSError("loss")]):
            mon.sock.recvmsg.side_effect=side
            with self.assertRaises(SourceDenied):mon.changed()

    def test_scoped_events_same_device_and_unknown_stay_fail_closed(self):
        tracker=ConnectionTracker()
        [a]=self.fx.inv.scan()
        b=replace(a,name="sdb",path=str(self.fx.disk.parent/"sdb"),dev=(8,16),diskseq=13,port="usb1/3")
        first=dict((r.path,c) for c,r in tracker.reconcile([a,b])[0])
        b_path="/"+Path(b.path).relative_to(self.fx.sys).as_posix()
        a_path="/"+Path(a.path).relative_to(self.fx.sys).as_posix()
        second=dict((r.path,c) for c,r in tracker.reconcile([a],events=frozenset({(b_path,"disk")}),sysfs=self.fx.sys)[0])
        self.assertEqual(first[a.path],second[a.path])
        third=tracker.reconcile([a],events=frozenset({(a_path+"/sda1","partition")}),sysfs=self.fx.sys)[0][0][0]
        self.assertNotEqual(second[a.path],third)
        fourth=tracker.reconcile([a],events=frozenset({(b_path,"disk")}),sysfs=self.fx.sys)[0][0][0]
        self.assertNotEqual(third,fourth)  # late unmapped event remains global
        fifth=tracker.reconcile([a],events=frozenset({(a_path+"a","disk")}),sysfs=self.fx.sys)[0][0][0]
        self.assertNotEqual(fourth,fifth)  # no prefix matching

    def test_broker_mapping_event_rescans_without_revoking_unchanged_usb_source(self):
        tracker=ConnectionTracker()
        [drive]=self.fx.inv.scan()
        def step(events=False,record=drive):
            rows,_=tracker.reconcile([record],events=events,sysfs=self.fx.sys)
            return rows[0][0]
        first=step()
        mapping=("/devices/virtual/block/loop27","disk")
        self.assertEqual(step(frozenset({mapping})),first)
        previous=first
        usb="/"+self.fx.disk.relative_to(self.fx.sys).as_posix()
        for other in (("disk",usb),("partition",usb+"/sda1"),("disk","/devices/unknown"),
                      ("disk","/devices/virtual/block/loop27x"),("partition",mapping[0])):
            current=step(frozenset({mapping,(other[1],other[0])}))
            self.assertNotEqual(current,previous)
            previous=current
        self.assertNotEqual(step(True),previous)
        previous=step()
        self.assertNotEqual(step(frozenset({mapping}),replace(drive,diskseq=drive.diskseq+1)),previous)
        loop=replace(drive,dev=(7,27))
        before=step(record=loop)
        self.assertNotEqual(step(frozenset({mapping}),loop),before)
        from xel_importer.c_source import Partition
        alias=replace(drive,partitions=(Partition(1,(7,27),512,True),))
        before=step(record=alias)
        self.assertNotEqual(step(frozenset({mapping}),alias),before)
        before=step()
        self.assertNotEqual(step(frozenset({mapping}),replace(drive,read_only=False,eligible=False)),before)

    def test_guest_keeps_grant_across_bounded_loop_churn_during_rescan(self):
        db=Database(self.base/"state")
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES (1,'xel',?)",(password_hash("fixture-only-password"),))
        monitor=Mock()
        monitor.changed.return_value=False
        inv=Mock(sysfs=self.fx.sys,policy=self.fx.policy)
        inv.scan.return_value=self.fx.inv.scan()
        adapter=CAdapter(db,inv,monitor)
        self.addCleanup(adapter.shutdown)
        source,=adapter.discover()
        adapter.decide(source.id,1,"once")
        mapping=frozenset({("/devices/virtual/block/loop1","disk")})
        inv.scan.reset_mock()
        monitor.changed.side_effect=[False,mapping,mapping,mapping,False]
        self.assertEqual([s.id for s in adapter.discover()],[source.id])
        self.assertEqual(inv.scan.call_count,4)
        monitor.changed.side_effect=None
        self.assertEqual(adapter.describe(source.id,1)["authorization"],"once")
        for uncertain in (True,frozenset({("/devices/unknown","disk")}),mapping):
            monitor.changed.side_effect=[False,mapping,uncertain]+[mapping]*8
            self.assertEqual(adapter.discover(),[])
            monitor.changed.side_effect=None
            fresh,=adapter.discover()
            self.assertNotEqual(fresh.id,source.id)
            self.assertEqual(adapter.describe(fresh.id,1)["authorization"],"ask")

    def test_guest_never_reuses_a_transiently_changed_observation(self):
        from xel_importer.c_source import finish_inventory
        disk,=self.fx.inv.scan()
        loop=frozenset({("/devices/virtual/block/loop1","disk")})
        for altered in ([],[replace(disk,read_only=False)],[replace(disk,diskseq=disk.diskseq+1)]):
            monitor,inventory=Mock(),Mock()
            monitor.changed.side_effect=[loop,loop,False]
            inventory.scan.side_effect=[altered,[disk]]
            with self.assertRaises(SourceDenied):
                finish_inventory(inventory,monitor,[disk],False)

    def test_guest_other_disk_event_cannot_hide_transient_loss(self):
        db=Database(self.base/"state")
        inv=Mock(sysfs=self.fx.sys,policy=self.fx.policy)
        a,=self.fx.inv.scan()
        b=replace(a,name="sdb",path=str(self.fx.disk.parent/"sdb"),dev=(8,16),
                  port="usb1/3",reader_hint="other")
        inv.scan.return_value=[a,b]
        monitor=Mock()
        monitor.changed.return_value=False
        adapter=CAdapter(db,inv,monitor)
        self.addCleanup(adapter.shutdown)
        old={r.id for r in adapter.discover()}
        b_path="/"+Path(b.path).relative_to(self.fx.sys).as_posix()
        inv.scan.side_effect=[[b],[a,b]]
        monitor.changed.side_effect=[False,frozenset({(b_path,"disk")}),False]
        new={r.id for r in adapter.discover()}
        self.assertEqual(len(new),2)
        self.assertFalse(old & new)

    def test_same_port_luns_are_not_independent(self):
        tracker=ConnectionTracker()
        [a]=self.fx.inv.scan()
        b=replace(a,name="sdb",path=str(self.fx.disk.parent/"sdb"),dev=(8,16),diskseq=13)
        first=dict((r.path,c) for c,r in tracker.reconcile([a,b])[0])
        b_path="/"+Path(b.path).relative_to(self.fx.sys).as_posix()
        second=dict((r.path,c) for c,r in tracker.reconcile([a],events=frozenset({(b_path,"disk")}),sysfs=self.fx.sys)[0])
        self.assertNotEqual(first[a.path],second[a.path])

    def test_adapter_preserves_unrelated_application_grant(self):
        db=Database(self.base/"state")
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES (1,'xel',?)",(password_hash("fixture-only-password"),))
        [a]=self.fx.inv.scan()
        b=replace(a,name="sdb",path=str(self.fx.disk.parent/"sdb"),dev=(8,16),diskseq=13,port="usb1/3",reader_hint="other")
        inventory=Mock(sysfs=self.fx.sys,policy=GuestPolicy(self.fx.policy.controller,frozenset({a.port,b.port})))
        inventory.scan.return_value=[a,b]
        monitor=Mock();monitor.changed.return_value=False
        adapter=CAdapter(db,inventory,monitor)
        self.addCleanup(adapter.shutdown)
        sources=adapter.discover()
        ac=next(c for c in sources if c.port==a.port)
        bc=next(c for c in sources if c.port==b.port)
        adapter.decide(ac.id,1,"once");adapter.decide(bc.id,1,"once")
        inventory.scan.return_value=[a]
        b_path="/"+Path(b.path).relative_to(self.fx.sys).as_posix()
        monitor.changed.side_effect=[frozenset({(b_path,"disk")}),False]
        self.assertEqual([c.id for c in adapter.discover()],[ac.id])
        monitor.changed.side_effect=None
        self.assertEqual(adapter.describe(ac.id,1)["authorization"],"once")
        with self.assertRaises(SourceDenied):adapter.describe(bc.id,1)

    def test_block_opener_denies_regular_file_before_read(self):
        (self.base / "sda").write_bytes(b"fixture only")
        [r] = self.fx.inv.scan()
        with self.assertRaises(SourceDenied):
            read_only_open(r, self.base)
        self.assertEqual((self.base / "sda").read_bytes(),b"fixture only")

    def test_registry_permissions_never_activate_physical_workers(self):
        db = Database(self.base / "state")
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES (1,'xel',?)",(password_hash("fixture-only-password"),))
        adapter = CAdapter(db, inventory=self.fx.inv, monitor=None)
        [source] = adapter.discover()
        self.assertEqual(adapter.describe(source.id,1)["authorization"],"ask")
        adapter.decide(source.id,1,"once")
        self.assertEqual(adapter.describe(source.id,1)["authorization"],"once")
        with db.connect() as c:c.execute("UPDATE c_grant_expiry SET expires=0")
        self.assertEqual(adapter.describe(source.id,1)["authorization"],"ask")
        adapter.decide(source.id,1,"once")
        self.assertEqual(adapter.describe(source.id,1)["authorization"],"once")
        adapter.decide(source.id,1,"revoke")
        self.assertEqual(adapter.describe(source.id,1)["authorization"],"ask")
        adapter.decide(source.id,1,"once")
        with self.assertRaises(SourceDenied):adapter.open_readonly(source.id,1)
        with self.assertRaises(SourceDenied):adapter.decide(source.id,1,"remember")
        adapter.decide(source.id,1,"block")
        adapter.decide(source.id,1,"revoke")
        self.assertEqual(adapter.describe(source.id,1)["authorization"],"blocked")
        (self.fx.disk / "diskseq").write_text("13")
        [nextsource] = adapter.discover()
        self.assertNotEqual(source.id,nextsource.id)
        self.assertEqual(adapter.describe(nextsource.id,1)["authorization"],"ask")
        with self.assertRaises(SourceDenied):adapter.describe(source.id,1)
        adapter.shutdown()


    def test_qualification_client_requires_application_grants_and_rechecks(self):
        db=Database(self.base/"state")
        folder=self.base/"archive";folder.mkdir();st=folder.stat()
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES (1,'xel',?)",(password_hash("fixture-only-password"),))
            c.execute("INSERT INTO roots VALUES(?,?,?,?,?,?,?)",("archive","Archive",str(folder),"demo",None,st.st_dev,st.st_ino))
        adapter=CAdapter(db,self.fx.inv)
        [source]=adapter.discover()
        with patch("xel_importer.c_adapter.QualificationReader") as opener:
            with self.assertRaises(SourceDenied):adapter.qualification_reader(source.id,1,"archive",[],"job")
            adapter.decide(source.id,1,"once")
            with self.assertRaises(SourceDenied):adapter.qualification_reader(source.id,1,"archive",[],"job")
            opener.assert_not_called()
            with db.connect() as c:c.execute("INSERT INTO root_grants VALUES(1,'archive')")
            adapter.qualification_reader(source.id,1,"archive",[],"job")
            record,_,_,_,check=opener.call_args.args
            self.assertTrue(check(record))
            with db.connect() as c:c.execute("DELETE FROM root_grants")
            self.assertFalse(check(record))
            with db.connect() as c:c.execute("INSERT INTO root_grants VALUES(1,'archive')")
            self.assertTrue(check(record))
            adapter.decide(source.id,1,"revoke")
            self.assertFalse(check(record))
        adapter.shutdown()

    def test_worker_checks_each_independent_grant_before_open(self):
        record=self.fx.inv.scan()[0]
        with patch("xel_importer.c_source.read_only_open") as opener:
            for i in range(5):
                checks=[True]*5;checks[i]=False
                with self.assertRaises(SourceDenied):
                    SourceLease(record,lambda r:LeaseChecks(*checks))
            with self.assertRaises(SourceDenied):
                SourceLease(record,lambda r:True)
            opener.assert_not_called()

    def test_lease_revocation_during_read_closes_descriptor(self):
        record=self.fx.inv.scan()[0]
        file=self.base/"payload";file.write_bytes(b"fixture")
        fd=os.open(file,os.O_RDONLY)
        states=iter([True,True,True,False])
        with patch("xel_importer.c_source.read_only_open",return_value=fd),patch("xel_importer.c_source.verify_fd"):
            lease=SourceLease(record,lambda r:LeaseChecks(True,True,True,True,next(states)))
            with self.assertRaises(SourceDenied):lease.read(0,7)
            self.assertIsNone(lease.fd)
            with self.assertRaises(OSError):os.fstat(fd)
        self.assertEqual(file.read_bytes(),b"fixture")

    def test_monitor_failure_invalidates_pending_approval(self):
        db=Database(self.base/"state")
        with db.connect() as c:c.execute("INSERT INTO users VALUES (1,'xel',?)",(password_hash("fixture-only-password"),))
        from unittest.mock import Mock
        monitor=Mock();monitor.changed.return_value=False
        adapter=CAdapter(db,self.fx.inv,monitor)
        [a]=adapter.discover()
        adapter.decide(a.id,1,"once")
        monitor.changed.side_effect=SourceDenied("event lost")
        self.assertEqual(adapter.discover(),[])
        with db.connect() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM source_grants").fetchone()[0],0)
        monitor.changed.side_effect=None
        [b]=adapter.discover()
        self.assertNotEqual(a.id,b.id)
        self.assertEqual(adapter.describe(b.id,1)["authorization"],"ask")

    def test_preflight_mixed_iommu_group_is_not_qualified(self):
        pci=self.fx.sys/"bus/pci/devices";pci.mkdir(parents=True)
        (pci/self.fx.pci.name).symlink_to(self.fx.pci)
        group=self.fx.sys/"kernel/iommu_groups/4";(group/"devices").mkdir(parents=True)
        (group/"devices"/self.fx.pci.name).symlink_to(self.fx.pci)
        (group/"devices/0000:00:15.0").mkdir()
        (self.fx.pci/"iommu_group").symlink_to(group)
        result=inspect_controller(self.fx.pci.name,self.fx.sys)
        self.assertTrue(result["controller_class_usb"])
        self.assertFalse(result["isolated_group_hint"])
        self.assertFalse(result["qualified"])

    def test_C_api_labels_and_intent_never_enable_acquisition(self):
        origin="https://testserver"
        headers={"Origin":origin,"X-Xel-Request":"1"}
        app=create_app(self.base/"state","C",origin)
        db=app.state.db
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'xel',?)",(password_hash("fixture-only-password"),))
            c.execute("INSERT INTO users VALUES(2,'other',?)",(password_hash("fixture-other-password"),))
            c.execute("INSERT INTO user_roles VALUES(1,'admin')")
        adapter=CAdapter(db,self.fx.inv)
        with patch("xel_importer.app.CAdapter.from_guest",return_value=adapter),TestClient(app,base_url=origin) as client:
            self.assertEqual(client.get("/api/sources").status_code,401)
            self.assertEqual(client.post("/api/login",json={"username":"xel","password":"fixture-only-password"},headers=headers).status_code,200)
            result=client.get("/api/sources").json()
            self.assertTrue(result["candidate_only"])
            self.assertFalse(result["live_usb"])
            [source]=result["sources"];cid=source["id"]
            self.assertEqual(source["smart_health"],{"status":"unknown","available":False,"image_first":True})
            self.assertNotIn(str(self.fx.disk),str(result))
            self.assertEqual(client.post("/api/device-label",json={"connection":cid,"label":"Card reader A"},headers=headers).status_code,200)
            self.assertEqual(client.get("/api/device-history").json()["connections"][0]["label"],"Card reader A")
            self.assertEqual(client.post("/api/device-label",json={"connection":"forged","label":"Wrong"},headers=headers).status_code,403)
            self.assertEqual(client.post("/api/sources/decision",json={"connection":cid,"decision":"once"},headers=headers).status_code,200)
            self.assertFalse(client.post("/api/activation",json={"requested":True},headers=headers).json()["effective"])
            self.assertEqual(client.get("/api/sources/"+cid+"/inventory").status_code,403)
            self.assertEqual(client.post("/api/sources/release",json={"connection":cid},headers=headers).status_code,403)
            self.assertEqual(client.post("/api/logout",json={},headers=headers).status_code,200)
            self.assertEqual(client.post("/api/login",json={"username":"other","password":"fixture-other-password"},headers=headers).status_code,200)
            self.assertEqual(client.get("/api/device-history").json()["connections"][0]["label"],"Fixture disk")


if __name__ == "__main__":
    unittest.main()
