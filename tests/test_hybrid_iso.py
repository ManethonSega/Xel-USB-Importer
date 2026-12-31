"""Run 23H-R: distinguish a whole-disk ISO tree from its hybrid boot partitions.

Use disposable data only. This is a representative layout, not a reconstruction
of an owner's USB stick. Both the direct reader and saved archive must expose
the real directory record and bytes, not just list the partition boundaries.
"""
import base64
import os
from pathlib import Path
import shutil
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

from fastapi.testclient import TestClient

from xel_importer import auth, managed_usb as usb
from xel_importer.app import create_app
from xel_importer.c_client import QualificationReader


PAYLOAD = b"Hello from the ISO tree, not the USB boot partitions.\n"


def hybrid_iso():
    """Generate an ISO 9660 tree with mirrored GPTs and a hybrid protective MBR."""
    block = 2048
    sectors = 2048  # GPT sector units are 512 bytes.
    image = bytearray(sectors * 512)

    def put(offset, data):
        image[offset:offset+len(data)] = data

    def both(value, width=4):
        return value.to_bytes(width, "little") + value.to_bytes(width, "big")

    def record(name, extent, size=block, directory=True):
        # ECMA-119 directory records pad an even-length identifier with one byte.
        suffix = name + (b"\0" if len(name) % 2 == 0 else b"")
        return (bytes((33+len(suffix), 0)) + both(extent) + both(size)
                + bytes((126, 12, 31, 12, 0, 0, 0, 2 if directory else 0, 0, 0))
                + both(1, 2) + bytes((len(name),)) + suffix)

    pvd = block * 16
    put(pvd, b"\x01CD001\x01\0" + b"XEL".ljust(32) + b"HYBRID".ljust(32))
    put(pvd+80, both(160))
    put(pvd+120, both(1, 2) + both(1, 2) + both(block, 2))
    for endian, loc in (("<", 18), (">", 19)):
        table = (struct.pack(endian+"BBIH", 1, 0, 20, 1) + b"\0\0"
                 + struct.pack(endian+"BBIH", 4, 0, 21, 1) + b"DOCS")
        put(block*loc, table)
    put(pvd+132, both(len(table)) + struct.pack("<II", 18, 0) + struct.pack(">II", 19, 0))
    put(pvd+156, record(b"\x00", 20))
    put(pvd+190, b" " * (813-190))
    put(pvd+813, (b"2026123112000000\x00" * 2) + (b"0"*16+b"\x00") * 2 + b"\x01")
    put(17*block, b"\xffCD001\x01")
    put(20*block, record(b"\0", 20) + record(b"\1", 20) + record(b"DOCS", 21))
    put(21*block, record(b"\0", 21) + record(b"\1", 20)
        + record(b"HELLO.TXT;1", 22, len(PAYLOAD), False))
    put(22*block, PAYLOAD)

    # No partition *starts* at the ISO filesystem. The MBR mirrors one GPT entry.
    put(446, struct.pack("<B3xB3xII", 0, 0xee, 1, 0xffffffff))
    put(462, struct.pack("<B3xB3xII", 0, 0xef, 768, 128))
    put(510, b"\x55\xaa")
    entries = bytearray(128 * 128)
    for n, start in enumerate((640, 768, 896, 1024)):
        struct.pack_into("<16s16sQQ", entries, n*128,
                         bytes.fromhex("28732ac11ff8d211ba4b00a0c93ec93b"),
                         bytes([n+1])*16, start, start+127)
    for cur, alt, lba in ((1, sectors-1, 2), (sectors-1, 1, sectors-33)):
        header = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 0x10000, 92,
                                       0, 0, cur, alt, 34, sectors-34, b"X"*16, lba,
                                       128, 128, zlib.crc32(entries)))
        struct.pack_into("<I", header, 16, zlib.crc32(header))
        put(512*cur, header)
        put(512*lba, entries)
    return bytes(image)


