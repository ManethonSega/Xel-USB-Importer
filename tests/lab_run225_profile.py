"""One unscored developer-only profile of the same two HTTPS import routes."""
import cProfile
import contextlib
import json
import os
from pathlib import Path
import pstats
import subprocess
import sys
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
        stats.sort_stats('cumulative').print_stats(24)
        sys.stdout.flush()


@contextlib.contextmanager
def worker_profile():
    from xel_importer.importer import ImportEngine
    original=ImportEngine._run
    def run(engine,job):
        return measure('web-import-thread',original,engine,job)
    with patch.object(ImportEngine,'_run',run):yield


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
    elif len(sys.argv)==2:
        from xel_importer import mounted_session
        from lab_run225_c_browser import main
        assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
        # No sample from this diagnostic is a scored result.
        with patch.object(mounted_session,'start_consumer',consumer),patch.dict(os.environ,XEL_LAB_PROFILE='1'):
            main(Path(sys.argv[1]).absolute(),pair=('C',1))
    else:raise SystemExit(2)
