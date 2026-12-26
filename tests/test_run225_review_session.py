import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_run225_multi import envelope, load
from xel_importer.review_session import slot_document, publish_document
from xel_importer.dplus_multi import MultiReview
from xel_importer.devices import SourceDenied


class ReviewSessionTests(unittest.TestCase):
    def test_receipts_are_unique_and_pinned(self):
        row,policy=envelope()
        binding,_=load(row).entries[0]
        def issue():
            return MultiReview.parse(slot_document([(binding,policy,'archive')],1,'root',[11,12]))
        a,b=issue(),issue()
        self.assertEqual(a.entries[0][0],binding)
        self.assertEqual(a.entries[0][1].parent,(11,12))
        self.assertEqual(len(a.receipts()|b.receipts()),4)
        self.assertNotEqual(a.entries[0][1].epoch,b.entries[0][1].epoch)
        for operator,root in ((2,'root'),(1,'other')):
            with self.assertRaises(SourceDenied):
                slot_document([(binding,policy,'folder')],operator,root,[11,12])
        with self.assertRaises(SourceDenied):
            slot_document([(load(row).entries[1][0],policy,'folder')],1,'root',[11,12])

    def test_never_replace_existing_document_or_remove_replacement(self):
        with tempfile.TemporaryDirectory() as folder,patch('xel_importer.review_session.require_parent'):
            path=Path(folder)/'active.json'
            path.write_text('prior')
            with self.assertRaises(FileExistsError),publish_document(path,{},os.getgid()):pass
            self.assertEqual(path.read_text(),'prior')
            path.rename(path.with_suffix('.prior'))
            with self.assertRaises(SourceDenied):
                with publish_document(path,{'ok':True},os.getgid()):
                    path.rename(path.with_suffix('.held'))
                    path.write_text('replacement')
            self.assertEqual(path.read_text(),'replacement')
