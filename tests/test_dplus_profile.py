"""Normal D+ deployment review admission and the independent profile broker."""
import copy
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from test_dplus_hotplug import source, policy_row
from xel_importer import auth, storage
from xel_importer.c_authority import record_token
from xel_importer.devices import SourceDenied
from xel_importer.dplus_authority import DplusPolicy
from xel_importer.dplus_hotplug import HostHotplugPolicy, admit
from xel_importer.dplus_profile import DeploymentGrantBroker, DeploymentReview


def profile():
    request, policy = admit(HostHotplugPolicy.parse(policy_row(destinations={"root":[1]})), source())
    return {
        "version":1,"purpose":"disposable-dplus-browser","request":request.row(),
        "epoch":"f"*32,"operator":1,"expires":time.time()+300,"root":"root",
        "parts":[],"parent":[1,2],"import":{"name":"import","preflight":"a"*32,"job":"b"*32},
        "image":{"name":"image","job":"c"*32,"receipt":"c"*32,"image_hash":None,"map_hash":None,
                 "domain":None,"source_hash":"d"*64,"retries":0},
    }, DplusPolicy.parse(policy)


class ProfileTests(unittest.TestCase):
    def test_exact_profile_and_claim_revocation(self):
        row, policy = profile()
        reviewed = DeploymentReview.parse(row)
        for changes in ({"epoch":"invalid"},{"expires":time.time()-1},{"operator":True},
                        {"parts":[".."]},{"parent":[1,True]},{"purpose":"production"}):
            with self.subTest(changes=changes), self.assertRaises((ValueError,storage.StorageDenied)):
                DeploymentReview.parse({**row,**changes})
        broker = DeploymentGrantBroker(Path("/unused"),policy,lambda:None,lambda:None)
        with patch.object(DeploymentReview,"load",return_value=reviewed):
            for args in (("x"*32,"a"*32,1,"root",10001),("f"*32,"a"*32,2,"root",10001),
                         ("f"*32,"a"*32,1,"other",10001),("f"*32,"z"*32,1,"root",10001)):
                with self.assertRaises(SourceDenied):broker.issue(*args)
            with self.assertRaises(SourceDenied):broker.issue("f"*32,"c"*32,1,"root",10001)
            with self.assertRaises(SourceDenied):broker.issue("f"*32,"a"*32,1,"root",10001,capture=True)
            image = broker.issue("f"*32,"c"*32,1,"root",10001,capture=True)
            self.assertEqual(broker.checks(image),(True,True))
            broker.capture_scope(image.job,{"domain":None,"retries":0})
            with self.assertRaises(SourceDenied):broker.capture_scope(image.job,{"domain":[0,512],"retries":0})
            with self.assertRaises(SourceDenied):broker.capture_scope(image.job,{"domain":None,"retries":1})
            with self.assertRaises(SourceDenied):broker.capture_scope(image.job,{"domain":None,"retries":0,"max_read_rate":524288})
            claim = broker.issue("f"*32,"a"*32,1,"root",10001)
            self.assertEqual(broker.checks(claim),(True,True))
            with self.assertRaises(SourceDenied):broker.issue("f"*32,"a"*32,1,"root",10001)
        changed = copy.deepcopy(row);changed["import"]["name"]="another"
        with patch.object(DeploymentReview,"load",return_value=DeploymentReview.parse(changed)):
            self.assertEqual(broker.checks(claim),(False,False))
        with patch.object(DeploymentReview,"load",side_effect=FileNotFoundError):
            self.assertEqual(broker.checks(claim),(False,False))

    def test_initial_and_resume_profile_digest_scope_is_canonical(self):
        row,_=profile()
        for changed in ({'receipt':'e'*32},{'image_hash':'1'*64,'map_hash':'2'*64}):
            candidate=copy.deepcopy(row);candidate['image'].update(changed)
            with self.assertRaises(ValueError):DeploymentReview.parse(candidate)

    def test_exact_paired_import_receipts_succeed(self):
        row,policy=profile();review=DeploymentReview.parse(row)
        broker=DeploymentGrantBroker(Path('/unused'),policy,lambda:None,lambda:None)
        with patch.object(DeploymentReview,'load',return_value=review):
            preview=broker.issue(review.epoch,'a'*32,1,'root',10001)
            self.assertEqual(broker.checks(preview),(True,True))
            worker=broker.issue(review.epoch,'b'*32,1,'root',10001)
            self.assertEqual(broker.checks(worker),(True,True))
            with self.assertRaises(SourceDenied):broker.issue(review.epoch,'b'*32,1,'root',10001)

    def test_import_requires_preflight_and_revocation_sticks_between_leases(self):
        row,policy=profile()
        original=DeploymentReview.parse(row)
        for missing in (True,False):
            with self.subTest(missing=missing):
                broker=DeploymentGrantBroker(Path('/unused'),policy,lambda:None,lambda:None)
                with patch.object(DeploymentReview,'load',return_value=original):
                    with self.assertRaises(SourceDenied):broker.issue(original.epoch,'b'*32,1,'root',10001)
                    preview=broker.issue(original.epoch,'a'*32,1,'root',10001)
                    self.assertEqual(broker.checks(preview),(True,True))
                amended=copy.deepcopy(row);amended['import']['name']='changed'
                altered=(patch.object(DeploymentReview,'load',side_effect=FileNotFoundError) if missing else
                         patch.object(DeploymentReview,'load',return_value=DeploymentReview.parse(amended)))
                with altered:
                    with self.assertRaises(SourceDenied):broker.issue(original.epoch,'b'*32,1,'root',10001)
                with patch.object(DeploymentReview,'load',return_value=original):
                    self.assertEqual(broker.checks(preview),(False,False))
                    with self.assertRaises(SourceDenied):broker.issue(original.epoch,'b'*32,1,'root',10001)

    def test_new_independent_imaging_resume_receipt_is_not_old_receipt_replay(self):
        row,policy=profile();original=DeploymentReview.parse(row)
        broker=DeploymentGrantBroker(Path('/unused'),policy,lambda:None,lambda:None)
        with patch.object(DeploymentReview,'load',return_value=original):
            first=broker.issue(original.epoch,'c'*32,1,'root',10001,capture=True)
            self.assertEqual(broker.checks(first),(True,True))
        changed=copy.deepcopy(row)
        changed['image'].update(receipt='e'*32,image_hash='1'*64,map_hash='2'*64,retries=1)
        fresh=DeploymentReview.parse(changed)
        with patch.object(DeploymentReview,'load',return_value=fresh):
            self.assertEqual(broker.checks(first),(False,False))
            resume=broker.issue(fresh.epoch,'e'*32,1,'root',10001,capture=True)
            self.assertEqual(broker.checks(resume),(True,True))
            broker.capture_scope(resume.job,{'domain':None,'retries':1,'map_sha256':'2'*64})
        with patch.object(DeploymentReview,'load',return_value=original):
            self.assertEqual(broker.checks(resume),(False,False))
            self.assertEqual(broker.checks(first),(False,False))
        with patch.object(DeploymentReview,'load',return_value=fresh):
            self.assertEqual(broker.checks(resume),(False,False))

    def test_invalid_profile_cannot_revive_legacy_ticket(self):
        row,policy=profile()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'not-configured'/'profile.json'
            legacy=dict(connection=row['epoch'],job='legacy',operator=1,destination='root',expires=row['expires'])
            broker=DeploymentGrantBroker(path,policy,lambda:legacy,lambda:legacy)
            with patch.object(DeploymentReview,'load',side_effect=FileNotFoundError):
                claim=broker.issue(row['epoch'],'legacy',1,'root',10001)
                self.assertEqual(broker.checks(claim),(True,True))
            with patch.object(DeploymentReview,'load',side_effect=ValueError('bad profile')):
                self.assertEqual(broker.checks(claim),(False,False))
            with patch.object(DeploymentReview,'load',side_effect=FileNotFoundError):
                self.assertEqual(broker.checks(claim),(False,False))

    def test_direct_image_review_refresh_and_observed_withdrawal_denies_restoration(self):
        from fastapi.testclient import TestClient
        from xel_importer.app import create_app
        row,_=profile();review=DeploymentReview.parse(row)
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);origin='https://testserver'
            app=create_app(base/'state','D+',origin)
            with app.state.db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash('fixture-only-password'),))
            current=[None]
            def load():
                if current[0] is None:raise FileNotFoundError()
                return current[0]
            with (patch.object(DeploymentReview,'load',side_effect=load),
                  patch.object(DeploymentReview,'parent_pin',return_value=((1,2),1)),
                  patch('xel_importer.dplus_adapter._ReviewedDynamicObservation.epoch',return_value='f'*32),
                  TestClient(app,base_url=origin,headers={'Origin':origin,'X-Xel-Request':'1'}) as client):
                self.assertEqual(client.post('/api/login',json={'username':'fixture','password':'fixture-only-password'}).status_code,200)
                current[0]=review
                request={'connection':'unreviewed','root':'root','name':'image'}
                self.assertEqual(client.post('/api/images/preflight',json=request).status_code,403)
                self.assertIsNotNone(app.state.reviewed_image)
                current[0]=None
                self.assertIn(client.post('/api/images/preflight',json=request).status_code,(403,409))
                self.assertIsNone(app.state.reviewed_image)
                current[0]=review
                self.assertFalse(client.get('/api/setup').json()['reviewed_c_imaging'])
                self.assertIsNone(app.state.reviewed_import)

    def test_failed_renewal_blocks_old_import_and_image_admission(self):
        from fastapi.testclient import TestClient
        from xel_importer.app import create_app
        row,_=profile();old=DeploymentReview.parse(row)
        updated=copy.deepcopy(row)
        updated['image'].update(receipt='e'*32,image_hash='1'*64,map_hash='2'*64,retries=1)
        fresh=DeploymentReview.parse(updated)
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);origin='https://testserver'
            app=create_app(base/'state','D+',origin)
            with app.state.db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash('fixture-only-password'),))
            current=[old]
            with (patch.object(DeploymentReview,'load',side_effect=lambda:current[0]),
                  patch.object(DeploymentReview,'parent_pin',return_value=((1,2),1)),
                  patch('xel_importer.dplus_adapter._ReviewedDynamicObservation.epoch',return_value='f'*32),
                  TestClient(app,base_url=origin,headers={'Origin':origin,'X-Xel-Request':'1'}) as client):
                self.assertEqual(client.post('/api/login',json={'username':'fixture','password':'fixture-only-password'}).status_code,200)
                self.assertTrue(client.get('/api/setup').json()['reviewed_c_imaging'])
                previous_image=app.state.reviewed_image
                previous_import=app.state.reviewed_import
                cid=previous_image.connection.id
                current[0]=fresh
                # A merely authored new receipt is not a valid renewal:
                # no paused retained job or fresh operator intent exists.
                setup=client.get('/api/setup').json()
                self.assertFalse(setup['reviewed_c_import'])
                self.assertFalse(setup['reviewed_c_imaging'])
                self.assertFalse(setup['reviewed_c_imaging_pending'])
                self.assertIsNone(app.state.reviewed_import)
                self.assertIs(app.state.archives.adapter,previous_image)
                source,=client.get('/api/sources').json()['sources']
                self.assertFalse(source.get('reviewed_c_imaging_pending',False))
                self.assertFalse(source.get('reviewed_c_imaging',False))
                with (patch.object(previous_image,'bind_preview_scope',wraps=previous_image.bind_preview_scope) as image_bind,
                      patch.object(previous_import,'bind_preview_scope',wraps=previous_import.bind_preview_scope) as import_bind):
                    req={'connection':cid,'root':'root','name':'image'}
                    self.assertIn(client.post('/api/images/preflight',json=req).status_code,(403,409))
                    self.assertIn(client.post('/api/images',json=req).status_code,(403,409))
                    self.assertIn(client.post('/api/imports/inventory',json={**req,'name':'import'}).status_code,(403,409))
                    image_bind.assert_not_called();import_bind.assert_not_called()
                # A pending profile observed then replaced cannot revive
                # even if the authority did not yet issue its receipt.
                later=copy.deepcopy(updated);later['image']['receipt']='9'*32
                current[0]=DeploymentReview.parse(later)
                client.get('/api/setup')
                self.assertIn(fresh.image_review[1].receipt,app.state.dplus_revoked_receipts)
                current[0]=fresh
                client.get('/api/setup')
                self.assertIsNone(app.state.dplus_pending_image)
                current[0]=old
                setup=client.get('/api/setup').json()
                self.assertFalse(setup['reviewed_c_import'] or setup['reviewed_c_imaging'] or setup['reviewed_c_imaging_pending'])

    def test_paused_candidate_survives_withdrawal_for_exact_fresh_review_only(self):
        from fastapi.testclient import TestClient
        from xel_importer.app import create_app
        row,_=profile();old=DeploymentReview.parse(row)
        changed=copy.deepcopy(row)
        changed['image'].update(receipt='e'*32,image_hash='1'*64,map_hash='2'*64,retries=1)
        fresh=DeploymentReview.parse(changed)
        for quarantine in (False,True):
            with self.subTest(quarantine=quarantine),tempfile.TemporaryDirectory() as d:
                base=Path(d);origin='https://testserver'
                app=create_app(base/'state','D+',origin)
                with app.state.db.connect() as conn:
                    conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash('fixture-only-password'),))
                    conn.execute("INSERT INTO roots VALUES('root','fixture',?,'cifs','//lab/archive',1,2)",(str(base),))
                current=[old]
                def load():
                    if current[0] is None:raise FileNotFoundError()
                    return current[0]
                with (patch.object(DeploymentReview,'load',side_effect=load),
                      patch.object(DeploymentReview,'parent_pin',return_value=((1,2),1)),
                      patch('xel_importer.dplus_adapter._ReviewedDynamicObservation.epoch',return_value='f'*32),
                      TestClient(app,base_url=origin,headers={'Origin':origin,'X-Xel-Request':'1'}) as client):
                    self.assertEqual(client.post('/api/login',json={'username':'fixture','password':'fixture-only-password'}).status_code,200)
                    self.assertTrue(client.get('/api/setup').json()['reviewed_c_imaging'])
                    previous=app.state.reviewed_image;registry=app.state.adapter;cid=previous.connection.id
                    job=previous.attempt.job
                    self.assertEqual(client.post('/api/sources/decision',json={'connection':cid,'decision':'once'}).status_code,200)
                    # Controlled retained-state seam. Actual stopped files and
                    # read-back digests are exercised by the packaged SMB lab.
                    previous.used=True;previous.grant={'kind':'cifs'};previous._intent_stamp=(1,2)
                    previous.quarantined=quarantine
                    with app.state.db.connect() as conn:
                        conn.execute("INSERT INTO jobs VALUES(?,1,?,'root','[]','image','interrupted',1,'paused')",(job,cid))
                        from xel_importer.reviewed_native_acquisition import ENGINE
                        grant=json.dumps(previous.grant)
                        conn.execute("""INSERT INTO images(id,user_id,job_id,root_id,parts,filename,label,medium,fingerprint,source_fingerprint,size,sector,engine,status,created,root_identity,device,inode,map_device,map_inode)
                            VALUES(?,1,?,'root','["image"]','disk.img','fixture',?,?,?,?,?,?,'interrupted',1,?,1,3,1,4)""",(job,job,previous.connection.medium,previous.expected_digest,previous.connection.fingerprint,previous.record.size,previous.record.sector,ENGINE,grant))
                        conn.execute("""INSERT INTO archive_tasks(job_id,parent_device,parent_inode,root_identity,parent_parts,name,image_id,mode,byte_budget,selection,output_device,output_inode)
                            VALUES(?,1,2,?,'[]','image',?,'image',512,'null',1,5)""",(job,grant,job))
                    current[0]=None
                    setup=client.get('/api/setup').json()
                    self.assertFalse(setup['reviewed_c_import'] or setup['reviewed_c_imaging'] or setup['reviewed_c_imaging_pending'])
                    if quarantine:
                        self.assertIsNone(app.state.reviewed_image)
                        self.assertIsNot(app.state.adapter,registry)
                        continue
                    self.assertIs(app.state.reviewed_image,previous)
                    self.assertIs(app.state.archives.adapter,previous)
                    self.assertTrue(app.state.dplus_suspended_review)
                    self.assertIsNone(app.state.reviewed_import)
                    self.assertIn(previous.attempt.receipt,app.state.dplus_revoked_receipts)
                    with app.state.db.connect() as conn:
                        self.assertIsNone(conn.execute('SELECT 1 FROM source_grants WHERE user_id=1 AND connection_id=?',(cid,)).fetchone())
                    # No old work or new approval is admitted in the gap.
                    request={'connection':cid,'root':'root','name':'image'}
                    self.assertIn(client.post('/api/images/preflight',json=request).status_code,(403,409))
                    self.assertIn(client.post('/api/sources/decision',json={'connection':cid,'decision':'once'}).status_code,(403,409))
                    source,=client.get('/api/sources').json()['sources']
                    self.assertFalse(source.get('reviewed_c_imaging',False) or source.get('reviewed_c_imaging_pending',False))
                    current[0]=old
                    setup=client.get('/api/setup').json()
                    self.assertFalse(setup['reviewed_c_import'] or setup['reviewed_c_imaging'] or setup['reviewed_c_imaging_pending'])
                    self.assertIs(app.state.reviewed_image,previous)
                    current[0]=fresh
                    setup=client.get('/api/setup').json()
                    self.assertFalse(setup['reviewed_c_import'] or setup['reviewed_c_imaging'])
                    self.assertTrue(setup['reviewed_c_imaging_pending'])
                    self.assertIs(app.state.archives.adapter,previous)
                    self.assertIs(app.state.dplus_pending_image.registry,registry)
                    self.assertEqual(app.state.dplus_pending_image.attempt.receipt,fresh.image_review[1].receipt)
                    # A different busy operation defers profile refresh. A
                    # stale pending snapshot cannot admit new operator intent.
                    app.state.jobs.scanning=True
                    current[0]=None
                    try:
                        self.assertIn(client.post('/api/sources/decision',json={'connection':cid,'decision':'once'}).status_code,(403,409))
                        with app.state.db.connect() as conn:
                            self.assertIsNone(conn.execute('SELECT 1 FROM source_grants WHERE user_id=1 AND connection_id=?',(cid,)).fetchone())
                    finally:app.state.jobs.scanning=False
                    client.get('/api/setup')
                    self.assertIn(fresh.image_review[1].receipt,app.state.dplus_revoked_receipts)
                    self.assertIsNone(app.state.dplus_pending_image)
                    self.assertIs(app.state.reviewed_image,previous)
                    current[0]=fresh
                    self.assertFalse(client.get('/api/setup').json()['reviewed_c_imaging_pending'])
                    # A different fresh receipt can still await new intent.
                    later=copy.deepcopy(changed);later['image']['receipt']='9'*32
                    current[0]=DeploymentReview.parse(later)
                    self.assertTrue(client.get('/api/setup').json()['reviewed_c_imaging_pending'])
                    self.assertEqual(client.post('/api/sources/decision',json={'connection':cid,'decision':'once'}).status_code,200)
                    with app.state.db.connect() as conn:
                        self.assertIsNotNone(conn.execute('SELECT 1 FROM source_grants WHERE user_id=1 AND connection_id=?',(cid,)).fetchone())
                    # Superseding a pending review also withdraws its newly
                    # granted intent, before any next review can activate.
                    newer=copy.deepcopy(later);newer['image']['receipt']='8'*32
                    current[0]=DeploymentReview.parse(newer)
                    self.assertTrue(client.get('/api/setup').json()['reviewed_c_imaging_pending'])
                    with app.state.db.connect() as conn:
                        self.assertIsNone(conn.execute('SELECT 1 FROM source_grants WHERE user_id=1 AND connection_id=?',(cid,)).fetchone())
                    self.assertIn('9'*32,app.state.dplus_revoked_receipts)
                    # If clean release is no longer proved, both the retained
                    # registry and the observed pending receipt are retired.
                    previous.quarantined=True
                    client.get('/api/setup')
                    self.assertIsNone(app.state.reviewed_image)
                    self.assertIsNot(app.state.adapter,registry)
                    self.assertIn('8'*32,app.state.dplus_revoked_receipts)
                    replay=copy.deepcopy(row);replay['import']=None
                    replay['image'].update(job='8'*32,receipt='8'*32)
                    current[0]=DeploymentReview.parse(replay)
                    self.assertFalse(client.get('/api/setup').json()['reviewed_c_imaging'])

    def test_direct_paused_renewal_never_inherits_superseded_or_busy_intent(self):
        from fastapi.testclient import TestClient
        from xel_importer.app import create_app
        from xel_importer.reviewed_import import current_operator_intent
        from xel_importer.reviewed_imaging import ReviewedImageAdapter
        from xel_importer.reviewed_native_acquisition import ENGINE
        row,_=profile();old=DeploymentReview.parse(row)
        changed=copy.deepcopy(row)
        changed['image'].update(receipt='e'*32,image_hash='1'*64,map_hash='2'*64,retries=1)
        fresh=DeploymentReview.parse(changed)
        newer=copy.deepcopy(changed);newer['image'].update(receipt='9'*32,retries=2)
        for scenario in ('superseded','busy','invalid','early-intent'):
            with self.subTest(scenario=scenario),tempfile.TemporaryDirectory() as d:
                base=Path(d);origin='https://testserver'
                app=create_app(base/'state','D+',origin)
                with app.state.db.connect() as conn:
                    conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash('fixture-only-password'),))
                    conn.execute("INSERT INTO roots VALUES('root','fixture',?,'cifs','//lab/archive',1,2)",(str(base),))
                    conn.execute("INSERT INTO root_grants VALUES(1,'root')")
                current=[old]
                def load():
                    if current[0] is None:raise FileNotFoundError()
                    return current[0]
                with (patch.object(DeploymentReview,'load',side_effect=load),
                      patch.object(DeploymentReview,'parent_pin',return_value=((1,2),1)),
                      patch('xel_importer.dplus_adapter._ReviewedDynamicObservation.epoch',return_value='f'*32),
                      patch.object(ReviewedImageAdapter,'_local',return_value=True),
                      TestClient(app,base_url=origin,headers={'Origin':origin,'X-Xel-Request':'1'}) as client):
                    self.assertEqual(client.post('/api/login',json={'username':'fixture','password':'fixture-only-password'}).status_code,200)
                    self.assertTrue(client.get('/api/setup').json()['reviewed_c_imaging'])
                    previous=app.state.reviewed_image;cid=previous.connection.id;job=previous.attempt.job
                    decision={'connection':cid,'decision':'once'}
                    self.assertEqual(client.post('/api/sources/decision',json=decision).status_code,200)
                    with app.state.db.connect() as conn:
                        previous.used=True
                        previous.grant=storage.grant_snapshot(conn,1,'root')
                        previous._intent_stamp=current_operator_intent(conn,1,cid)
                        self.assertIsNotNone(previous._intent_stamp)
                        grant=json.dumps(previous.grant)
                        conn.execute("INSERT INTO jobs VALUES(?,1,?,'root','[]','image','interrupted',1,'paused')",(job,cid))
                        conn.execute("""INSERT INTO images(id,user_id,job_id,root_id,parts,filename,label,medium,fingerprint,source_fingerprint,size,sector,engine,status,created,root_identity,device,inode,map_device,map_inode)
                            VALUES(?,1,?,'root','["image"]','disk.img','fixture',?,?,?,?,?,?,'interrupted',1,?,1,3,1,4)""",(job,job,previous.connection.medium,previous.expected_digest,previous.connection.fingerprint,previous.record.size,previous.record.sector,ENGINE,grant))
                        conn.execute("""INSERT INTO archive_tasks(job_id,parent_device,parent_inode,root_identity,parent_parts,name,image_id,mode,byte_budget,selection,output_device,output_inode)
                            VALUES(?,1,2,?,'[]','image',?,'image',512,'null',1,5)""",(job,grant,job))
                    if scenario in ('invalid','early-intent'):
                        self.assertEqual(client.post('/api/sources/decision',json=decision).status_code,200)
                        with app.state.db.connect() as conn:
                            self.assertNotEqual(current_operator_intent(conn,1,cid),previous._intent_stamp)
                            if scenario=='invalid':conn.execute("UPDATE images SET map_inode=NULL WHERE id=?",(job,))
                    current[0]=fresh # no intervening withdrawal
                    setup=client.get('/api/setup').json()
                    if scenario=='invalid':
                        self.assertFalse(setup['reviewed_c_imaging_pending'] or setup['reviewed_c_imaging'])
                        self.assertIsNone(app.state.reviewed_image)
                        self.assertIn('e'*32,app.state.dplus_revoked_receipts)
                        continue
                    self.assertTrue(setup['reviewed_c_imaging_pending'])
                    if scenario=='early-intent':
                        self.assertFalse(setup['reviewed_c_imaging'])
                        with app.state.db.connect() as conn:self.assertIsNone(current_operator_intent(conn,1,cid))
                        continue
                    if scenario=='busy':
                        with app.state.db.connect() as conn:stamp=current_operator_intent(conn,1,cid)
                        app.state.jobs.scanning=True;current[0]=None
                        try:
                            self.assertIn(client.post('/api/sources/decision',json=decision).status_code,(403,409))
                            with app.state.db.connect() as conn:self.assertEqual(current_operator_intent(conn,1,cid),stamp)
                        finally:app.state.jobs.scanning=False
                        continue
                    self.assertEqual(client.post('/api/sources/decision',json=decision).status_code,200)
                    with app.state.db.connect() as conn:self.assertIsNotNone(current_operator_intent(conn,1,cid))
                    current[0]=DeploymentReview.parse(newer)
                    setup=client.get('/api/setup').json()
                    self.assertTrue(setup['reviewed_c_imaging_pending'])
                    self.assertFalse(setup['reviewed_c_imaging'])
                    self.assertIs(app.state.reviewed_image,previous)
                    self.assertIn('e'*32,app.state.dplus_revoked_receipts)
                    with app.state.db.connect() as conn:self.assertIsNone(current_operator_intent(conn,1,cid))
                    self.assertEqual(client.post('/api/sources/decision',json=decision).status_code,200)
                    self.assertTrue(client.get('/api/setup').json()['reviewed_c_imaging'])
                    self.assertEqual(app.state.reviewed_image.attempt.receipt,'9'*32)

    def test_normal_http_app_loads_only_authenticated_current_profile(self):
        from fastapi.testclient import TestClient
        from xel_importer.app import create_app
        row,_ = profile()
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); origin="https://127.0.0.1:8765"
            app=create_app(base/"state","D+",origin)
            with app.state.db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash("fixture-only-password"),))
            headers={"Origin":origin,"X-Xel-Request":"1"}
            with patch.object(DeploymentReview,"load",side_effect=FileNotFoundError):
                with TestClient(app,base_url=origin) as client:
                    assert client.post("/api/login",headers=headers,json={"username":"fixture","password":"fixture-only-password"}).status_code==200
                    assert not client.get("/api/setup").json()["reviewed_c_import"]
                    assert client.get("/api/sources").json()["sources"]==[]
                    with patch.object(DeploymentReview,"load",return_value=DeploymentReview.parse(row)), \
                         patch.object(DeploymentReview,"parent_pin",return_value=((1,2),1)), \
                         patch("xel_importer.dplus_adapter._ReviewedDynamicObservation.epoch",return_value="f"*32):
                        # Direct authenticated import calls must refresh the
                        # independent profile without a preceding setup GET.
                        denied=client.post("/api/imports/inventory",headers=headers,json={"connection":"unreviewed","root":"root","name":"import"})
                        self.assertEqual(denied.status_code,403)
                        self.assertIsNotNone(app.state.reviewed_import)
                        setup=client.get("/api/setup").json()
                        self.assertTrue(setup["reviewed_c_import"] and setup["reviewed_c_imaging"])
                        self.assertFalse(setup["live_usb"])
                        sources=client.get("/api/sources").json()["sources"]
                        self.assertEqual(len(sources),1)
                        self.assertEqual(sources[0]["authorization"],"ask")
                        self.assertTrue(sources[0]["reviewed_c_import"] and sources[0]["reviewed_c_imaging"])
                        denied=client.post("/api/imports/inventory",headers=headers,json={"connection":sources[0]["id"],"root":"root","name":"import"})
                        self.assertEqual(denied.status_code,403)
