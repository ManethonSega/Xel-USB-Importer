"""Run 21 QEMU/libguestfs and libyal candidate decisions."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import format_candidates
from xel_importer.devices import SourceDenied


class Run21FormatCandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)

    def _fd(self,data=b"fixture"):
        path=self.base/("f"+str(len(list(self.base.iterdir()))));path.write_bytes(data)
        fd=os.open(path,os.O_RDONLY);self.addCleanup(os.close,fd);return fd

    def test_qemu_rejects_backing_encryption_and_unknown_formats(self):
        fd=self._fd()
        def result(value):
            with patch.dict(os.environ,{"XEL_RUN21_SYNTHETIC_FORMAT_LAB":"1"}),patch.object(format_candidates,"checked_tool",return_value="/usr/bin/qemu-img"),patch.object(format_candidates.native_process,"run",return_value=json.dumps(value).encode()):
                return format_candidates.qemu_info(fd,self.base,lambda:True)
        self.assertEqual(result({"format":"vhdx","virtual-size":4096})["decision"],"synthetic-metadata-only-not-adopted")
        for value in ({"format":"qcow2","virtual-size":4096,"backing-filename":"/etc/passwd"},
                      {"format":"qcow2","virtual-size":4096,"format-specific":{"data":{"encrypted":True}}},
                      {"format":"raw","virtual-size":4096}):
            with self.assertRaises(SourceDenied):result(value)

    def test_libyal_fixed_command_and_decision_matrix(self):
        fd=self._fd();calls=[]
        def worker(argv,*args,**kwargs):calls.append(argv);return b"qualified metadata"
        with patch.dict(os.environ,{"XEL_RUN21_SYNTHETIC_FORMAT_LAB":"1"}),patch.object(format_candidates,"checked_tool",side_effect=lambda n:"/usr/bin/"+n),patch.object(format_candidates.native_process,"run",side_effect=worker):
            result=format_candidates.libyal_info("ewfinfo",fd,self.base,lambda:True)
        self.assertEqual(calls[0],["/usr/bin/ewfinfo",f"/proc/self/fd/{fd}"])
        self.assertEqual(result["decision"],"candidate-interface-only-not-format-qualified")
        self.assertEqual(format_candidates.decisions()["libbde"]["status"],"rejected-for-runtime-adoption")

    @unittest.skipUnless(shutil.which("qemu-img"),"qemu-img unavailable")
    def test_actual_vhdx_metadata_probe(self):
        path=self.base/"sample.vhdx"
        subprocess.run(["qemu-img","create","-q","-f","vhdx",str(path),"8M"],check=True,timeout=20)
        fd=os.open(path,os.O_RDONLY);self.addCleanup(os.close,fd)
        with patch.dict(os.environ,{"XEL_RUN21_SYNTHETIC_FORMAT_LAB":"1"}):result=format_candidates.qemu_info(fd,self.base,lambda:True)
        self.assertEqual(result["format"],"vhdx")


if __name__=="__main__":unittest.main()
