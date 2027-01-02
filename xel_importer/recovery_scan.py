"""Read-only, resumable signature search on authorized saved images.

Each match is a contiguous candidate, never a statement about deletion or
playability. Only the server records ranges. Clients can request IDs only.
"""
import base64
import hashlib
import json
import re
import shutil
import threading
import time

from . import recovery_data, verified_image, native_reader, native_recovery, storage, unearth_recovery
from .importer import ImportDenied
from .devices import SourceDenied

STEP = 16 * 1024**2
BLOCK = 1024**2
PAGE = 500
LIMIT = 4096  # maximum inserts per transaction, never a lifetime cap
PREVIEW = 512 * 1024
PAIRS = {
    "png": (b"\x89PNG\r\n\x1a\n", b"IEND\xaeB\x60\x82"),
    "jpg": (b"\xff\xd8\xff", b"\xff\xd9"),
    "pdf": (b"%PDF-", b"%%EOF"),
    "gif": (b"GIF89a", b"\x00\x3b"),
}
TOKENS = re.compile(b"|".join(re.escape(token) for pair in PAIRS.values() for token in pair)
                    + rb"|GIF87a|RIFF....(?:WAVE|AVI |WEBP)", re.S)
OVERLAP = 12
_ZERO = bytes(BLOCK)


def read(reader, offset, length):
    if not reader.authorized():
        raise ImportDenied("Source permission changed")
    data = native_reader._pread(reader.fd, length, offset)
    if len(data) != length or not reader.authorized():
        raise ImportDenied("Saved image read interrupted")
    return data


def match(kind, start, end):
    return {"id": f"carve-{start:x}-{end:x}-{kind}", "offset": start,
            "bytes": end-start, "kind": "file", "deleted": False,
            "reconstructed": True, "mtime_ns": None,
            "path": [f"found-{start:012x}.{kind}"],
            "note": f"Signature at byte {start}. Original path, deletion and completeness unknown."}


def advance(reader, state, size, *, read_range=None, window_end=None):
    """One bounded batch. Carry open headers and process split tokens once."""
    pos = state["offset"]
    target = min(size, pos + STEP, size if window_end is None else window_end)
    pending = state["pending"]
    found = state["entries"]
    while pos < target:
        start = max(0, pos - OVERLAP)
        stop = min(target, start + BLOCK)
        buf = read_range(start, stop-start) if read_range else read(reader, start, stop-start)
        # Empty sectors contain no complete token. Include the overlap in
        # the check so a boundary-spanning token is never discarded.
        if len(buf)==BLOCK and buf == _ZERO:
            pos = stop
            continue
        # Limit token processing on dense or malformed data.
        for count, token in enumerate(TOKENS.finditer(buf)):
            if count > 32768:
                raise ImportDenied("Excessive signatures in one block. Earlier checkpoints retained.")
            left, right = start + token.start(), start + token.end()
            if right <= pos:
                continue
            raw = token.group()
            if raw.startswith(b"RIFF"):
                length = int.from_bytes(raw[4:8], "little") + 8
                if 12 < length and left + length <= size:
                    ext = {b"WAVE":"wav", b"AVI ":"avi", b"WEBP":"webp"}[raw[8:]]
                    found.append(match(ext, left, left + length))
            else:
                for kind, (head, tail) in PAIRS.items():
                    if raw == head or (kind == "gif" and raw == b"GIF87a"):
                        pending[kind] = left
                    elif raw == tail and kind in pending:
                        offset = pending.pop(kind)
                        if len(head)+len(tail) < right-offset:
                            found.append(match(kind, offset, right))
            if len(found) >= LIMIT:
                state["offset"] = right
                state["limited"] = True
                return
        pos = stop
    state["offset"] = target


def load(engine, image):
    with engine.db.connect() as conn:
        row = conn.execute("SELECT payload FROM recovery_scans WHERE image_id=? AND digest=?",
                           (image["id"], image["hash"])).fetchone()
    return json.loads(row[0]) if row else dict(offset=0, entries=[], pending={}, limited=False, elapsed=0)


def _page(engine, image, state, page=0, ids=None):
    if not state.get("paged"):
        return state["entries"]
    base = (image["id"], image["hash"])
    sql = "SELECT payload FROM scan_matches WHERE image_id=? AND digest=?"
    with engine.db.connect() as conn:
        if ids is None:
            rows = conn.execute(sql+" AND ordinal>=? AND ordinal<? ORDER BY ordinal",
                                (*base,page*PAGE,min(state["total"],(page+1)*PAGE)))
            return [json.loads(row[0]) for row in rows]
        result = []
        # Preserve on-disk order for a stable recovery binding.
        keys = sorted(set(ids))
        for start in range(0,len(keys),PAGE):
            batch = keys[start:start+PAGE]
            placeholders = ",".join("?"*len(batch))
            rows = conn.execute(sql.replace("SELECT payload","SELECT ordinal,payload")+
                                f" AND entry_id IN ({placeholders}) AND ordinal<?",
                                (*base,*batch,state["total"]))
            result.extend((row[0],json.loads(row[1])) for row in rows)
        return [entry for _,entry in sorted(result)]


