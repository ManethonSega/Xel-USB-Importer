"""Integrity checks for the disposable offline supervisor staging step."""
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

from lab_run225_offline_host import stage_sources, package_inputs, docker_command


class OfflineHostTests(unittest.TestCase):
    def setUp(self):
        area=tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root=Path(area.name)
        self.files={'__init__.py':b'', 'generation_controller.py':b'supervisor\n', 'static/app.js':b'js'}
        self.payload=b''.join(len(data).to_bytes(8,'big')+data for data in self.files.values())

    def test_packaged_marker_only_accepts_pinned_image_and_no_device(self):
        from xel_importer.ntfs_probe import offline_command
        from xel_importer.native_reader import Slice
        from xel_importer.devices import SourceDenied
        with self.assertRaises(SourceDenied):offline_command('latest',4096,Slice(0,4096))
        cmd=offline_command('sha256:'+'1'*64,4096,Slice(0,4096))
        for flag,value in (('--network','none'),('--pull','never'),('--cap-drop','ALL'),('--user','65534:65534')):
            self.assertEqual(cmd[cmd.index(flag)+1],value)
        self.assertIn('--read-only',cmd)
        self.assertFalse({'--privileged','--device','--mount','-v','--volume'}.intersection(cmd))

    def test_exact_host_sources_and_no_network_or_devices(self):
        stage_sources(self.root,self.files,self.payload)
        for key,data in self.files.items():
            dest=self.root/'xel_importer'/key
            self.assertEqual(dest.read_bytes(),data)
            self.assertFalse(dest.stat().st_mode&0o222)
        with self.assertRaises(FileExistsError):stage_sources(self.root,self.files,self.payload)
        cmd=docker_command('sha256:'+'1'*64,list(self.files))
        for flag,value in (('--network','none'),('--pull','never'),('--cap-drop','ALL')):
            self.assertEqual(cmd[cmd.index(flag)+1],value)
        self.assertIn('--read-only',cmd)
        for tool in ('xel-fs-reader','rsync','blkid'):
            self.assertIn(tool,cmd[cmd.index('-c')+1])
        self.assertFalse({'--privileged','--device','--mount','-v','--volume'}.intersection(cmd))
        with self.assertRaises(ValueError):docker_command('some-tag',list(self.files))
        self.assertTrue({'generation_control.py','generation_controller.py','generation_journal.py',
                         'dplus_mounted.py','mount_worker.py','c_authority.py','static/index.html'}<=package_inputs().keys())

    def test_roundtrip_export_without_checkout_imports(self):
        from lab_run225_offline_host import EXPORT,ROOT
        files=package_inputs()
        script=EXPORT.replace('/opt/xel-importer/xel_importer',str(ROOT/'xel_importer'))
        raw=subprocess.check_output([sys.executable,'-I','-B','-c',script,*files])
        stage_sources(self.root,files,raw)
        check="""from pathlib import Path
from xel_importer import generation_controller, dplus_mounted, mount_worker, c_authority
for module in (generation_controller,dplus_mounted,mount_worker,c_authority):
    assert Path(module.__file__).resolve().parent==Path.cwd()/'xel_importer'
"""
        subprocess.run([sys.executable,'-E','-B','-c',check],cwd=self.root,check=True)
        for payload in (raw[:-1],raw[:8]+bytes([raw[8]^1])+raw[9:]):
            with self.assertRaises(ValueError):stage_sources(self.root,payload=payload,expected=files)

    def test_missing_extra_or_changed_module_is_rejected_before_staging(self):
        for changed in (self.payload[:-1],self.payload+b'!',b'!'+self.payload[1:]):
            with self.assertRaises(ValueError):stage_sources(self.root,self.files,changed)
            self.assertFalse((self.root/'xel_importer').exists())
        for unsafe in ('../escape.py','/tmp/escape.py','static/../app.js','extra/deep.py','not-code.txt'):
            with self.assertRaises(ValueError):stage_sources(self.root,{unsafe:b'x'},b'x')
            self.assertFalse((self.root/'xel_importer').exists())