@unittest.skipUnless(shutil.which("xel-fs-reader"), "requires the packaged native reader")
class HybridBrowser(unittest.TestCase):
    def exercise(self, method, *, saved):
        data = hybrid_iso()
        origin = "https://testserver"
        device = dict(connection="a"*32, eligible=True, read_only=True, model="Hybrid",
                      sector=512, bytes=len(data), port="4", observation="e"*64, medium="one")
        sources = [] if saved else [device]

        def channel(item, active):
            self.assertFalse(saved, "Archive attempted to read a disconnected source")
            stream = object.__new__(QualificationReader)
            stream.record = SimpleNamespace(size=len(data), sector=512)
            stream.read = lambda start, n: data[start:start+n]
            stream.check = lambda: self.assertTrue(active())
            stream.close = lambda: True
            return stream

        def status():
            return dict(state="docker-hotplug" if method == "D+" else "disposable-qualification",
                        sources=sources)

        with (tempfile.TemporaryDirectory() as work,
              patch.dict(os.environ, XEL_MANAGED_USB="1"),
              patch.object(usb.c_authority, "admin_status", side_effect=status),
              patch.object(usb, "channel", side_effect=channel)):
            output = Path(work)/"output"
            output.mkdir()
            st = output.stat()
            app = create_app(Path(work)/"state", method, origin)
            with app.state.db.connect() as c:
                c.execute("INSERT INTO users VALUES (1,'xel',?)", (auth.password_hash("fixture-login"),))
                c.execute("INSERT INTO user_roles VALUES (1,'admin')")
                c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",
                          (str(output), st.st_dev, st.st_ino))
                c.execute("INSERT INTO root_grants VALUES(1,'archive')")
                c.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")

            headers = {"origin": origin, "x-xel-request": "1"}
            with TestClient(app, base_url=origin, headers=headers) as client:
                def post(path, **body):
                    response = client.post(path, json=body)
                    self.assertEqual(response.status_code, 200, response.text[:500])
                    return response.json()

                if saved:
                    image = output/"old.img"
                    image.write_bytes(data)
                    job, key = app.state.archives.queue_register(1, "archive", [], image.name, "Old image", [], 512)
                    app.state.archives.run_catalog(job)
                    self.assertEqual(client.get("/api/usb").json()["devices"], [])
                    prefix = "/api/images/"+key
                    listing = client.get(prefix+"/inspect").json()
                    self.assertTrue(listing.get("supported"), listing)
                    files = [e for e in listing["entries"] if e["path"][-2:] == ["DOCS", "HELLO.TXT"]]
                    self.assertEqual(len(files), 1, listing["entries"])
                    preview = post(prefix+"/preview", mode="extract", entry=files[0]["id"])
                    self.assertEqual(base64.b64decode(preview["data"]), PAYLOAD)
                    self.assertEqual(image.read_bytes(), data)
                else:
                    def operation(action, parts):
                        return post("/api/usb", action=action, parts=parts, connection=device["connection"])
                    roots = operation("browse", [])["rows"]
                    dirs = []
                    for root in roots:
                        if root["kind"] == "directory":
                            dirs.extend(e["path"] for e in operation("browse", root["path"])["rows"]
                                        if e["path"][-1] == "DOCS")
                    self.assertEqual(len(dirs), 1, roots)
                    target = dirs[0]+["HELLO.TXT"]
                    self.assertIn(target, [e["path"] for e in operation("browse", dirs[0])["rows"]])
                    self.assertEqual(base64.b64decode(operation("preview", target)["content"]), PAYLOAD)
                    self.assertEqual(list(output.iterdir()), [], "Browsing should not create an image")

    def test_direct_usb_f15(self):
        for method in ("C", "D+"):
            with self.subTest(method=method):
                self.exercise(method, saved=False)

    def test_registered_image_f02(self):
        for method in ("C", "D+"):
            with self.subTest(method=method):
                self.exercise(method, saved=True)
