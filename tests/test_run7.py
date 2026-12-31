"""Run 7 independent unit/negative boundary tests; native corpus runs separately."""
import fcntl
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from fastapi.testclient import TestClient
from xel_importer import raw_fixture,destination_access
from xel_importer.app import create_app
from xel_importer.auth import password_hash
from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.native_reader import ImageReader,parse_listing,partitions,seal_image,F_GET_SEALS,SEALS,Slice,flagged_volume,_run
from xel_importer.storage import StorageDenied,granted_root

class NativeContracts(unittest.TestCase):
    def test_seal_and_read_only(self):
        data=raw_fixture.whole_disk("fixture-a")
        fd=seal_image(data)
        try:
            self.assertEqual(fcntl.fcntl(fd,F_GET_SEALS)&SEALS,SEALS)
            self.assertEqual(os.pread(fd,512,0),data[:512])
            with self.assertRaises(OSError):os.write(fd,b"x")
            other=os.open(f"/proc/self/fd/{fd}",os.O_RDWR)
            try:
                with self.assertRaises(OSError):os.pwrite(other,b"x",0)
            finally:os.close(other)
            self.assertEqual(partitions(fd),(Slice(raw_fixture.START*512,raw_fixture.PART_SECTORS*512),))
        finally:os.close(fd)

    def test_corrupt_mbr_and_overlaps(self):
        src=bytearray(raw_fixture.whole_disk("fixture-a"))
        for start,count in [(1,0xffffffff),(32,64)]:
            data=bytearray(src)
            struct.pack_into("<B3sB3sII",data,462,0,b"\0"*3,6,b"\0"*3,start,count)
            with ImageReader(bytes(data)) as reader:
                with self.assertRaises(SourceDenied):partitions(reader.fd)

    def test_gpt_crc_and_bounds(self):
        sectors=100;sector=512;disk=bytearray(sectors*sector)
        struct.pack_into("<B3sB3sII",disk,446,0,b"\0"*3,0xee,b"\0"*3,1,sectors-1)
        disk[510:512]=b"\x55\xaa"
        entries=bytearray(512);entries[:16]=b"A"*16;entries[16:32]=b"B"*16;struct.pack_into("<QQ",entries,32,8,40)
        for lba,other,table in [(1,99,2),(99,1,98)]:
            header=bytearray(512);header[:8]=b"EFI PART"
            struct.pack_into("<IIIIQQQQ",header,8,0x10000,92,0,0,lba,other,3,97)
            header[56:72]=b"C"*16
            struct.pack_into("<QIII",header,72,table,4,128,zlib.crc32(entries))
            struct.pack_into("<I",header,16,zlib.crc32(header[:92]))
            disk[lba*512:(lba+1)*512]=header;disk[table*512:(table+1)*512]=entries
        with ImageReader(bytes(disk)) as reader:self.assertEqual(partitions(reader.fd),(Slice(4096,33*512),))
        # A hybrid mirror and nonstandard protective size do not supersede a valid GPT.
        struct.pack_into("<I",disk,458,0xffffffff)
        struct.pack_into("<B3sB3sII",disk,462,0,b"\0"*3,7,b"\0"*3,8,33)
        with ImageReader(bytes(disk)) as reader:self.assertEqual(partitions(reader.fd),(Slice(4096,33*512),))
        disk[512+16]^=1
        with ImageReader(bytes(disk)) as reader:
            with self.assertRaises(SourceDenied):partitions(reader.fd)

    def test_dirty_and_locked(self):
        source=bytearray(raw_fixture.whole_disk("fixture-a"))
        # FAT16 clean bit absent.
        struct.pack_into("<H",source,(raw_fixture.START+1)*512+2,0x7fff)
        with ImageReader(bytes(source)) as reader:
            self.assertEqual(reader.inventory()[0].status,"dirty")
        data=bytearray(4096);data[3:11]=b"-FVE-FS-"
        with ImageReader(bytes(data)) as reader:self.assertEqual(reader.inventory()[0].status,"locked")
        data=bytearray(4096);data[1080:1082]=b"\x53\xef";struct.pack_into("<H",data,1082,1);struct.pack_into("<I",data,1120,4)
        with ImageReader(bytes(data)) as reader:self.assertEqual(reader.inventory()[0].status,"dirty")

    def test_protocol_names_and_invalid_rows(self):
        n="été\n\t.txt".encode().hex().encode()
        record=b"1\t0\t5\tfile\t3\t1\t1\t"+n
        good=b"XEL1\text4\n"+record+b"\nEND\t1\n"
        fs,entries=parse_listing(good);self.assertEqual(fs,"ext4");self.assertEqual(entries[0].path,("été\n\t.txt",))
        for bad in [good.replace(b"END\t1",b"END\t2"),good.replace(b"1\t0\t5",b"1\t9\t5"),good.replace(n,b"2f"),good.replace(n,b"ff"),good[:-5]]:
            with self.assertRaises(SourceDenied):parse_listing(bad)

    def test_cannot_read_unlisted_or_revoke_before_process(self):
        with ImageReader(raw_fixture.whole_disk("fixture-a"),lambda:False) as reader:
            with self.assertRaises(SourceDenied):reader.read("volume-01",("unknown",),0,1)
            with patch("xel_importer.native_reader.shutil.which",return_value="/ignored"):
                with self.assertRaises(SourceDenied):reader.inventory()

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        base=Path(self.temp.name);self.state=base/"state";self.db=Database(self.state);root=base/"archive";root.mkdir();st=root.stat()
        with self.db.connect() as c:
            for uid,name in [(1,"admin"),(2,"operator"),(3,"other")]:
                c.execute("INSERT INTO users VALUES(?,?,?)",(uid,name,password_hash("test-only-password")))
            c.execute("INSERT INTO user_roles VALUES(1,'admin')")
            c.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO folder_requests VALUES(1,2,?,0)",(str(root),))
            c.execute("INSERT INTO folder_requests VALUES(2,1,'My request',0)")
    def test_role_visibility_and_grant_revoke(self):
        self.assertEqual(destination_access.overview(self.db,3)["requests"],[])
        self.assertEqual(destination_access.overview(self.db,2)["registered_roots"],[])
        self.assertEqual(len(destination_access.overview(self.db,1)["pending"]),1)
        for uid,request,root in [(2,1,"root"),(1,2,"root"),(1,1,"unknown")]:
            with self.assertRaises(StorageDenied):destination_access.decide(self.db,uid,request,"approve",root)
        destination_access.decide(self.db,1,1,"approve","root")
        self.assertEqual(granted_root(self.db,2,"root")["label"],"Archive")
        with self.assertRaises(StorageDenied):destination_access.decide(self.db,1,1,"approve","root")
        with self.assertRaises(StorageDenied):destination_access.revoke(self.db,3,2,"root")
        destination_access.revoke(self.db,1,2,"root")
        with self.assertRaises(StorageDenied):granted_root(self.db,2,"root")
        with self.db.connect() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM destination_events").fetchone()[0],2)

    def test_request_denial_and_review_gate(self):
        destination_access.decide(self.db,1,1,"deny",None)
        self.assertEqual(destination_access.overview(self.db,2)["requests"][0]["status"],"deny")
        with self.assertRaises(StorageDenied):granted_root(self.db,2,"root")

    def test_api_security_and_scope(self):
        app=create_app(self.state)
        origin={"Origin":"http://127.0.0.1:8765","X-Xel-Request":"1"}
        with TestClient(app,base_url="http://127.0.0.1:8765") as client:
            self.assertEqual(client.get("/api/destination-access").status_code,401)
            self.assertEqual(client.post("/api/login",json={"username":"operator","password":"test-only-password"},headers=origin).status_code,200)
            body={"request_id":1,"decision":"approve","root":"root"}
            self.assertEqual(client.post("/api/destination-access/review",json=body,headers=origin).status_code,403)
            client.post("/api/logout",json={},headers=origin)
            client.post("/api/login",json={"username":"admin","password":"test-only-password"},headers=origin)
            self.assertEqual(client.post("/api/destination-access/review",json=body).status_code,403)
            self.assertEqual(client.post("/api/destination-access/review",json=body,headers=origin).status_code,200)
            client.post("/api/logout",json={},headers=origin)
            client.post("/api/login",json={"username":"operator","password":"test-only-password"},headers=origin)
            self.assertEqual(client.get("/api/folders?root=root").status_code,200)
