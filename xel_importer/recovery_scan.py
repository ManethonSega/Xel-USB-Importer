"""Read-only, resumable signature search on authorized saved images.

Each match is a contiguous candidate, never a statement about deletion or
playability. Only the server records ranges. Clients can request IDs only.
"""
import base64
import json
import re
import threading
import time

from . import native_reader
from .importer import ImportDenied

STEP = 16 * 1024**2
BLOCK = 1024**2
MAX_FILE = 64 * 1024**2
LIMIT = 4096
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


def advance(reader, state, size):
    """One bounded batch. Carry open headers and process split tokens once."""
    pos = state["offset"]
    target = min(size, pos + STEP)
    pending = state["pending"]
    found = state["entries"]
    while pos < target:
        start = max(0, pos - OVERLAP)
        stop = min(target, start + BLOCK)
        buf = read(reader, start, stop-start)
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
                if 12 < length <= MAX_FILE and left + length <= size:
                    ext = {b"WAVE":"wav", b"AVI ":"avi", b"WEBP":"webp"}[raw[8:]]
                    found.append(match(ext, left, left + length))
            else:
                for kind, (head, tail) in PAIRS.items():
                    if raw == head or (kind == "gif" and raw == b"GIF87a"):
                        pending[kind] = left
                    elif raw == tail and kind in pending:
                        offset = pending.pop(kind)
                        if len(head)+len(tail) < right-offset <= MAX_FILE:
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


def selected(engine, uid, image, ids):
    engine._check_saved(uid, image)
    entries = load(engine, image)["entries"]
    wanted = set(ids or [])
    result = [e for e in entries if e["id"] in wanted]
    if not result or len(result) != len(wanted):
        raise ImportDenied("Choose known signature results from this saved image")
    return result


class ScanService:
    """One interactive stream, sharing the job manager's slot and image lock."""
    def __init__(self, engine, jobs):
        self.engine, self.jobs = engine, jobs
        self.lock = threading.Lock()
        self.thread = None
        self.active = None
        self.stop = threading.Event()
        self.errors = {}

    def shutdown(self):
        self.stop.set()
        if self.thread:
            self.thread.join()

    def request(self, uid, key, action):
        image = self.engine.image(uid, key)
        self.engine._check_saved(uid, image)
        with self.lock:
            state = load(self.engine, image)
            if action == "start" and state["offset"] < image["size"] and not state["limited"]:
                if self.active and self.active != key:
                    raise ImportDenied("Another signature search is active. Pause it first.")
                if not self.active:
                    self.errors.pop(key, None)
                    self.stop.clear()
                    self.active = key
                    self.thread = threading.Thread(target=self.worker, args=(uid, image), daemon=True)
                    self.thread.start()
            elif action == "pause" and self.active == key:
                self.stop.set()
            state.pop("pending")
            return dict(state, running=self.active == key, error=self.errors.get(key),
                        size=image["size"], sector=image["sector"])

    def worker(self, uid, image):
        key = image["id"]
        try:
            with self.jobs.large_preview(key, scanning=True), self.engine._saved_reader(uid, image) as reader:
                state = load(self.engine, image)
                while state["offset"] < image["size"] and not state["limited"] and not self.stop.is_set():
                    then = time.monotonic()
                    advance(reader, state, image["size"])
                    if not reader.authorized():
                        raise ImportDenied("Source access changed")
                    state["elapsed"] += time.monotonic() - then
                    with self.engine.db.connect() as conn:
                        conn.execute("INSERT OR REPLACE INTO recovery_scans VALUES(?,?,?,?)",
                                     (key, image["hash"], json.dumps(state), time.time()))
        except Exception as exc:
            with self.lock:
                self.errors[key] = str(exc) if isinstance(exc, ImportDenied) else "Read failed. Check image integrity and access."
        finally:
            with self.lock:
                self.active = None


def preview(engine, uid, key, mode, entry_id, offset):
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
            length = min(PREVIEW if offset == 0 else 512, total-offset)
            if mode == "carve" or fixture:
                payload = read(reader, entry["offset"]+offset, length)
            else:
                options={"attribute_id":entry["attribute_id"]} if "attribute_id" in entry else {}
                payload = reader.read(entry["volume"], entry.get("native_path", entry["path"][1:]),
                                      offset, length, deleted=entry["deleted"], **options)
        if not reader.authorized():
            raise ImportDenied("Access changed")
        return {"bytes": total, "offset": offset, "data": base64.b64encode(payload).decode("ascii")}
