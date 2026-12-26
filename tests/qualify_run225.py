"""Audit committed generated-lab measurements. Does not launch hardware or authorize a release."""
import argparse
import json
import math
from pathlib import Path
import re
from statistics import median

EVIDENCE=Path(__file__).resolve().parents[1]/'docs/evidence/run22-5'
WORKLOADS={'payload-10000-small':(10000,10240000),
           'payload-dense-over4gib':(1,4097*2**20),'payload-mixed-1gib':(1038,2**30)}
METHODS=('C','D+')


def require(ok,reason):
    if not ok:raise ValueError(reason)


def number(n):
    return type(n) in (float,int) and math.isfinite(n) and n>=0


def verified(row,method,engine,counts):
    size=row['bytes']
    elapsed=row['seconds']
    require(row['method']==method and row['route']==engine and row['mounted'] is (engine=='rsync'),
            'Wrong engine or method')
    require(row['status']=='verified' and type(size) is int and type(row['verified_files']) is int
            and (row['verified_files'],size)==counts,'Missing verified totals')
    require(re.fullmatch('[a-f0-9]{64}',row['source_sha256']),'Missing source digest')
    require(number(elapsed) and elapsed>0 and number(row['launch_through_oracle_s'])
            and row['launch_through_oracle_s']>=elapsed,'Invalid timing')
    require(number(row['files_per_s']) and number(row['verified_mib_s'])
            and math.isclose(row['files_per_s'],counts[0]/elapsed)
            and math.isclose(row['verified_mib_s'],size/2**20/elapsed),'Inconsistent rates')
    resources=row['scope_delta'] if counts==(33,33579034) else row['delta']
    require(all(number(resources[k]) for k in ('cpu_s','rbytes','wbytes')),'Missing resource counters')
    peak=row.get('pair_scope_memory_peak_bytes',row.get('scope_peak_bytes'))
    require(number(peak) and 0<peak<=4*2**30,'Missing or excessive memory peak')
    return elapsed


def paired(jobs):
    expected={f'paired ({method}, {i})':(method,i) for method in METHODS for i in range(4)}
    times={m:{'rsync':[],'tsk':[]} for m in METHODS}
    seen=set()
    for job in jobs:
        key=job['job_id']
        require(type(key) is int and key>0 and key not in seen,'Duplicate or invalid job ID')
        seen.add(key)
        require(job['job'] in expected and job['conclusion']=='success','Unexpected or failed job')
        method,index=expected.pop(job['job'])
        records=job['records']
        require(len(records)==2,'Both engine records required')
        require(records[0]['source_sha256']==records[1]['source_sha256'],'Source differs between routes')
        order=('rsync','tsk') if index in (1,3) else ('tsk','rsync')
        for n,(row,route) in enumerate(zip(records,order),1):
            require(row['order']==n and row['pair']==index and
                    row['cache']==('eviction-advised' if index in (1,2) else 'pre-read'),'Pair assignment differs')
            times[method][route].append(verified(row,method,route,(33,33579034)))
    require(not expected,'Missing method or pair')
    return {m:{k:dict(median_seconds=median(values),worst_seconds=max(values),
                      median_files_per_s=median(33/t for t in values),
                      median_verified_mib_s=median(33579034/2**20/t for t in values),
                      over_90s=sum(t>90 for t in values))
               for k,values in routes.items()} for m,routes in times.items()}


def scale(jobs):
    # The current large-workload matrix is a diagnostic only. Even a clean
    # single pass cannot stand in for four cache- and order-balanced pairs.
    seen=set()
    ids=set()
    samples={(m,w,r):[] for m in METHODS for w in WORKLOADS for r in ('tsk','rsync')}
    for job in jobs:
        key=job['job_id']
        require(type(key) is int and key>0 and key not in ids,'Repeated or invalid scale job ID')
        ids.add(key)
        require(job['conclusion']=='success' and job['records'],'Failed or empty scale trial')
        if job['job']=='scale (D+, dual-eco)':
            record,=job['records']
            require('dual-eco' not in seen and number(record['peak']) and 0<record['peak']<=2*2**30
                    and number(record['seconds']) and record['seconds']>0,'Missing or duplicate Eco evidence')
            seen.add('dual-eco')
            continue
        legs=job['records']
        require(len(legs)==2,'Unpaired scale controls')
        workload=legs[0]['workload']
        method=legs[0]['method']
        require(workload in WORKLOADS and method in METHODS,'Unexpected workload or method')
        require(legs[0]['source_sha256']==legs[1]['source_sha256'],'Unmatched scale corpus')
        require({r['route'] for r in legs}=={'tsk','rsync'},'Missing scale engine')
        for i,row in enumerate(legs,1):
            require(row['workload']==workload and row['source_unchanged'] is True
                    and row['order']==i and row['legs']==2,'Incorrect scale assignment')
            verified(row,method,row['route'],WORKLOADS[workload])
            metric='files_per_s' if workload=='payload-10000-small' else 'seconds'
            samples[method,workload,row['route']].append(row[metric])
            require(not any(row['memory_events'][k] for k in ('oom','oom_kill')),'Scale memory failure')
        case=(method,workload,legs[0]['route'],legs[0]['cache'])
        require(legs[1]['cache']==case[-1] and case not in seen,'Repeated or unmatched cache order')
        seen.add(case)
    require(seen=={'dual-eco'}|{(m,w,r,c) for m in METHODS for w in WORKLOADS
             for r in ('tsk','rsync') for c in ('pre-read','eviction-advised')},
            'Incomplete paired scale matrix')
    for method in METHODS:
        for workload in WORKLOADS:
            mounted=median(samples[method,workload,'rsync'])
            control=median(samples[method,workload,'tsk'])
            if workload=='payload-10000-small':
                require(mounted>=2*control,'Measured throughput target missed for '+method+' '+workload)
            else:
                require(mounted<=1.1*control,'Median slowdown exceeds 10% for '+method+' '+workload)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--method',required=True,choices=METHODS)
    parser.add_argument('--suite',required=True,choices=('paired','all'))
    args=parser.parse_args()
    try:
        # Fixed in-repository evidence only. No path, command or device input.
        current=json.loads((EVIDENCE/'https-metrics.json').read_text())[-1]
        result=paired(current['jobs'])
        print(json.dumps(dict(method=args.method,revision=current['revision'],run=current['run'],
                              paired=result[args.method],scope='generated 33-file HTTPS evidence'),sort_keys=True))
        if args.suite=='all':
            payload=json.loads((EVIDENCE/'scale-metrics.json').read_text())[-1]
            scale(payload['jobs'])
            require(current['revision']==payload['revision'],'Different revisions require fresh joint qualification')
        return 0
    except (OSError,ValueError,TypeError,KeyError,IndexError,OverflowError) as error:
        print('INCOMPLETE',str(error))
        return 1


if __name__=='__main__':raise SystemExit(main())
