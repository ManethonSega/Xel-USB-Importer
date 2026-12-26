"""Tests for the read-only lab evidence audit, including incomplete trials."""
import json
import unittest

from qualify_run225 import EVIDENCE,paired,scale


class EvidenceAudit(unittest.TestCase):
    def setUp(self):
        rows=json.loads((EVIDENCE/'https-metrics.json').read_text())
        self.jobs=next(x['jobs'] for x in rows if x['run']==51967307216)

    def test_completed_pairs_and_both_methods_required(self):
        self.assertAlmostEqual(paired(self.jobs)['D+']['rsync']['median_seconds'],26.264,places=3)
        for partial in ([],self.jobs[:4],self.jobs[1:]+[self.jobs[1]]):
            with self.assertRaises(ValueError):paired(partial)

    def test_wrong_engine_or_inconsistent_proof(self):
        record=self.jobs[0]['records'][0]
        for field,value in (('mounted',not record['mounted']),('source_sha256','a'*64),
                            ('status','failed'),('pair',20),('bytes',1000),('seconds',float('nan')),
                            ('files_per_s',123),('pair_scope_memory_peak_bytes',5*2**30)):
            original=record[field]
            record[field]=value
            with self.assertRaises(ValueError):paired(self.jobs)
            record[field]=original

    def test_failed_or_unpaired_payloads_block_qualification(self):
        for jobs in ([],[dict(job_id=1,job='scale (C, payload-10000-small)',conclusion='failure',records=[])],
                     [dict(job_id=2,job='scale (C, payload-mixed-1gib)',conclusion='success',records=[{}])]):
            with self.assertRaises(ValueError):scale(jobs)
