"""Private queue + independent receipt protocol + real parser qualification.

Runs under a non-root packaged UID without network or block mappings. The
source worker is an explicitly simulated immutable fixture transport. Separate
CI tests exercise the real kernel descriptor and distinct peer UID.
"""
from dataclasses import replace
import gzip
import faulthandler
import hashlib
import os
from pathlib import Path
import struct
import tempfile
import threading
import time
import uuid
import zlib

from xel_importer import raw_fixture
from xel_importer.auth import password_hash
from xel_importer.c_authority import Authority, AuthorityConfig, Destination, Server, record_token
from xel_importer.c_source import BlockIdentity
from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.dplus_authority import DplusAuthority,DplusPolicy
from xel_importer.import_grants import GrantBroker,Review,exact_writer_check
from xel_importer.importer import ImportEngine, ImportDenied
from xel_importer.imaging import ArchiveEngine
from xel_importer.jobs import JobManager
from xel_importer.reviewed_import import ReviewedImportAdapter

class Inventory:
    def __init__(self,record):self.record=record
    def scan(self):return [self.record] if self.record else []

class Monitor:
    def changed(self):return False

class BytesWorker:
    def __init__(self,record,checks,payload):
        self.record=record;self.checks=checks;self.payload=payload;self.released=False
    def read(self,offset,length):
        if self.released or not self.checks(self.record).allowed() or not 0<=offset<=offset+length<=self.record.size:
            self.close();raise SourceDenied("Simulated worker lost authorization")
        data=self.payload[offset:offset+length]
        if not self.checks(self.record).allowed():self.close();raise SourceDenied("Receipt revoked")
        return data
    def close(self):self.released=True

