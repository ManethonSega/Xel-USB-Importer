"""Interrupt image removal and force storage read-back failure on disposable data.
Run with PYTHONPATH=.:tests:deployment/truenas from the repository root.
"""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from test_hybrid_iso import hybrid_iso, usb, auth, create_app
import json
from test_repair_workflows import SettingsStorage, control, manager
def journal(engine, key, archive):
    i=engine.image(1,key)
    sibling=archive.with_name("recovered.dat")
    sibling.write_bytes(b"keep")
    temp=archive.with_name(".xel-remove-fixture")
    intent=dict(id=key,status=i["status"],temp=temp.name,inode=archive.stat().st_ino,
                target=[i['root_id'],i['parts'],i['filename'],i['hash']])
    marker=engine.db.state/"delete-image-fixture.json"
    def stage():
        marker.write_text(json.dumps(intent))
    stage()
    usb.reconcile_deletions(engine)
    assert archive.exists() and not marker.exists() and engine.image(1,key)['status']==i['status']
    stage()
    archive.rename(temp)
    usb.reconcile_deletions(engine)
    assert archive.exists() and not marker.exists() and not temp.exists() and archive.read_bytes()==hybrid_iso()
    stage()
    archive.rename(temp)
    temp.unlink()
    usb.reconcile_deletions(engine)
    assert engine.image(1,key)['status']=='deleted' and not marker.exists() and sibling.read_bytes()==b"keep"
    usb.reconcile_deletions(engine)
    assert sibling.read_bytes()==b"keep"
for method in ('C','D+'):
    with tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'):
        dest=Path(work)/'output'
        dest.mkdir()
        st=dest.stat()
        app=create_app(Path(work)/'state',method,'https://testserver')
        with app.state.db.connect() as c:
            c.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash("fixture-login"),))
            c.execute("INSERT INTO user_roles VALUES (1,'admin')")
            c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",(str(dest),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'archive')")
            c.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
        image=dest/"sample.img"
        image.write_bytes(hybrid_iso())
        with TestClient(app,base_url="https://testserver"):
            engine=app.state.archives
            job,key=engine.queue_register(1,'archive',[],image.name,'sample',[],512)
            engine.run_catalog(job)
            journal(engine,key,image)
            print('PASS',method,'3 deletion crash points')
    h=SettingsStorage()
    h.setUp()
    try:
        h.setup_pools(method)
        h.available['Trial']='ONLINE'
        (h.base/'Trial').mkdir()
        old=h.host.locate()
        with patch.object(control,'status',return_value={'writable':[]}):
            with h.assertRaisesRegex(manager.Stop,'cannot write'):
                control.connect_pool(h.host,h.host.locate(),'Trial')
        h.assertEqual(h.host.locate(),old)
        h.server.events.clear()
        control.connect_pool(h.host,h.host.locate(),'Trial')
        h.assert_runtime(method)
        h.assertNotIn('pool.dataset.create',h.server.events)
        print('PASS',method,'failed write check rolls back, retry reuses destination')
    finally:h.doCleanups()