def _checkpoint(conn,image,state):
    # The matches, pending headers and resume cursor commit together.
    matches = state["entries"]
    first = state.get("total",0)
    conn.executemany("INSERT INTO scan_matches VALUES(?,?,?,?,?)",
        ((image["id"],image["hash"],first+n,e["id"],json.dumps(e)) for n,e in enumerate(matches)))
    state.update(paged=True,total=first+len(matches),entries=[],limited=False,
                 candidate_bytes=state.get("candidate_bytes",0)+sum(e["bytes"] for e in matches))


def selected(engine, uid, image, ids):
    engine._check_saved(uid, image)
    state=load(engine,image)
    if state.get("backend")==unearth_recovery.BACKEND:
        if not unearth_recovery.available():
            raise ImportDenied("Experimental pinned Unearth worker is unavailable")
        if state.get("native_mode")!="ext4" or state.get("offset")!=image["size"] or any(
                e.get("source_revision") not in unearth_recovery.READABLE_REVISIONS
                or e.get("candidate_engine")!=unearth_recovery.BACKEND or e.get("candidate_method") not in unearth_recovery.METHODS
                or e.get("candidate_policy")!=state.get("unearth_policy") or not e.get("candidate_policy")
                or type(e.get("candidate_inspection")) is not bool or e.get("candidate_inspection") is not state.get("unearth_inspection") for e in state["entries"]):
            raise ImportDenied("Unearth candidate revision or scan state changed; retained history is not eligible")
    wanted = set(ids or [])
    entries = _page(engine,image,state,ids=wanted)
    result = [e for e in entries if e["id"] in wanted]
    if not result or len(result) != len(wanted):
        raise ImportDenied("Choose known signature results from this saved image")
    return result


NATIVE_ACTIONS={"start-native-whole":"whole","start-native-free":"free","start-unearth":"ext4"}

def native_backend(mode):
    return unearth_recovery.BACKEND if mode=="ext4" else "photorec"

def native_scan_state(outputs,mode,elapsed,size):
    entries=[];payloads={};total=0
    for ext,data in outputs:
        if not native_recovery.candidate_suffix(ext) or not recovery_data.binary(data) or not data:
            raise ImportDenied("Invalid detached candidate")
        digest=hashlib.sha256(data).hexdigest();key="native-"+digest+ext
        if key in payloads:continue
        total+=len(data)
        entries.append({"id":key,"path":["found-"+digest+ext],"kind":"file","bytes":len(data),"reconstructed":True,
                        "deleted":False,"mtime_ns":None,"native_carved":True,"native_mode":mode,"sha256":digest,
                        "note":("Confined PhotoRec candidate; original path, location, deletion and integrity unknown. Identical output candidates deduplicated." + (" Exact contiguous occurrence in current matching FAT16 free extents; allocation history unknown." if mode=="free" else ""))})
        payloads[key]=recovery_data.encode(data,digest)
    return dict(offset=size,entries=entries,pending={},limited=False,elapsed=elapsed,backend="photorec",
                native_mode=mode,native_payloads=payloads)

