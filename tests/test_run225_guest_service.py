import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from xel_importer.devices import SourceDenied
from xel_importer.review_session import publish_document, retire_orphan
from xel_importer.c_mounted_service import GuestAdmission


class GuestServiceTests(unittest.TestCase):
    def test_only_owned_released_orphan_can_be_retired(self):
        with tempfile.TemporaryDirectory() as folder,patch('xel_importer.review_session.require_parent'):
            path=Path(folder)/'profile.json'
            with publish_document(path,{'live':True},os.getgid()):
                with self.assertRaises(SourceDenied):retire_orphan(path,lambda:True)
            path.write_text('foreign')
            with self.assertRaises(SourceDenied):retire_orphan(path,lambda:True)
            prior=path.with_name('.review-previous')
            os.link(path,prior)
            with self.assertRaises(SourceDenied):retire_orphan(path,lambda:False)
            retire_orphan(path,lambda:True)
            self.assertFalse(path.exists())
            self.assertTrue(prior.exists())

    def test_guest_requires_one_explicit_target_and_operator(self):
        authority=Mock()
        authority.config.destinations=()
        with self.assertRaises(SourceDenied):GuestAdmission(authority)
        authority.config.destinations=(Mock(operators=(1,2)),)
        with self.assertRaises(SourceDenied):GuestAdmission(authority)
