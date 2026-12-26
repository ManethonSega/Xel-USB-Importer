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

    def test_scale_requires_wall_time_slowdown_within_ten_percent(self):
        from qualify_run225 import WORKLOADS,METHODS
        jobs=[]
        for method in METHODS:
            for workload,(files,size) in WORKLOADS.items():
                for order in (('rsync','tsk'),('tsk','rsync')):
                    for cache in ('eviction-advised','pre-read'):
                        records=[]
                        jobs.append(dict(job_id=len(jobs)+1,job='scale pair',records=records,conclusion='success'))
                        for n,route in enumerate(order,1):
                            seconds=100 if route=='tsk' else 50 if files==10000 else 110
                            records.append(dict(workload=workload,route=route,method=method,cache=cache,
                                source_unchanged=True,order=n,legs=2,source_sha256='0'*64,verified_files=files,
                                bytes=size,status='verified',mounted=route=='rsync',scope_peak_bytes=1024,
                                memory_events=dict(oom=0,oom_kill=0),delta=dict(cpu_s=1,rbytes=size,wbytes=size),
                                seconds=seconds,launch_through_oracle_s=120,files_per_s=files/seconds,
                                verified_mib_s=size/2**20/seconds))
        jobs.append(dict(job_id=100,job='scale (D+, dual-eco)',records=[dict(peak=5000,seconds=1)],conclusion='success'))
        scale(jobs)
        # 111 s vs 100 s retains >90% throughput but misses the elapsed time target.
        for job in jobs[:-1]:
            for row in job['records']:
                if row['method']=='C' and row['route']=='rsync' and row['verified_files']==1:
                    row.update(seconds=111,files_per_s=1/111,verified_mib_s=row['bytes']/2**20/111)
        with self.assertRaisesRegex(ValueError,'slowdown'):scale(jobs)

    def test_failed_or_unpaired_payloads_block_qualification(self):
        for jobs in ([],[dict(job_id=1,job='scale (C, payload-10000-small)',conclusion='failure',records=[])],
                     [dict(job_id=2,job='scale (C, payload-mixed-1gib)',conclusion='success',records=[{}])]):
            with self.assertRaises(ValueError):scale(jobs)
