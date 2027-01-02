"""Use the installed PhotoRec on a generated raw image, with an independent control."""
import base64
import hashlib
import io
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave
import zipfile

from xel_importer import native_recovery as native, recovery_scan


def samples():
    pixels = bytes(range(256)) * 48
    header = struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, 64, 64, 1, 24, 0, len(pixels), 0, 0, 0, 0)
    audio = io.BytesIO()
    with wave.open(audio, "wb") as stream:
        stream.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
        stream.writeframes(bytes(range(128)) * 80)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as stream:
        stream.writestr(zipfile.ZipInfo("acme.txt"), b"ABC123" * 200)
    return {".bmp": header + info + pixels, ".wav": audio.getvalue(), ".zip": archive.getvalue()}


@unittest.skipUnless(shutil.which("photorec"), "PhotoRec is not installed")
class WholeSource(unittest.TestCase):
    def test_command_to_catalog(self):
        files = samples()
        image = bytes(1024**2) + b"".join(v.ljust(1024**2, b"\0") for v in files.values())
        exe = shutil.which("photorec")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / "job"
            control, work = job / "control", job / "out"
            control.mkdir(parents=True)
            work.mkdir()
            source = job / "input.dd"
            source.write_bytes(image)
            source.chmod(0o400)

            def carve(argv, folder):
                subprocess.run(argv, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE, timeout=30, check=True,
                               env=dict(os.environ, HOME=str(folder), TERM="xterm"))
                self.assertEqual(source.read_bytes(), image)
                return {p.suffix: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in folder.glob("carved.*/*") if p.name != "report.xml"}

            expected = {ext: hashlib.sha256(v).hexdigest() for ext, v in files.items()}
            fixed = "partition_none,options,keep_corrupted_file_no,fileopt,everything,enable,wholespace,search"
            if native.supports_mail(exe):
                fixed=fixed.replace("enable,wholespace","enable,dovecot,disable,wholespace")
            direct = carve([exe, "/log", "/d", str(control / "carved"), "/cmd", str(source), fixed], control)
            self.assertEqual(direct, expected)

            # Capture just the production CLI arguments. This test exercises the
            # binary and ingestion. The packaged job separately tests isolation.
            with (patch.object(native, "_stage", return_value=root),
                  patch.object(native, "tool", return_value=exe),
                  patch.object(native, "_landlock"), patch.object(native, "_seccomp"),
                  patch.object(native.resource, "setrlimit"), patch.object(native.os, "execv") as launch):
                native._child("photorec", source, work, "whole")
            launch.assert_called_once()
            argv = launch.call_args.args[1]
            self.assertEqual(carve(argv, work), direct)
            rows = []
            rows.extend(native._outputs(work, "whole", on_batch=rows.extend))
            state = recovery_scan.native_scan_state(rows, "whole", 0, len(image))
            self.assertEqual(len(state["entries"]), len(files))
            for entry in state["entries"]:
                ext = Path(entry["path"][-1]).suffix
                self.assertEqual(entry["sha256"], expected[ext])
                self.assertEqual(base64.b64decode(state["native_payloads"][entry["id"]]), files[ext])