def unearth_scan_state(outputs,elapsed,size,references=(),inspection=False):
    entries=[];payloads={};total=0
    references,inspection=unearth_recovery.options(references,inspection)
    config=unearth_recovery.policy(references,inspection)
    known={tuple(path.split("/")):(int(size),digest) for path,size,digest in (r.rsplit(":",2) for r in references)}
    for volume,path,data,method in outputs:
        if not recovery_data.binary(data) or not data or method not in unearth_recovery.METHODS:
            raise ImportDenied("Invalid detached Unearth candidate")
        digest=hashlib.sha256(data).hexdigest()
        if method=="metadata" and not inspection and recovery_data.nonzero(data):
            raise ImportDenied("Nonzero metadata inspection bytes require explicit opt-in")
        if method=="content-correlated" and known.get(tuple(path))!=(len(data),digest):
            raise ImportDenied("Unearth candidate does not match an independent reference")
        key="unearth-"+hashlib.sha256(json.dumps([config,volume,method,*path,digest],ensure_ascii=True).encode()).hexdigest()
        total+=len(data)
        if key in payloads:
            raise ImportDenied("Duplicate Unearth candidate identity")
        entries.append({"id":key,"path":[volume,"unearth-content-correlated" if method=="content-correlated" else "unearth-unverified",*path],"kind":"file",
                        "bytes":len(data),"reconstructed":method=="content-correlated","deleted":None if method=="content-correlated" else True,"mtime_ns":None,
                        "native_carved":True,"native_mode":"ext4","sha256":digest,
                        "candidate_engine":unearth_recovery.BACKEND,"source_revision":unearth_recovery.REVISION,
                        "candidate_method":method,"candidate_policy":config,"candidate_inspection":inspection,
                        "note":("Content-correlated unverified candidate; bytes match the supplied path, length and digest reference. Deletion history and reference authenticity remain unknown."
                                if method=="content-correlated" else
                                ("Explicit unverified metadata inspection bytes; may be overwritten. " if inspection else "Unverified metadata candidate containing only zero bytes. ")+
                                "Original path and integrity unverified. SHA-256 binds exported bytes only.")})
        payloads[key]=recovery_data.encode(data,digest)
    return dict(offset=size,entries=entries,pending={},limited=False,elapsed=elapsed,
                backend=unearth_recovery.BACKEND,native_mode="ext4",native_payloads=payloads,
                unearth_policy=config,
                unearth_inspection=inspection,unearth_reference_count=len(references),
                unearth_report_only=getattr(outputs,"report_only",0))


def native_payloads(engine,uid,image,entries):
    """Private, exact byte binding. Never return this mapping via scan API."""
    engine._check_saved(uid,image)
    state=load(engine,image);result={}
    if state.get("backend") not in ("photorec",unearth_recovery.BACKEND) or state["offset"]!=image["size"]:
        raise ImportDenied("Native candidate search is not complete")
    if state["backend"]!=native_backend(state.get("native_mode")):
        raise ImportDenied("Native candidate search is not complete")
    known={e["id"]:e for e in state["entries"]}
    total=0
    for entry in entries:
        if known.get(entry["id"])!=entry or not entry.get("native_carved") or entry.get("native_mode")!=state.get("native_mode"):
            raise ImportDenied("Native candidate selection changed")
        if state["backend"]==unearth_recovery.BACKEND and (entry.get("candidate_engine")!=unearth_recovery.BACKEND or entry.get("source_revision") not in unearth_recovery.READABLE_REVISIONS or entry.get("candidate_method") not in unearth_recovery.METHODS
                or not entry.get("candidate_policy") or entry.get("candidate_policy")!=state.get("unearth_policy")
                or entry.get("candidate_inspection") is not state.get("unearth_inspection")):
            raise ImportDenied("Unearth candidate revision changed; retained history is not eligible")
        try:
            stored=state["native_payloads"][entry["id"]]
            if isinstance(stored,dict) and stored=={"chunks":entry["sha256"]}:
                data=recovery_data.Blocks(engine.db,entry)
                data.verify(lambda:engine._check_saved(uid,image))
            else:data=base64.b64decode(stored,validate=True)
        except (KeyError,ValueError,TypeError) as exc:raise ImportDenied("Native candidate payload unavailable") from exc
        if state["backend"]==unearth_recovery.BACKEND and entry["candidate_method"]=="metadata" and entry.get("candidate_inspection") is not True and recovery_data.nonzero(data):
            raise ImportDenied("Nonzero metadata inspection bytes require explicit opt-in")
        total+=len(data)
        if len(data)!=entry["bytes"] or (not isinstance(data,recovery_data.Blocks) and
                hashlib.sha256(data).hexdigest()!=entry["sha256"]):
            raise ImportDenied("Native candidate bytes changed")
        result[entry["id"]]=data
    return result

def _free_domain(reader,size,*,header=None):
    # Only a single conventional, clean, mirrored FAT16 allocation map.
    if header is None:header=read(reader,0,512)
    if (header[510:512]!=b"\x55\xaa" or header[450] not in (0x06,0x0e) or
            header[446] not in (0,0x80) or any(header[462:510])):
        raise ImportDenied("Free-only PhotoRec requires a single supported MBR FAT16 partition")
    volumes=reader.inventory()
    start,count=(int.from_bytes(header[x:x+4],"little") for x in (454,458))
    if (len(volumes)!=1 or volumes[0].status!="readable" or volumes[0].filesystem!="fat16" or
            not start or not count or volumes[0].slice.start!=start*512 or
            volumes[0].slice.length!=count*512 or (start+count)*512>size):
        raise ImportDenied("No independently readable supported FAT16 free-space layout")
    return _fat16_map(reader,start,count)


