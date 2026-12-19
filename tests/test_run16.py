"""Run 16 regression contracts: executable identity and offline source corpus."""
import hashlib
import os
from pathlib import Path
import tempfile
import sqlite3
import tomllib
import unittest
from unittest.mock import patch

from xel_importer import tool_engines, engine_identity, native_reader
from xel_importer.devices import SourceDenied
from deployment.standalone import qualify_dftt

ROOT=Path(__file__).resolve().parents[1]

class ToolIdentityTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.root=Path(d.name);self.binary=self.root/'ddrescue';self.binary.write_bytes(b'known executable');self.binary.chmod(0o700)
        self.manifest=self.root/'hashes';self.manifest.write_text(hashlib.sha256(self.binary.read_bytes()).hexdigest()+'  '+str(self.binary)+'\n')
        self.enterContext(patch.object(engine_identity,'TOOL_HASHES',self.manifest))
        self.enterContext(patch.dict(os.environ,{'XEL_REQUIRE_TOOL_MANIFEST':'1'}))
        self.enterContext(patch.object(engine_identity.shutil,'which',return_value=str(self.binary)))

    def test_exact_binary_and_digest_required(self):
        self.assertEqual(tool_engines.tool('ddrescue'),str(self.binary))
        self.binary.write_bytes(b'changed')
        with self.assertRaises(RuntimeError):tool_engines.tool('ddrescue')

    def test_shadowed_path_rejected_even_with_same_bytes(self):
        shadow=self.root/'other'/'ddrescue';shadow.parent.mkdir();shadow.write_bytes(self.binary.read_bytes());shadow.chmod(0o700)
        with patch.object(engine_identity.shutil,'which',return_value=str(shadow)):
            with self.assertRaises(RuntimeError):tool_engines.tool('ddrescue')

    def test_missing_and_malformed_manifest_refuse(self):
        self.manifest.write_text('broken\n')
        with self.assertRaises(RuntimeError):tool_engines.tool('ddrescue')
        self.manifest.unlink()
        with self.assertRaises(RuntimeError):tool_engines.tool('ddrescue')

    def test_duplicate_identity_refuses(self):
        self.manifest.write_text(self.manifest.read_text()*2)
        with self.assertRaises(RuntimeError):tool_engines.tool('ddrescue')

    def test_native_reader_denies_unrecorded_executable_before_launch(self):
        # The manifest above records only ddrescue. A substituted parser must
        # never be invoked, even though its pathname is returned from PATH.
        with patch.object(native_reader.subprocess,'Popen') as spawn:
            with self.assertRaises(SourceDenied):native_reader._run(None,None,[],lambda:True,1024)
            spawn.assert_not_called()

    def test_unpackaged_dev_mode_only(self):
        self.manifest.unlink()
        with patch.dict(os.environ,{'XEL_REQUIRE_TOOL_MANIFEST':'0'}):
            self.assertEqual(tool_engines.tool('ddrescue'),str(self.binary))

class PackagingVersionTests(unittest.TestCase):
    @unittest.skipUnless((ROOT/'pyproject.toml').exists(),'Source checkout only')
    def test_compose_defaults_follow_candidate(self):
        version=tomllib.loads((ROOT/'pyproject.toml').read_text())['project']['version']
        for mode in ('c','demo','dplus'):
            self.assertIn('xel-usb-importer:'+version+'-dev',(ROOT/'deployment'/mode/'compose.example.yaml').read_text())

class SearchCapabilityTests(unittest.TestCase):
    def test_fts5_available_without_extra_dependency(self):
        # Capability qualification only. No production schema migration.
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE VIRTUAL TABLE sample USING fts5(name,path)')
            db.execute('INSERT INTO sample VALUES (?,?)',('restored photo','archive/xel'))
            self.assertEqual(db.execute('SELECT name FROM sample WHERE sample MATCH ?',('photo',)).fetchall(),[('restored photo',)])

class CorpusTests(unittest.TestCase):
    def test_published_archive_and_image_checksums(self):
        for case in qualify_dftt.CASES:
            data=qualify_dftt.load_case(ROOT/'tests/data/dftt',case)
            self.assertEqual(len(data),6160384)
    def test_changed_archive_refused_before_extraction(self):
        case=qualify_dftt.CASES[0]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/case['archive'];path.write_bytes(b'wrong')
            with self.assertRaises(ValueError):qualify_dftt.load_case(Path(d),case)
    def test_a_file_with_incorrect_bytes_is_not_exact(self):
        self.assertEqual(qualify_dftt.assess(b'wrong',5,'0'*32)['status'],'different')
        self.assertEqual(qualify_dftt.assess(b'correct',7,hashlib.md5(b'correct').hexdigest())['status'],'exact')
        self.assertEqual(qualify_dftt.assess(None,7,'0'*32)['status'],'unavailable')

if __name__=='__main__':unittest.main()
