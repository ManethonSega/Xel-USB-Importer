"""Regression cases for unnecessary work in the first R5 package."""
import hashlib
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from xel_importer import managed_usb as usb, recovery_scan as scan, recovery_workspace as recovery


class Corrective(unittest.TestCase):
    def test_records_never_requests_allocated_descendants(self):
        visits=[]
        reader=SimpleNamespace(inventory=lambda folder=None:visits.append(folder),
                               volumes=[],deleted_inventory=lambda:{})
        task=object.__new__(recovery.Task)
        task.status={"methods":{}}
        task.store=lambda *args:None
        self.assertFalse(task.records(reader))
        self.assertEqual(visits,[()])
        volumes=[SimpleNamespace(id=str(n),filesystem='fat16',status='readable') for n in (1,2)]
        reader.volumes=volumes
        checked=[]
        reader.deleted_inventory=lambda:checked.append(tuple(reader.volumes)) or {}
        self.assertFalse(task.records(reader))
        self.assertEqual(visits,[(),()])
        self.assertEqual(checked,[(v,) for v in volumes])
        self.assertIs(reader.volumes,volumes)

    def test_copy_and_recovery_one_writer_and_ordered_readback(self):
        real=usb.ThreadPoolExecutor
        payload=b''.join(bytes([i])*usb.CHUNK for i in range(9))
        limits=dict(cpu=8,affinity=8,memory_bytes=2**30,memory_used=0)
        for action in ('copy','recover'):
            row=dict(job='c'*32,action=action,total=len(payload),done=0)
            with (tempfile.TemporaryDirectory() as dest,
                  patch.object(usb.performance,'limits',return_value=limits),
                  patch.object(usb,'ThreadPoolExecutor',wraps=real) as factory):
                folder=os.open(dest,os.O_DIRECTORY)
                try:
                    usb.verified_file(folder,'output',len(payload),lambda p,n:payload[p:p+n],row,lambda:None)
                finally:os.close(folder)
                self.assertEqual((Path(dest)/'output').read_bytes(),payload)
                self.assertEqual(row['digest'],hashlib.sha256(payload).hexdigest())
                self.assertEqual([x.kwargs['thread_name_prefix'] for x in factory.call_args_list],['xel-write','xel-stream'])
                self.assertIn('verification_read',row['timings'])

    def test_empty_windows_carry_open_header_and_split_footer(self):
        data=bytearray(4*scan.BLOCK)
        data[8:13]=b'%PDF-'
        end=3*(scan.BLOCK-scan.OVERLAP)+scan.OVERLAP
        data[end-2:end+3]=b'%%EOF'
        state={'entries':[],'pending':{},'offset':0}
        scan.advance(None,state,len(data),read_range=lambda p,n:bytes(data[p:p+n]))
        self.assertEqual([(e['offset'],e['bytes']) for e in state['entries']],[(8,end+3-8)])
