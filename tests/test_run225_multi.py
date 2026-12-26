"""One ordinary queue, two independent disposable D+ observations."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_dplus_hotplug import source,policy_row
from test_dplus_profile import profile
from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.dplus_hotplug import admit,HostHotplugPolicy
from xel_importer.dplus_profile import DeploymentReview,DeploymentGrantBroker
from xel_importer.dplus_adapter import _ReviewedDynamicObservation


def envelope():
    first,policy=profile()
    first['image']=None
    req,_=admit(HostHotplugPolicy.parse(policy_row(allowed_ports=['usb1/3'])),
        source(host_name='sdc',port='usb1/3',dev=(8,32),diskseq=92,
               sysfs_path=source().sysfs_path.replace('1-2','1-3').replace('sdb','sdc')))
    second=dict(first,request=req.row(),epoch='e'*32)
    second['import']=dict(name='other',preflight='c'*32,job='d'*32)
    return dict(version=2,purpose='disposable-dplus-imports',
        slots=[dict(slot=0,review=first),dict(slot=1,review=second)]),policy


def load(row):
    with patch('xel_importer.dplus_profile.trusted_json',return_value=row):
        return DeploymentReview.load()


class MultiTests(unittest.TestCase):
    def test_only_active_import_survives_review_deadline(self):
        from xel_importer.active_transfer import transfer_scope, pulse, intent_running, preserve_intent
        raw,_=envelope()
        multi=load(raw)
        first,other=multi.entries
        _,review=first
        job=review.import_review[2]
        stamp=(review.expires,27)
        with transfer_scope(review,(1,'cid',stamp)):
            with patch('time.time',return_value=max(r.expires for _,r in (first,other))+1):
                self.assertEqual(load(raw).entries,(first,))
                pulse(review)
                self.assertTrue(intent_running(job,1,'cid',stamp))
                self.assertTrue(preserve_intent(1,'cid',stamp[0]))
                self.assertFalse(intent_running(job,1,'cid',(stamp[0],28)))
                self.assertFalse(intent_running(job,1,'new',stamp))
                self.assertFalse(intent_running(review.import_review[1],1,'cid',stamp))
                raw['slots'][0]['review']['import']['name']='changed'
                with self.assertRaises(ValueError):load(raw)
        self.assertFalse(intent_running(job,1,'cid',stamp))

    def test_inventory_rechecks_slot_while_peer_keeps_registry_pinned(self):
        from dataclasses import replace
        profile_set=load(envelope()[0])
        with tempfile.TemporaryDirectory() as folder,patch.object(DeploymentReview,'parent_pin',return_value=((1,2),3)),patch.object(
                _ReviewedDynamicObservation,'_observe_epoch',lambda o:o.required_epoch):
            db=Database(Path(folder))
            registry,imports,_=profile_set.compose(db)
            try:
                first,peer=imports.routes.values()
                binding,review=first.slot
                changed=replace(profile_set,entries=((binding,replace(review,expires=review.expires-1)),peer.slot))
                for current in (changed,replace(profile_set,entries=(peer.slot,))):
                    with patch.object(DeploymentReview,'load',return_value=current):
                        peer.check_deployment_review()
                        with self.assertRaises(SourceDenied):first.check_deployment_review()
                with (patch.object(DeploymentReview,'load',return_value=profile_set),
                      patch('time.time',return_value=review.expires)):
                    with self.assertRaises(SourceDenied):first.check_deployment_review()
                with patch.object(DeploymentReview,'load',return_value=changed),patch.object(first,'bind_operator_intent') as bind:
                    with self.assertRaises(SourceDenied):
                        first.bind_preview_scope(first.connection.id,1,first.root,first.parts,first.name)
                    bind.assert_not_called()
                first.preflight_used=True
                first.volumes=()
                with patch.object(first,'_local',return_value=True):
                    with patch.object(DeploymentReview,'load',return_value=changed):
                        with self.assertRaises(SourceDenied):first.record_preview(None)
                        self.assertIsNone(first._preview_plan)
                    with patch.object(DeploymentReview,'load',return_value=profile_set):
                        plan=first.record_preview(None)
                        self.assertEqual(first.require_plan(plan),plan)
                    with patch.object(DeploymentReview,'load',return_value=changed):
                        with self.assertRaises(SourceDenied):first.require_plan(plan)
                        with self.assertRaises(SourceDenied):first.require_plan(None)
                with (patch.object(DeploymentReview,'load',side_effect=[profile_set,changed]),
                      patch.object(first,'_scope'),patch.object(first,'_local',return_value=True),
                      patch.object(first,'inspect',return_value=(first.connection,[],[]))):
                    first.volumes=()
                    with self.assertRaises(SourceDenied):first.inventory_page(first.connection.id,1,2,None)
                    self.assertIsNone(first._inventory_page)
            finally:registry.shutdown()

    def test_queued_slot_uses_only_an_existing_preview_when_workers_full(self):
        from xel_importer.importer import ImportEngine,ImportDenied
        from xel_importer.jobs import JobManager
        reviews=load(envelope()[0])
        with tempfile.TemporaryDirectory() as folder,patch.object(DeploymentReview,'parent_pin',return_value=((1,2),3)),patch.object(
                _ReviewedDynamicObservation,'_observe_epoch',lambda o:o.required_epoch):
            db=Database(Path(folder))
            registry,imports,_=reviews.compose(db)
            engine=ImportEngine(db,imports)
            manager=JobManager(db,engine,None)
            engine.manager=manager
            try:
                first,peer=imports.routes.values()
                cid=first.connection.id
                device=first.connection.device
                route=engine._bound(cid)
                with (manager.lock,patch.object(DeploymentReview,'load',return_value=reviews),
                      patch.object(first,'_local',return_value=True),patch.object(first,'_open') as reader,
                      patch('xel_importer.performance.limits',return_value=dict(memory_bytes=100,memory_used=0)) as limits):
                    manager.active={'a':(peer.connection.device,False,None),'b':('other',False,None)}
                    first.preflight_used=True
                    from xel_importer.native_reader import NativeEntry,NativeVolume,Slice
                    entry=NativeEntry(('queued.txt',),'file',16,None,None,7)
                    first.volumes=(NativeVolume('volume-01','test','ext4',(entry,),Slice(0,4096),4096),)
                    plan=first.record_preview(None)
                    with self.assertRaises(ImportDenied):route._plan(1,cid,None,255)
                    with self.assertRaises(SourceDenied):route._plan(1,cid,None,255,confirmed='0'*64)
                    result=route._plan(1,cid,None,255,confirmed=plan)
                    self.assertEqual(result[0].id,cid)
                    self.assertEqual([e['path'] for e in result[2]],[['volume-01'],['volume-01','queued.txt']])
                    with self.assertRaises(SourceDenied):route._plan(1,cid,[['volume-01']],255,confirmed=plan)
                    manager.active['a']=(device,False,None)
                    with self.assertRaises(ImportDenied):route._plan(1,cid,None,255,confirmed=plan)
                    manager.active['a']=(peer.connection.device,False,None)
                    limits.return_value['memory_used']=95
                    with self.assertRaises(ImportDenied):route._plan(1,cid,None,255,confirmed=plan)
                    limits.return_value['memory_used']=0
                    first.volumes=('changed',)
                    with self.assertRaises(SourceDenied):route._plan(1,cid,None,255,confirmed=plan)
                    first.volumes=None
                    with self.assertRaises(SourceDenied):route._plan(1,cid,None,255,confirmed=plan)
                    self.assertFalse(manager.preview_active)
                    reader.assert_not_called()
            finally:
                with manager.lock:manager.active.clear()
                manager.shutdown()
                engine.shutdown()
                registry.shutdown()

    def test_conflicts_denied(self):
        for key in ('slot','request','epoch','name','preflight','job','image','operator','path'):
            row,_=envelope()
            a,b=row['slots']
            if key=='slot':b[key]=0
            elif key in ('request','epoch'):b['review'][key]=a['review'][key]
            elif key in ('name','preflight','job'):b['review']['import'][key]=a['review']['import'][key]
            elif key=='image':b['review'][key]=profile()[0][key]
            elif key=='operator':b['review'][key]=2
            else:b[key]='/tmp/socket'
            with self.subTest(key=key),self.assertRaises(ValueError):load(row)

    def test_expired_peer_keeps_unchanged_review_and_intent(self):
        row,policy=envelope()
        original=load(row)
        row['slots'][0]['review']['expires']=1
        updated=load(row)
        self.assertEqual(updated.entries,original.entries[1:])
        with tempfile.TemporaryDirectory() as folder,patch.object(DeploymentReview,'parent_pin',return_value=((1,2),3)),patch.object(
                _ReviewedDynamicObservation,'_observe_epoch',lambda o:o.required_epoch):
            db=Database(Path(folder))
            registry,imports,_=original.compose(db)
            try:
                a,b=registry.discover()
                with db.connect() as conn:conn.execute("INSERT INTO users VALUES(1,'user','x')")
                registry.decide(b.id,1,'once')
                _,fresh,_=updated.compose(db,registry,imports)
                self.assertIs(fresh.choose(b.id),imports.choose(b.id))
                self.assertEqual(registry.describe(b.id,1)['authorization'],'once')
                self.assertFalse(imports.choose(a.id).source_current(imports.choose(a.id).record))
            finally:registry.shutdown()

    def test_replacing_peer_twice_never_reactivates_withdrawn_slot(self):
        row,_=envelope()
        reviews=load(row)
        absent=set()
        with tempfile.TemporaryDirectory() as folder,patch.object(DeploymentReview,'parent_pin',return_value=((1,2),3)),patch.object(
                _ReviewedDynamicObservation,'_observe_epoch',lambda o:None if o.record in absent else o.required_epoch):
            db=Database(Path(folder))
            registry,imports,_=reviews.compose(db)
            try:
                a,b=registry.discover()
                absent.add(imports.choose(a.id).record)
                self.assertEqual(registry.discover(),[b])
                for i in range(2):
                    imp=row['slots'][1]['review']['import']
                    imp.update(job=f'worker{i}',preflight=f'prepare{i}')
                    _,imports,_=load(row).compose(db,registry,imports)
                    self.assertEqual([c.port for c in registry.discover()],[b.port])
                    absent.clear()
            finally:registry.shutdown()

    def test_blocked_shutdown_revokes_both_grants_even_with_live_helpers(self):
        from xel_importer.diagnostics import activation
        reviews=load(envelope()[0])
        with tempfile.TemporaryDirectory() as folder,patch.object(DeploymentReview,'parent_pin',return_value=((1,2),3)),patch.object(
                _ReviewedDynamicObservation,'_observe_epoch',lambda o:o.required_epoch):
            db=Database(Path(folder))
            with db.connect() as conn:conn.execute("INSERT INTO users VALUES(1,'user','test')")
            registry,imports,_=reviews.compose(db)
            try:
                for source in registry.discover():registry.approve(source.id,1)
                result=dict(protocol='generation-v2',enabled=False,state='blocked',active=True)
                with patch('xel_importer.dplus_multi.slot_control',return_value=result):
                    self.assertEqual(registry.set_enabled(False),result)
                    self.assertFalse(registry.discover())
                    self.assertTrue(activation(db,'D+',registry)['release_unconfirmed'])
                with db.connect() as conn:
                    self.assertFalse(conn.execute('SELECT 1 FROM source_grants').fetchone())
                    self.assertFalse(conn.execute('SELECT 1 FROM c_grant_expiry').fetchone())
                with patch('xel_importer.dplus_multi.slot_control',side_effect=RuntimeError):
                    self.assertTrue(activation(db,'D+',registry)['release_unconfirmed'])
            finally:registry.shutdown()

    def test_absent_profile_still_reports_blocked_manager_or_prior_quarantine(self):
        from xel_importer.diagnostics import activation
        from xel_importer.dplus_adapter import DplusAdapter
        with tempfile.TemporaryDirectory() as folder,patch('xel_importer.dplus_adapter.helper_health',return_value={
                'state':'unavailable','protected':0,'candidates':0}):
            db=Database(Path(folder))
            status=dict(ok=True,protocol='generation-v2',enabled=True,state='blocked',active=True)
            with patch('xel_importer.dplus_hotplug.manager_request',return_value=status):
                self.assertTrue(activation(db,'D+',DplusAdapter())['release_unconfirmed'])
                status.update(enabled=False,active=False,state='disabled')
                self.assertFalse(activation(db,'D+',DplusAdapter())['release_unconfirmed'])
                with db.connect() as c:
                    c.execute("INSERT INTO devices VALUES('c-reader-old','name','model',NULL,'usb1/2')")
                    c.execute("INSERT INTO source_quarantine VALUES('c-reader-old','review',1)")
                self.assertTrue(activation(db,'D+',DplusAdapter())['release_unconfirmed'])

    def test_quarantine_survives_loss_of_all_reported_observations(self):
        from xel_importer.diagnostics import activation
        from xel_importer.jobs import quarantine_source
        reviews=load(envelope()[0])
        with tempfile.TemporaryDirectory() as folder,patch.object(DeploymentReview,'parent_pin',return_value=((1,2),3)),patch.object(
                _ReviewedDynamicObservation,'_observe_epoch',lambda o:o.required_epoch):
            db=Database(Path(folder))
            registry,imports,_=reviews.compose(db)
            try:
                a,b=registry.discover()
                with patch('xel_importer.dplus_multi.slot_control',return_value=dict(
                        enabled=True,state='active',active=True,protocol='generation-v2')):
                    self.assertFalse(activation(db,'D+',registry)['release_unconfirmed'])
                quarantine_source(db,a.id,'unit test')
                self.assertTrue(activation(db,'D+',registry)['release_unconfirmed'])
                with patch.object(_ReviewedDynamicObservation,'_observe_epoch',return_value=None):
                    result=activation(db,'D+',registry)
                    self.assertTrue(result['release_unconfirmed'])
                    self.assertNotIn('disabled',result['note'])
                with self.assertRaises(RuntimeError):registry.set_enabled(False)
            finally:registry.shutdown()

    def test_restarting_helper_needs_fresh_epoch_and_both_receipts(self):
        from xel_importer.generation_journal import JournalStore
        from xel_importer.dplus_mounted import ReviewedSlot
        row,_=envelope()
        reviews=load(row)
        binding,review=reviews.entries[0]
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            journal=JournalStore(root,expected_uid=root.stat().st_uid)
            journal.initialize()
            journal.reserve(binding)
            def issue():
                current=load(row)
                restarted=JournalStore(root,expected_uid=root.stat().st_uid)
                with patch.object(DeploymentReview,'load',return_value=current):
                    slot=ReviewedSlot(restarted,binding,current.entries[0][1],lambda:True)
                    slot.revoke()
            issue()
            with self.assertRaises(SourceDenied):issue()
            data=row['slots'][0]['review']
            data['epoch']='1'*32
            with self.assertRaises(SourceDenied):issue()
            data['import']['preflight']='2'*32
            with self.assertRaises(SourceDenied):issue()
            data['import']['job']='3'*32
            issue()
            data['epoch']='4'*32
            data['import'].update(preflight='b'*32,job='5'*32)
            with self.assertRaises(SourceDenied):issue()

    def test_generation_removal_stops_only_its_mounted_supervision(self):
        from xel_importer.generation_journal import JournalStore
        from xel_importer.dplus_mounted import ReviewedSlot
        row,_=envelope()
        reviews=load(row)
        with tempfile.TemporaryDirectory() as folder,patch.object(DeploymentReview,'load',return_value=reviews):
            root=Path(folder)
            journal=JournalStore(root,expected_uid=root.stat().st_uid)
            journal.initialize()
            for binding,_ in reviews.entries:journal.reserve(binding)
            a,b=[ReviewedSlot(journal,binding,review,lambda:True) for binding,review in reviews.entries]
            self.assertTrue(a.current() and b.current())
            journal.remove(0,a.binding.request.generation)
            self.assertFalse(a.current())
            self.assertTrue(b.current())
            b.revoke()
            self.assertFalse(b.current())

    def test_slot_helper_cannot_follow_replaced_profile_or_revive(self):
        row,policy=envelope()
        binding,review=load(row).entries[0]
        with patch('xel_importer.dplus_profile.trusted_json',return_value=row):
            broker=DeploymentGrantBroker(Path('/unused'),policy,None,None,binding=binding,slot_review=review)
            old=broker.issue(review.epoch,'a'*32,1,'root',policy.peer_uid)
            self.assertEqual(broker.checks(old),(True,True))
            row['slots'][1]['review']['import']['name']='other-destination'
            self.assertEqual(broker.checks(old),(True,True))
            scope=row['slots'][0]['review']['import']
            scope.update(preflight='1'*32,job='2'*32)
            with self.assertRaises(SourceDenied):
                broker.issue(review.epoch,'1'*32,1,'root',policy.peer_uid)
            scope.update(preflight='a'*32,job='b'*32)
            self.assertEqual(broker.checks(old),(False,False))
            with self.assertRaises(SourceDenied):
                broker.issue(review.epoch,'b'*32,1,'root',policy.peer_uid)
        with self.assertRaises(SourceDenied):
            DeploymentGrantBroker(Path('/unused'),policy,None,None,binding=binding)

    def test_helpers_cannot_select_peer_or_reuse_single_profile(self):
        row,policy=envelope()
        binding,review=load(row).entries[0]
        broker=DeploymentGrantBroker(Path('/unused'),policy,None,None,binding=binding,slot_review=review)
        with patch('xel_importer.dplus_profile.trusted_json',return_value=row):
            self.assertEqual(broker._current(),review)
            other=row['slots'][1]['review']
            with self.assertRaises(SourceDenied):
                broker.issue(other['epoch'],other['import']['job'],1,'root',10001)
        with patch('xel_importer.dplus_profile.trusted_json',return_value=row['slots'][0]['review']):
            with self.assertRaises(SourceDenied):broker._current()

    def test_distinct_routes_with_independent_withdrawal(self):
        from xel_importer.importer import ImportEngine
        profile_set=load(envelope()[0])
        with tempfile.TemporaryDirectory() as folder,patch.object(DeploymentReview,'parent_pin',return_value=((1,2),3)),patch.object(
                _ReviewedDynamicObservation,'_observe_epoch',lambda o:o.required_epoch):
            db=Database(Path(folder))
            registry,imports,img=profile_set.compose(db)
            engine=ImportEngine(db,imports)
            try:
                self.assertIsNone(img)
                a,b=registry.discover()
                self.assertNotEqual(a.device,b.device)
                first,second=(engine._bound(c.id).adapter for c in (a,b))
                self.assertIs(engine.adapter,imports)
                self.assertNotEqual(first.socket_path,second.socket_path)
                self.assertNotEqual(first.authority_uid,second.authority_uid)
                with self.assertRaises(SourceDenied):imports.choose('other')
                with self.assertRaises(SourceDenied):imports.bind_preview_scope(b.id,1,'root',[],'import')
                with patch.object(_ReviewedDynamicObservation,'_observe_epoch',
                        lambda o:None if o.record==first.record else o.required_epoch):
                    self.assertFalse(first.source_current(first.record))
                self.assertEqual(registry.discover(),[b])
                self.assertTrue(second.source_current(second.record))
                registry.shutdown()
                self.assertFalse(second.source_current(second.record))
            finally:
                engine.shutdown()
                registry.shutdown()


class Cancellation(unittest.TestCase):
    def test_require_separate_transfer_and_release_replies_on_withdrawal(self):
        import socket,threading,json
        from xel_importer.c_client import QualificationReader
        for reply,confirmed in [(b'{"ok":true,"released":true}\n',True),
                                 (b'',False),(b'{"ok":1,"released":1}\n',False),(b'{"ok":true,"published":true}\n',False)]:
            left,right=socket.socketpair()
            client=QualificationReader.__new__(QualificationReader)
            client.sock=left;client.stream=left.makefile('rwb');client.mounted=True
            client.released=client._release_only=False;client.lock=threading.RLock()
            client.record=None
            calls=iter([True,False])
            client.authorized=lambda _:next(calls)
            seen=[]
            def serve():
                with right,right.makefile('rb') as stream:
                    seen.append(json.loads(stream.readline())['op'])
                    data=stream.readline()
                    if data:
                        seen.append(json.loads(data)['op'])
                        right.sendall(b'{"ok":false}\n'+reply)
            with self.subTest(reply=reply):
                left.settimeout(2);right.settimeout(3)
                server=threading.Thread(target=serve);server.start()
                with self.assertRaises(SourceDenied):client.mounted_import('e'*64)
                self.assertEqual(client.close(),confirmed)
                server.join(4)
                self.assertEqual(seen,['mounted-import','release'])

class ReleasedTransferTests(unittest.TestCase):
    def test_receipt_is_persistent_and_exact_and_fails_closed(self):
        import os
        from xel_importer.generation_journal import JournalStore, release_key
        with tempfile.TemporaryDirectory() as tmp:
            journal=JournalStore(tmp,expected_uid=os.getuid())
            journal.initialize()
            key=release_key('b'*32,1,'c'*64)
            self.assertFalse(journal.released(key))
            journal.record_release(key)
            self.assertTrue(JournalStore(tmp,expected_uid=os.getuid()).released(key))
            for bad in (('a'*32,1,'c'*64),('b'*32,2,'c'*64),('b'*32,1,'a'*64)):
                self.assertFalse(journal.released(release_key(*bad)))
            with self.assertRaises(SourceDenied):journal.released('../invalid')
            (Path(tmp)/'released.json').write_text('["invalid"]')
            with self.assertRaises(SourceDenied):journal.released(key)

class ServiceSlotTests(unittest.TestCase):
    def test_denies_non_reviewed_or_partial_sets(self):
        from xel_importer.dplus_service import assignments
        raw,policy=envelope()
        a,b=[entry[0] for entry in load(raw).entries]
        with self.assertRaises(SourceDenied):assignments((a,b),[(a,policy)],{})
        with self.assertRaises(SourceDenied):assignments((a,b),[(a,policy),(a,policy)],{})
        with self.assertRaises(SourceDenied):assignments((),[],{})