def _photo_output(reader,data,geometry,mode,on_batch):
    def checked(batch):
        return _free_candidates(data,geometry,batch,reader.authorized) if geometry else batch
    opts={} if on_batch is None else dict(on_batch=lambda batch:on_batch(checked(batch)))
    inputs=_masked_free(data,geometry) if mode=='free' else data
    return checked(native_recovery.execute('photorec',inputs,mode,reader.authorized,**opts))


def volume_free_windows(reader,size,volume,*,on_batch=None):
    # A detached multi-volume window is never passed to the single-MBR worker.
    part=volume.slice
    if (volume.filesystem!='fat16' or volume.status!='readable' or
        part.start<0 or part.start%512 or part.length<=0 or part.length%512 or part.start+part.length>size):
        raise ImportDenied('No independently readable supported FAT16 free-space layout')
    _,free=_fat16_map(reader,part.start//512,part.length//512)
    for off,limit in _windows(part.length):
        start,end=part.start+off,part.start+limit
        spans=[(max(a,start)-start,min(b,end)-start) for a,b in free if a<end and b>start]
        if not spans:continue
        block=bytearray(end-start)
        for a,b in spans:block[a:b]=_window(reader,start+a,start+b)
        data=bytes(block)
        del block
        yield from _photo_output(reader,data,(0,spans),'whole',on_batch)


def _fat16_map(reader,start,count):
    bpb=read(reader,start*512,512)
    word=lambda x:int.from_bytes(bpb[x:x+2],"little")
    spc,reserved,fats,roots,fatlen=bpb[13],word(14),bpb[16],word(17),word(22)
    total=word(19) or int.from_bytes(bpb[32:36],"little")
    root_sectors=(roots*32+511)//512
    clusters=(total-reserved-2*fatlen-root_sectors)//max(spc,1)
    if (bpb[54:62]!=b"FAT16   " or bpb[510:512]!=b"\x55\xaa" or word(11)!=512 or
            not spc or spc&(spc-1) or spc>128 or not reserved or fats!=2 or not roots or
            not fatlen or fatlen*512>8*1024**2 or total!=count or not 4085<=clusters<=65524 or
            2*(clusters+2)>fatlen*512 or (word(19) and any(bpb[32:36]))):
        raise ImportDenied("Free-only FAT16 geometry is inconsistent")
    first=read(reader,(start+reserved)*512,fatlen*512)
    second=read(reader,(start+reserved+fatlen)*512,fatlen*512)
    if (first!=second or int.from_bytes(first[:2],"little")!=0xff00|bpb[21] or
            int.from_bytes(first[2:4],"little")&0xc000!=0xc000):
        raise ImportDenied("Free-only FAT16 requires matching clean allocation tables")
    # Independently restrict candidate bytes to contiguous free extents.
    # Matching FAT copies do not prove historical allocation or original
    # deletion; refuse malformed pointers and cycles, not guess a map.
    pointers=[int.from_bytes(first[2*n:2*n+2],"little") for n in range(2,clusters+2)]
    incoming=set()
    for value in pointers:
        if value==0 or value==0xfff7 or 0xfff8<=value<=0xffff:continue
        if not 2<=value<clusters+2 or pointers[value-2]==0 or value in incoming:
            raise ImportDenied("Free-only FAT16 has inconsistent allocation links")
        incoming.add(value)
    done=set()
    for n in range(2,clusters+2):
        chain=set()
        while n not in done and 2<=n<clusters+2:
            if n in chain:raise ImportDenied("Free-only FAT16 allocation loop")
            chain.add(n);n=pointers[n-2]
        done.update(chain)
    data_start=(start+reserved+2*fatlen+root_sectors)*512
    spans=[];length=spc*512
    for n,value in enumerate(pointers):
        if value:continue
        begin=data_start+n*length
        if spans and spans[-1][1]==begin:spans[-1]=(spans[-1][0],begin+length)
        else:spans.append((begin,begin+length))
    return data_start,spans

def _masked_free(data,geometry):
    # Keep only FAT/MBR metadata needed by PhotoRec and exact free data
    # clusters. No allocated file payload or outside-partition tail.
    data_start,spans=geometry
    masked=bytearray(len(data));masked[:data_start]=data[:data_start]
    for begin,end in spans:masked[begin:end]=data[begin:end]
    return bytes(masked)

def _free_candidates(data,geometry,outputs,authorized=lambda:True):
    # Never publish a reconstructed output unless an independent byte-exact
    # occurrence exists wholly inside a contiguous FAT-marked free extent.
    # Offsets and original allocation/deletion history are still unknown.
    _,spans=geometry
    result=[]
    for ext,payload in outputs:
        if not authorized():raise ImportDenied("Saved image authorization changed")
        for begin,end in spans:
            if end-begin<len(payload):continue
            if data.find(payload,begin,end)>=0:
                result.append((ext,payload));break
    return result

def _windows(size):
    # Window overlap is an I/O choice. The workspace tracks longer signature ranges across cuts.
    width = native_recovery.MAX_INPUT
    step = width-native_recovery.MAX_OUTPUT
    for start in range(0,size,step):
        yield start,min(size,start+width)
        if start+width>=size:
            break


def _window(reader,start,end):
    return b"".join(read(reader,p,min(BLOCK,end-p)) for p in range(start,end,BLOCK))


def photo_windows(reader,size,geometry,*,on_batch=None):
    """Keep the original single-volume path for small images. Never pass an FD."""
    if size<=native_recovery.MAX_INPUT:
        data = _window(reader,0,size)
        yield from _photo_output(reader,data,geometry,"free" if geometry else "whole",on_batch)
        return
    for start,end in _windows(size):
        if not reader.authorized():
            raise ImportDenied("Saved image authorization changed")
        if geometry:
            # Detached subranges carry no partition table. Supply only verified
            # free bytes, with zero padding to retain sector alignment.
            spans = [(max(a,start)-start,min(b,end)-start)
                     for a,b in geometry[1] if a<end and b>start]
            if not spans:
                continue
            block = bytearray(end-start)
            for a,b in spans:
                block[a:b] = _window(reader,start+a,start+b)
            data = bytes(block)
            del block
        else:
            data = _window(reader,start,end)
        yield from _photo_output(reader,data,(0,spans) if geometry else None,"whole",on_batch)
        del data


def _lost_layout(reader,size):
    if size<=native_recovery.MAX_INPUT:
        log=native_recovery.execute("testdisk",_window(reader,0,size),"layout",reader.authorized)
        return native_recovery.fat16_layout(log,size//512)
    # Search all sectors for exactly one recognizable FAT16 boot record.
    # Require TestDisk to confirm it in a detached window and TSK to open
    # the original verified slice. Never infer a partition from a partial hit.
    candidate=None
    for base in range(0,size,BLOCK):
        block=read(reader,base,min(BLOCK,size-base))
        for hit in re.finditer(b"FAT16   ",block):
            pos=hit.start()-54
            if pos<0 or pos%512 or block[pos+510:pos+512]!=b"\x55\xaa":
                continue
            count=int.from_bytes(block[pos+19:pos+21],"little") or int.from_bytes(block[pos+32:pos+36],"little")
            if candidate is not None or not count or base+pos+count*512>size:
                raise SourceDenied("Ambiguous or incomplete FAT16 layout")
            candidate=(base+pos,count)
    if candidate is None:
        raise SourceDenied("No recognizable lost FAT16 layout")
    offset,count=candidate
    start=max(0,offset-32*512)
    end=min(size,start+native_recovery.MAX_INPUT)
    if offset+count*512>end:
        raise SourceDenied("Lost FAT16 partition does not fit the confined TestDisk window")
    log=native_recovery.execute("testdisk",_window(reader,start,end),"layout",reader.authorized)
    relative,sectors=native_recovery.fat16_layout(log,(end-start)//512)
    if start+relative*512!=offset or sectors!=count:
        raise SourceDenied("TestDisk disagrees with saved FAT16 geometry")
    return offset//512,count


def saved_layout(engine,image,conn=None):
    if conn is None:
        with engine.db.connect() as current:return saved_layout(engine,image,current)
    row=conn.execute("SELECT json_extract(payload,'$.layout') FROM recovery_scans WHERE image_id=? AND digest=?",
                     (image["id"],image["hash"])).fetchone()
    return json.loads(row[0]) if row and row[0] else None

def discover_layout(engine,jobs,uid,image,*,reserved=False):
    if image["sector"]!=512 or not native_recovery.available():
        raise ImportDenied("Lost partition discovery requires the confined bounded 512-byte-sector saved-image worker")
    grant=json.dumps(storage.granted_root(engine.db,uid,image["root_id"]),sort_keys=True)
    def live():return json.dumps(storage.granted_root(engine.db,uid,image["root_id"]),sort_keys=True)==grant
    from contextlib import nullcontext
    with (nullcontext() if reserved else jobs.large_preview(image["id"],scanning=True)),engine._saved_reader(uid,image,live) as reader:
        # Never reinterpret a valid existing layout or a readable superfloppy.
        if getattr(reader,"recovered_slice",None):return saved_layout(engine,image)
        if native_reader.partitions(reader.fd,512)!=(native_reader.Slice(0,image["size"],512),) or any(v.status=="readable" for v in reader.inventory()):
            raise ImportDenied("Existing readable filesystem or recorded partition table; discovery withheld")
        header=read(reader,0,min(image["size"],2048))
        if (native_reader.flagged_volume(reader.fd,native_reader.Slice(0,image["size"],512)) or
                header[3:11] in (b"NTFS    ",b"EXFAT   ",b"-FVE-FS-") or header[:6]==b"LUKS\xba\xbe" or
                header[54:62] in (b"FAT12   ",b"FAT16   ") or header[82:90]==b"FAT32   " or
                header[1080:1082]==b"\x53\xef"):
            raise ImportDenied("Recognizable whole-volume filesystem; discovery withheld")
        try:
            start,count=_lost_layout(reader,image["size"])
            reader.use_recovered_slice(start,count)
            v,=reader.inventory()
            if v.status!="readable" or v.filesystem!="fat16":raise ImportDenied("Discovered FAT16 slice is not independently readable")
        except SourceDenied as exc:raise ImportDenied(str(exc)) from exc
        layout={"start_sector":start,"sectors":count,"sector_bytes":512,"filesystem":"fat16",
                "note":"Bounded TestDisk candidate independently readable by TSK; original partition table and completeness unknown."}
        if not reader.authorized():raise ImportDenied("Saved image authorization changed")
        with engine.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            storage.require_grant_snapshot(conn,uid,image["root_id"],grant)
            row=conn.execute("SELECT * FROM images WHERE id=? AND user_id=?",(image["id"],uid)).fetchone()
            if not row or engine._saved_binding(dict(row))!=engine._saved_binding(image):
                raise ImportDenied("Saved image record changed")
            prior=conn.execute("SELECT payload,digest FROM recovery_scans WHERE image_id=?",(image["id"],)).fetchone()
            if prior and prior["digest"]!=image["hash"]:raise ImportDenied("Earlier signature history retained")
            state=json.loads(prior["payload"]) if prior else dict(offset=0,entries=[],pending={},limited=False,elapsed=0)
            if state.get("layout") and state["layout"]!=layout:raise ImportDenied("Earlier recovered layout retained for review")
            state["layout"]=layout
            conn.execute("INSERT OR REPLACE INTO recovery_scans VALUES(?,?,?,?)",(image["id"],image["hash"],json.dumps(state),time.time()))
        return layout

class ScanService:
    """One interactive stream, sharing the job manager's slot and image lock."""
    def __init__(self, engine, jobs):
        self.engine, self.jobs = engine, jobs
        self.lock = threading.Lock()
        self.thread = None
        self.active = None
        self.stop = threading.Event()
        self.errors = {}
        self.native_attempts = {}
        self.unearth_attempts = {}

    def shutdown(self):
        self.stop.set()
        if self.thread:
            self.thread.join()

    def request(self, uid, key, action, *, references=(), inspection=False, page=0):
        if type(page) is not int or not 0<=page<2**53:
            raise ImportDenied("Invalid scan result page")
        if action=="start-unearth":
            references,inspection=unearth_recovery.options(references,inspection)
            policy=unearth_recovery.policy(references,inspection)
        elif references or inspection is not False:
            raise ImportDenied("Unearth options only apply to starting Unearth")
        else:policy=None
        image = self.engine.image(uid, key)
        grant=json.dumps(storage.granted_root(self.engine.db,uid,image["root_id"]),sort_keys=True)
        self.engine._check_saved(uid, image)
        with self.lock:
            state = load(self.engine, image)
            native=NATIVE_ACTIONS.get(action)
            if policy is not None:
                if self.active==key and self.unearth_attempts.get(key)!=policy:
                    raise ImportDenied("Conflicting active Unearth options")
                if state.get("backend")==unearth_recovery.BACKEND and state.get("unearth_policy")!=policy:
                    raise ImportDenied("Existing Unearth results are retained; options or revision cannot change")
            if action=="start" or native:
                previous=state.get("native_mode") if state.get("backend") in ("photorec",unearth_recovery.BACKEND) else None
                if self.active==key and self.native_attempts.get(key)!=native:
                    raise ImportDenied("Conflicting active signature search")
                if (state["offset"] or state["entries"] or state["limited"]) and previous!=native:
                    raise ImportDenied("Existing saved signature results are retained; choose their original search mode")
            if (action=="start" or native) and state["offset"]<image["size"]:
                if self.active and self.active!=key:raise ImportDenied("Another signature search is active. Stop it first.")
                if native and (state["offset"] or state["entries"]):
                    raise ImportDenied("Existing saved signature results are retained; cannot overwrite with another engine")
                if native=="ext4" and not unearth_recovery.available():
                    raise ImportDenied("Experimental pinned Unearth worker is unavailable")
                if native=="ext4":
                    from . import verified_image
                    if (image["sector"]!=512 or image["size"]>verified_image.MAX_SIZE
                            or (image["size"]>native_reader.MAX_IMAGE and self.engine._chunks(image,load=False) is None)):
                        raise ImportDenied("Unearth requires a verified saved image; queue verification to create the chunk manifest")
                elif native and (image["sector"]!=512 or not native_recovery.available()):
                    raise ImportDenied("Confined native recovery needs a bounded 512-byte-sector saved image and qualified private staging")
                if not self.active:
                    self.errors.pop(key,None)
                    self.stop.clear()
                    self.active=key
                    if policy is not None:self.unearth_attempts[key]=policy
                    if native:self.native_attempts[key]=native
                    else:self.native_attempts.pop(key,None)
                    self.thread=threading.Thread(target=self.native_worker if native else self.worker,
                                                 args=(uid,image,native,grant,references,inspection) if native else (uid,image,grant),daemon=True)
                    self.thread.start()
            elif action == "pause" and self.active == key:
                self.stop.set()
            if state.get("paged"):
                state["entries"] = _page(self.engine,image,state,page)
                state["page"] = page
                state["page_size"] = PAGE
            state.pop("pending")
            state.pop("native_payloads",None)
            if key in self.native_attempts and not state.get("backend"):
                state.update(backend=native_backend(self.native_attempts[key]),native_mode=self.native_attempts[key])
            return dict(state, running=self.active == key, error=self.errors.get(key),
                        size=image["size"], sector=image["sector"])

    def native_worker(self,uid,image,mode,grant,references=(),inspection=False):
        key=image["id"];started=time.monotonic()
        try:
            def live():
                return not self.stop.is_set() and json.dumps(storage.granted_root(self.engine.db,uid,image["root_id"]),sort_keys=True)==grant
            def check():
                if not live():raise ImportDenied("Saved image authorization changed")
            with recovery_data.storage(self.engine.db,check),self.jobs.large_preview(key,scanning=True),self.engine._saved_reader(uid,image,live) as reader:
                if mode=="ext4":
                    outputs=unearth_recovery.combined(reader,references=references,inspection=inspection)
                    value=unearth_scan_state(outputs,time.monotonic()-started,image["size"],references,inspection)
                else:
                    geometry=_free_domain(reader,image["size"]) if mode=="free" else None
                    outputs=photo_windows(reader,image["size"],geometry)
                    value=native_scan_state(outputs,mode,0,image["size"])
                    value["elapsed"]=time.monotonic()-started
                if not reader.authorized():raise ImportDenied("Native scan stopped or saved-image permission changed")
                encoded=json.dumps(value,separators=(",",":"))
                with self.engine.db.connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    storage.require_grant_snapshot(conn,uid,image["root_id"],grant)
                    row=conn.execute("SELECT * FROM images WHERE id=? AND user_id=?",(key,uid)).fetchone()
                    if self.stop.is_set() or not row or self.engine._saved_binding(dict(row))!=self.engine._saved_binding(image):
                        raise ImportDenied("Native scan stopped or saved image record changed")
                    prior=conn.execute("SELECT payload,digest FROM recovery_scans WHERE image_id=?",(key,)).fetchone()
                    if prior:
                        old=json.loads(prior["payload"])
                        if prior["digest"]!=image["hash"] or old.get("offset") or old.get("entries"):
                            raise ImportDenied("Existing signature history retained")
                        if "layout" in old:value["layout"]=old["layout"];encoded=json.dumps(value,separators=(",",":"))
                    conn.execute("INSERT OR REPLACE INTO recovery_scans VALUES(?,?,?,?)",(key,image["hash"],encoded,time.time()))
        except Exception as exc:
            with self.lock:
                self.errors[key]=str(exc) if isinstance(exc,(ImportDenied,SourceDenied,storage.StorageDenied)) else "Confined recovery failed; no unverified candidates published"
        finally:
            with self.lock:self.active=None

    def worker(self, uid, image, grant):
        key = image["id"]
        try:
            def live():return json.dumps(storage.granted_root(self.engine.db,uid,image["root_id"]),sort_keys=True)==grant
            with self.engine.db.worker_connections(), self.jobs.large_preview(key, scanning=True), self.engine._saved_reader(uid, image, live) as reader:
                state = load(self.engine, image)
                while state["offset"] < image["size"] and not self.stop.is_set():
                    prior_state=json.dumps(state,sort_keys=True)
                    then = time.monotonic()
                    state["limited"] = False
                    advance(reader, state, image["size"])
                    if not reader.authorized():
                        raise ImportDenied("Source access changed")
                    state["elapsed"] += time.monotonic() - then
                    # Leave headroom for active imports, journal and rollback.
                    # Rows include two indexes. A conservative 4 KiB per match
                    # covers the fixed signature metadata and its WAL pages.
                    if shutil.disk_usage(self.engine.db.state).free < 64*1024**2+4096*len(state["entries"]):
                        raise ImportDenied("Low space on application storage. Free space and resume the search.")
                    with self.engine.db.connect() as conn:
                        conn.execute("BEGIN IMMEDIATE")
                        storage.require_grant_snapshot(conn,uid,image["root_id"],grant)
                        row=conn.execute("SELECT * FROM images WHERE id=? AND user_id=?",(key,uid)).fetchone()
                        if not row or self.engine._saved_binding(dict(row))!=self.engine._saved_binding(image):
                            raise ImportDenied("Saved image record changed")
                        prior=conn.execute("SELECT digest,payload FROM recovery_scans WHERE image_id=?",(key,)).fetchone()
                        if prior and (prior["digest"]!=image["hash"] or json.dumps(json.loads(prior["payload"]),sort_keys=True)!=prior_state):
                            raise ImportDenied("Existing signature history changed; retained")
                        _checkpoint(conn,image,state)
                        conn.execute("INSERT OR REPLACE INTO recovery_scans VALUES(?,?,?,?)",
                                     (key, image["hash"], json.dumps(state), time.time()))
        except Exception as exc:
            with self.lock:
                self.errors[key] = str(exc) if isinstance(exc,(ImportDenied,storage.StorageDenied,SourceDenied)) else "Read failed. Check image integrity and access."
        finally:
            with self.lock:
                self.active = None


def preview(engine, uid, key, mode, entry_id, offset, *, consume=None):
    image = engine.image(uid, key)
    if mode not in ("disk", "carve", "extract", "metadata"):
        raise ImportDenied("Unsupported preview method")
    with engine._saved_reader(uid, image) as reader:
        if mode == "disk":
            length = min(512, image["size"]-offset)
            if offset < 0 or length <= 0:
                raise ImportDenied("Offset outside image")
            payload = read(reader, offset, length)
            total = image["size"]
        else:
            if mode == "carve":
                entry, = selected(engine, uid, image, [entry_id])
            else:
                from . import raw_fixture
                fixture = image["sector"] == 512 and raw_fixture.known_medium(image["hash"])
                if fixture:
                    inventory = raw_fixture.fixture_entries(raw_fixture.whole_disk(fixture))
                else:
                    _, inventory = engine._native_inventory(reader)
                entries = [e for e in inventory if e["kind"] == "file" and e["id"] == entry_id
                           and e["deleted"] == (mode == "metadata")]
                if len(entries) != 1:
                    raise ImportDenied("Choose an individual file")
                entry = entries[0]
            total = entry["bytes"]
            if offset < 0 or (offset and offset >= total):
                raise ImportDenied("Offset outside file")
            native=mode=="carve" and entry.get("native_carved")
            if native:
                if isinstance(reader.fd,verified_image.VerifiedImage):
                    reader.fd.verify_digest(image["hash"])
                data=native_payloads(engine,uid,image,[entry])[entry["id"]]
            def part(pos,n):
                if native:return data[pos:pos+n]
                if mode=="carve" or fixture:return read(reader,entry["offset"]+pos,n)
                options={"attribute_id":entry["attribute_id"]} if "attribute_id" in entry else {}
                return reader.read(entry["volume"],entry.get("native_path",entry["path"][1:]),
                                   pos,n,deleted=entry["deleted"],**options)
            if consume is not None:
                def blocks():
                    for pos in range(0,total,PREVIEW):
                        n=min(PREVIEW,total-pos)
                        block=part(pos,n)
                        if len(block)!=n or not reader.authorized():raise ImportDenied("Incomplete preview read")
                        yield block
                return consume(blocks())
            payload=part(offset,min(PREVIEW if offset%PREVIEW==0 else 512,total-offset))
        if not reader.authorized():
            raise ImportDenied("Access changed")
        return {"bytes": total, "offset": offset, "data": base64.b64encode(payload).decode("ascii")}