def gpt(*images):
    starts=[];next_sector=2048
    for img in images:starts.append(next_sector);next_sector+=len(img)//512+2048
    total=next_sector
    disk=bytearray(total*512)
    struct.pack_into("<B3sB3sII",disk,446,0,b"\0"*3,0xee,b"\0"*3,1,total-1)
    disk[510:512]=b"\x55\xaa"
    table=bytearray(512)
    for i,(start,img) in enumerate(zip(starts,images)):
        struct.pack_into("<16s16sQQ",table,i*128,b"T"*16,bytes([i+1])*16,start,start+len(img)//512-1)
        disk[start*512:start*512+len(img)]=img
    for lba,other,where in [(1,total-1,2),(total-1,1,total-2)]:
        h=bytearray(512);h[:8]=b"EFI PART"
        struct.pack_into("<IIIIQQQQ",h,8,0x10000,92,0,0,lba,other,3,total-3)
        h[56:72]=b"G"*16;struct.pack_into("<QIII",h,72,where,4,128,zlib.crc32(table))
        struct.pack_into("<I",h,16,zlib.crc32(h[:92]));disk[lba*512:(lba+1)*512]=h
        disk[where*512:(where+1)*512]=table
    return bytes(disk)

def make_db(base,root,kind="demo",source=None):
    db=Database(base)
    st=root.stat()
    with db.connect() as c:
        c.execute("INSERT INTO users VALUES(1,'fixture',?)",(password_hash("run14-fixture-only"),))
        c.execute("INSERT INTO roots VALUES('root','Reviewed output',?,?,?, ?,?)",
                  (str(root),kind,source,st.st_dev if kind=="demo" else None,st.st_ino if kind=="demo" else None))
        c.execute("INSERT INTO root_grants VALUES(1,'root')")
        c.execute("UPDATE import_settings SET min_free_bytes=0")
    return db

def drive_job(db,record,cid,root,name,preflight,job,socket_path,authority_uid,*,fault=None,selection=None):
    adapter=ReviewedImportAdapter(db,record,cid,1,"root",(),name,preflight,job,socket_path=socket_path,
                                  authority_uid=authority_uid,source_current=lambda r:r==record)
    with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
    engine=ImportEngine(db,adapter)
    archives=ArchiveEngine(db,adapter,engine)
    manager=JobManager(db,engine,archives);engine.manager=manager
    try:
        try:engine.preview(1,cid,"root",[],"wrong",selection)
        except SourceDenied:pass
        else:raise AssertionError("Wrong reviewed destination accepted")
        actual_open=adapter._open
        observed_preflights=[]
        def checked_open(exact_job,allowed):
            if exact_job==preflight:
                with manager.lock:
                    assert manager.preview_source==adapter.connection.device
                    assert not any(a[0]==adapter.connection.device for a in manager.active.values())
                observed_preflights.append(exact_job)
            return actual_open(exact_job,allowed)
        adapter._open=checked_open
        with manager.source_preview(adapter.connection.device):
            try:engine.preview(1,cid,"root",[],name,selection)
            except ImportDenied:pass
            else:raise AssertionError("Native preflight bypassed its physical source lock")
            assert not observed_preflights and not adapter.preflight_used
        start=time.monotonic()
        preview=engine.preview(1,cid,"root",[],name,selection)
        assert observed_preflights==[preflight] and manager.preview_source is None
        with db.connect() as c:
            assert [r[0] for r in c.execute("SELECT kind FROM source_events WHERE connection_id=? AND detail=? ORDER BY id",(cid,preflight))]==["reviewed-preflight-start","reviewed-preflight-released"]
        preflight_seconds=time.monotonic()-start
        assert preview["can_start"],preview
        j=engine.prepare(1,cid,"root",[],name,selection,reviewed_job=job)
        if fault and fault(db,j,adapter,engine)=="restart":
            manager.shutdown()
            Database(db.state).recover()
            return engine.report(1,j)
        engine.submit(j)
        run_start=time.monotonic();deadline=run_start+120
        while True:
            with db.connect() as c:state=c.execute("SELECT state FROM jobs WHERE id=?",(j,)).fetchone()[0]
            if state not in ("queued","running"):break
            if time.monotonic()>deadline:
                with db.connect() as c:
                    progress=c.execute("SELECT stage,progress_bytes,queue_reason FROM job_controls WHERE job_id=?",(j,)).fetchone()
                    counts=[tuple(x) for x in c.execute("SELECT status,COUNT(*) FROM import_entries WHERE job_id=? GROUP BY status",(j,))]
                print(f"MEASURE: reviewed timeout state={state}, preflight_seconds={preflight_seconds:.3f}, progress={tuple(progress) if progress else None}, entry_counts={counts}",flush=True)
                faulthandler.dump_traceback()
                raise RuntimeError("Reviewed queue timed out")
            time.sleep(.05)
        print(f"MEASURE: reviewed preflight_seconds={preflight_seconds:.3f} run_seconds={time.monotonic()-run_start:.3f} state={state}",flush=True)
        # Report after revocation may be inaccessible by design.
        return engine.report(1,j)
    finally:
        manager.shutdown();engine.shutdown()

def run_one(base,payload,mode,fault=None,selection=None):
    root=base/"output";root.mkdir(parents=True)
    db=make_db(base/"state",root)
    uid=os.getuid();gid=os.getgid()
    assert uid>0,"Package/native fixture simulation requires non-root"
    record=BlockIdentity("sda","/sys/devices/disposable",(8,0),12,len(payload),512,"usb1/2","Fixture",
                         "reviewed",(),True,True,"DISPOSABLE_ONLY")
    inventory=Inventory(record)
    cfg=AuthorityConfig(uid,gid,uid+1,gid+1,(Destination("root","/mnt/lab","//lab/archive",(1,)),))
    common=dict(guard=lambda:True,policy_current=lambda:True,ticket=lambda:{},
                worker_factory=lambda r,checks,**kw:BytesWorker(r,checks,payload))
    if mode=="C":
        authority=Authority(cfg,inventory,Monitor(),destination=lambda *a:True,**common)
    else:
        cfg=DplusPolicy("0000:01:00.0",record.port,record.name,record.dev,record.diskseq,record_token(record),
                        (("root",(1,)),),peer_uid=uid)
        authority=DplusAuthority(cfg,inventory,Monitor(),destination=lambda:{},**common)
    cid=authority.status()["sources"][0]["connection"]
    preflight,job=uuid.uuid4().hex,uuid.uuid4().hex
    reviews=[Review(cid,j,1,"root",(),"recovered",uid,time.time()+240) for j in (preflight,job)]
    st=root.stat();identity=(st.st_dev,st.st_ino)
    grant={"kind":"demo","path":str(root),"device":st.st_dev,"inode":st.st_ino}
    broker=GrantBroker(reviews,list(reviews),lambda review:inventory.record==record,
                       lambda review:exact_writer_check(review,grant,identity,identity))
    authority.grant_broker=broker
    sock=base/"broker.sock";server=Server(sock,authority)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        def wrapped(db,j,adapter,engine):
            if fault=="queued":broker.revoke(job,"destination")
            elif fault in ("running","disconnect"):
                original=adapter.read_file
                def interrupted(*a,**kw):
                    chunk=original(*a,**kw)
                    if fault=="running":broker.revoke(job,"source")
                    else:inventory.record=None
                    return chunk
                adapter.read_file=interrupted
            elif fault=="restart":return "restart"
            elif fault=="capacity":
                with db.connect() as c:c.execute("UPDATE import_settings SET min_free_bytes=9223372036854775807")
        report=drive_job(db,record,cid,root,"recovered",preflight,job,sock,uid,fault=wrapped if fault else None,selection=selection)
        for _ in range(50):
            if not authority.leases:break
            time.sleep(.04)
        assert not authority.leases,"Exclusive reader leaked"
        if fault:
            assert report["state"]!="completed",report
            assert not (root/"recovered"/"volume-01"/"DOCS"/"HELLO.TXT").exists(),"File published after permission loss"
        else:
            assert report["state"]=="completed",report
            assert report["verified_files"]>0
        return report,root/"recovered"
    finally:
        broker.close();authority.stop();server.shutdown();server.server_close();thread.join(2)

def qualify(corpus):
    with tempfile.TemporaryDirectory(prefix="xel-run14-") as tmp:
        base=Path(tmp);data=raw_fixture.whole_disk("fixture-a");digest=hashlib.sha256(data).hexdigest()
        for mode in ("C","D+"):
            report,root=run_one(base/mode,data,mode)
            assert (root/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
            assert (root/"volume-01"/"EMPTY").is_dir()
            print(f"PASS: {mode} reviewed receipts, actual native parser and managed queue, exact file bytes and empty folder (generated transport)")
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(run_one,base/("parallel-"+m),data,m) for m in ("C","D+")]
            for f in jobs:assert f.result()[0]["state"]=="completed"
        print("PASS: two independent generated authority sessions and managed imports completed concurrently")
        imgs=[]
        for fs in ("fat32","ext4","ntfs","exfat"):
            with gzip.open(corpus/(fs+".img.gz"),"rb") as f:imgs.append(f.read())
        disk=gpt(*imgs)
        report,root=run_one(base/"gpt",disk,"C")
        assert (root/"volume-01"/"Nested"/"sample.txt").read_bytes()==b"Xel known native file corpus\n"
        assert (root/"volume-02"/".hidden.txt").read_bytes()==b"hidden\n"
        deep=Path(*[f"long-directory-{i:02d}" for i in range(32)],"études-مرحبا.txt")
        assert (root/"volume-02"/deep).read_bytes()==b"Xel known native file corpus\n"
        assert (root/"volume-03"/"sample.txt").read_bytes()==b"Xel known native file corpus\n"
        assert (root/"volume-04").is_dir()
        if (corpus/"exfat-populated").exists():
            assert (root/"volume-04"/"Nested"/"sample.txt").read_bytes()==b"Xel known native file corpus\n"
        print("PASS: actual four-volume native GPT parser and managed copy, hidden, Unicode, deep and empty folders")
        for fault in ("queued","running","disconnect","capacity","restart"):
            run_one(base/fault,data,"C",fault)
            print(f"PASS: reviewed import {fault} failure stopped, no false completion or unsafe publication")
        report,root=run_one(base/"selected",data,"C",selection=[["volume-01","DOCS","HELLO.TXT"]])
        assert (root/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
        assert not (root/"volume-01"/"EMPTY").exists()
        assert hashlib.sha256(data).hexdigest()==digest
        print("PASS: selected native import and unchanged immutable fixture")
if __name__=="__main__":
    import sys
    qualify(Path(sys.argv[1]))
