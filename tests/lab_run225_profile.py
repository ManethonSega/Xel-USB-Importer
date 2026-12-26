"""One unscored developer-only profile of the same two HTTPS import routes."""
import cProfile
import contextlib
import itertools
import json
import os
from pathlib import Path
import pstats
import subprocess
import sys
import tempfile
from unittest.mock import patch


def measure(label,action,*args):
    profile=cProfile.Profile()
    try:
        return profile.runcall(action,*args)
    finally:
        print('RUN225_PROFILE',label,'exclusive seconds',flush=True)
        stats=pstats.Stats(profile).strip_dirs()
        stats.sort_stats('tottime').print_stats(20)
        print('RUN225_PROFILE',label,'inclusive seconds (overlapping)',flush=True)
        stats.sort_stats('cumulative').print_stats(34)
        # Expose call sites separately from the overlapping inclusive costs.
        stats.print_callers(r'\(authorized\)|\(fstat\)|posix.fstat|posix.fsync|posix.fstatvfs')
        sys.stdout.flush()


@contextlib.contextmanager
def worker_profile():
    from xel_importer.importer import ImportEngine
    original=ImportEngine._run
    def run(engine,job):
        return measure('web-import-thread',original,engine,job)
    with patch.object(ImportEngine,'_run',run):yield


def small_tree(trial,base,mount,share,uid,gid,evidence,method,workload):
    """Profile both routes on the first 256 small files, never a scored leg."""
    import lab_run225_inventory_scale as fixtures
    from qualify_run18_rsync import digest
    from run225_paired import counters
    if (method,workload)!=('C','profile-small-256'):raise ValueError('Unknown profile')
    files=256
    subset=tuple(itertools.islice(fixtures.payload_specs('payload-10000-small'),files))
    size=sum(n for _,n in subset)
    if size!=files*1024 or len({p[:-1] for p,_ in subset})!=3:raise ValueError('Unexpected fixture')
    scale=dict(files=files,bytes=size,sample=subset[0][0][-1])
    area=Path(tempfile.mkdtemp(prefix='xel-225-profile-',dir='/mnt'))
    with tempfile.TemporaryDirectory(dir=area) as build:
        with patch.dict(fixtures.PAYLOAD_WORKLOADS,{workload:(files,3,size,64*fixtures.MIB)}), \
                patch.object(fixtures,'payload_specs',return_value=iter(subset)):
            image,expected=fixtures.prepare_payload(Path(build),workload)
        image=image.rename(area/'fixture.img')
    image.chmod(0o600)
    expected_hash=digest(image)
    for mounted in (True,False):
        counters()  # require 2 CPU and 4 GiB on each diagnostic
        label='rsync' if mounted else 'tsk'
        print('RUN225_PROFILE unscored',label,files,size,expected_hash,flush=True)
        if digest(image)!=expected_hash:raise ValueError('Source changed before profile')
        try:
            trial(base,mount,share,'full',uid,gid,evidence,mounted=mounted,
                  bench=(image,expected,expected_hash),scale=scale)
        finally:
            if digest(image)!=expected_hash:raise ValueError('Source changed during profile')
        name='browser-'+('mounted-' if mounted else '')+'full-timing.json'
        data=json.loads((evidence/name).read_text())
        if (data['mounted'],data['verified_files'],data['bytes'])!=(mounted,files,size):
            raise ValueError('Profile workload or route changed')
        print('RUN225_PROFILE verified',label,files,'independent oracle and unchanged source',flush=True)
    # Both imports passed the original release, detach and independent checks.
    image.unlink()
    area.rmdir()


def consumer(args,env,uid,gid,directory,read,payload,authorized):
    from xel_importer.devices import SourceDenied
    if authorized() is not True:raise SourceDenied('Unapproved diagnostic process')
    return subprocess.Popen([*args,'--bounding-set=-all','--clear-groups',f'--reuid={uid}',f'--regid={gid}',
        sys.executable,'-B',str(Path.cwd()/'lab_run225_profile.py'),'--queue',str(directory),str(read),json.dumps(payload)],
        pass_fds=(directory,read),stdin=subprocess.DEVNULL,env=env)


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--queue':
        import runpy
        assert os.geteuid()>0
        sys.argv.pop(1)
        measure('private-mounted-consumer',runpy.run_module,'xel_importer.queue_mount',None,'__main__')
    elif len(sys.argv)==2 or (len(sys.argv)==3 and sys.argv[2]=='--small'):
        from xel_importer import mounted_session
        from lab_run225_c_browser import main
        assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
        # No sample from this diagnostic is a scored result.
        with patch.object(mounted_session,'start_consumer',consumer),patch.dict(os.environ,XEL_LAB_PROFILE='1'):
            if len(sys.argv)==3:
                import lab_run225_scale
                with patch.object(lab_run225_scale,'run',small_tree):
                    main(Path(sys.argv[1]).absolute(),scale_case=('C','profile-small-256'))
            else:main(Path(sys.argv[1]).absolute(),pair=('C',1))
    else:raise SystemExit(2)
