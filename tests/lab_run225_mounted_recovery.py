"""Generated mounted-source/CIFS publication-loss recovery, separate processes.

Only the independently held same mount/generation, not remount/replug or
ordinary application restart, is exercised. No raw FD is inherited.
"""
import contextlib
import json
import os
from pathlib import Path
import select
import sys

from xel_importer.db import Database
from xel_importer.manifest_store import ManifestStore
from xel_importer.mounted_import import _private,publish_page
from xel_importer.mounted_inventory import scan_manifest
from xel_importer.mount_view import MountView,verify_mount_view
from xel_importer.rsync_import import stage_page,source_entry
from xel_importer.verified_publish import reconcile_published_file
from xel_importer.devices import SourceDenied
from xel_importer.storage import DIR_FLAGS,mount_id


def main():
    phase,raw_source,raw_lease,base,generation,scope,raw_view,namespace,output,pins=sys.argv[1:]
    source,lease=int(raw_source),int(raw_lease);base=Path(base);output=Path(output)
    status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    assert os.geteuid()==65534 and status['NoNewPrivs'].strip()=='1'
    assert all(int(status[k].strip(),16)==0 for k in ('CapEff','CapPrm','CapBnd','CapInh','CapAmb'))
    assert os.readlink('/proc/self/ns/mnt')==namespace
    assert phase in ('stage','crash','reconcile')
    authorized=lambda:not select.select([lease],[],[],0)[0]
    view=MountView(**json.loads(raw_view))
    verify_mount_view(source,view)
    db=Database(base/'state')
    store=ManifestStore(db,1,'reconcile-fixture',1,generation,scope,authorized)
    stage=output/'batch-0';dest=output/'archive'
    if phase=='stage':
        with db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'lab-owner','x')")
            conn.execute("INSERT INTO jobs VALUES('reconcile-fixture',1,NULL,NULL,'[]','import','queued',1,'pending')")
        for directory in (stage,dest):directory.mkdir(mode=0o700)
    expected=tuple(tuple(value) for value in json.loads(pins))
    rootfd=os.open(output,DIR_FLAGS)
    try:
        matching=[line for line in Path('/proc/self/mountinfo').read_text().splitlines()
                  if int(line.split()[0])==mount_id(rootfd)]
        assert len(matching)==1 and matching[0].split(' - ')[1].split()[:2]==['cifs','//127.0.0.1/archive']
    finally:os.close(rootfd)
    @contextlib.contextmanager
    def parents():
        if not authorized():raise SourceDenied('Fresh independent lab lease required')
        a=os.open(stage,DIR_FLAGS);b=None
        try:
            b=os.open(dest,DIR_FLAGS)
            identities=(_private(a),_private(b))
            if phase!='stage' and identities!=expected:
                raise SourceDenied('Fresh stage or archive parent identity differs')
            if identities[0]==identities[1] or identities[0][::2]!=identities[1][::2]:
                raise SourceDenied('Separate same-mount private parents required')
            yield a,b
        finally:
            os.close(a)
            if b is not None:os.close(b)
    try:
        if phase=='stage':
            plan=scan_manifest(store,source,'volume-01',((b'sample.txt',),),authorized,
                               fixture=False,filesystem='ext4',mount_evidence=view)
            assert plan['logical_bytes']==32 # generated sample, not an arbitrary source
            with parents() as (batch,_):
                result=stage_page(store,source,batch,'volume-01',0,authorized,mount_evidence=view)
                assert result['staged']==1 and result['next'] is None
            return
        rows=[row for row in store.page()['entries'] if row['kind']!='excluded']
        assert len(rows)==1 and rows[0]['kind']=='file'
        row=rows[0]
        if phase=='crash':
            assert row['status']=='staged'
            advance=store.advance
            def lose_ack(ordinal,prior,next_state,attempt,**kwargs):
                if (ordinal,prior,next_state)==(row['ordinal'],'publishing','published'):
                    # File is renamed, fsynced and rehashed. SQLite still has
                    # the durable intent; process dies before acknowledging.
                    os._exit(73)
                return advance(ordinal,prior,next_state,attempt,**kwargs)
            store.advance=lose_ack
            with parents() as (batch,archive):
                publish_page(store,source,batch,archive,'volume-01',0,authorized)
            raise RuntimeError('Expected injected process exit not reached')
        assert row['status']=='publishing'
        with source_entry(source,row,'volume-01') as fd:
            reconcile_published_file(store,row['ordinal'],row['attempt'],fd,'sample.txt',parents,authorized)
    finally:
        os.close(source);os.close(lease)


if __name__=='__main__':main()
