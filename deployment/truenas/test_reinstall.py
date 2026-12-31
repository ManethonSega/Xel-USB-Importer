"""Reproduce the deleted-runtime failures through the installer menu.

TrueNAS, systemd, file ownership, hardware and health checks are simulated.
Receipts, installation commands, file copies and recovery decisions are real.
"""
import contextlib
import io
import errno
import json
import sys
import tempfile
import os
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import control
import dplus
import manager as m
import test_setup

entry = runpy.run_path(str(Path(__file__).with_name('__main__.py')))
installer = entry['run']


class Payload(test_setup.TestPayload):
    def unpack(self, path, system_only=False, portal_only=False):
        if portal_only:
            (path / 'portal').write_bytes(b'disposable portal')
        else:
            super().unpack(path, system_only)


class Server(test_setup.Server):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.datasets = {}
        self.share_id = 332
        self.account_id = 72
        self.owners = {}

    def call(self, op, *args, **kw):
        if op == 'group.query':
            return []
        if op == 'filesystem.setperm':
            path = Path(args[0]['path'])
            assert path.is_relative_to(m.MNT)
            self.owners[path] = args[0]['uid']
            path.chmod(int(args[0]['mode'], 8))
        if op in ('app.stop', 'app.start'):
            self.apps[0]['state'] = 'STOPPED' if op == 'app.stop' else 'RUNNING'
            return True
        if op == 'initshutdownscript.query':
            return [s.copy() for s in self.scripts if s['comment'] == args[0][0][2]]
        if op == 'initshutdownscript.create':
            self.scripts.append(dict(args[0], id=len(self.scripts) + 1))
            return self.scripts[-1]
        if op == 'initshutdownscript.delete':
            self.scripts[:] = [s for s in self.scripts if s['id'] != args[0]]
            return True
        if op == 'initshutdownscript.update':
            next(s for s in self.scripts if s['id'] == args[0]).update(args[1])
            return True
        if op == 'pool.dataset.query' and args and args[0]:
            name = args[0][0][2]
            if name in self.datasets:
                return [dict(self.datasets[name], locked=False, available={'parsed': 100 << 30},quota={'parsed': 150 << 30})]
        result = super().call(op, *args, **kw)
        if op == 'pool.dataset.create':
            self.datasets[result['id']] = result.copy()
        if op == 'user.create':
            self.account_id += 1
            result.update(id=self.account_id, uid=args[0].get('uid', 3131))
        if op == 'sharing.smb.create':
            self.share_id += 1
            result.update(id=self.share_id, enabled=True)
        return result


def simulated_service(manager, receipt, stop=False):
    cmd = ['/usr/bin/systemd-run', '--unit=xel-' + receipt['id'],
           '/usr/bin/python3', '-I', str(manager.folder(receipt) / 'control.pyz')]
    control.startup(manager, receipt, None if stop else cmd)


class SetupDuringPoll(unittest.TestCase):
    def test_idle_controller_does_not_exclude_installer(self):
        class EndOfPoll(BaseException):
            pass

        # Model exclusive abstract Unix sockets without claiming real host locks.
        held = set()

        class Socket(contextlib.AbstractContextManager):
            def __init__(self, *args):
                self.name = None

            def bind(self, name):
                if name in held:
                    raise OSError(errno.EADDRINUSE, 'already bound')
                held.add(name)
                self.name = name

            def close(self):
                held.discard(self.name)

            def __exit__(self, *args):
                self.close()

        acquired = []

        def check_status(manager, receipt):
            try:
                with entry['socket_lock']():
                    acquired.append(True)
            finally:
                raise EndOfPoll

        with tempfile.TemporaryDirectory() as work, contextlib.ExitStack() as stack:
            base = Path(work)
            r = dict(id='b' * 32, current='v' + '1' * 12, method='C', ready=True)
            (base / 'receipt.json').write_text(json.dumps(r))
            fake = SimpleNamespace(base=base, locate=lambda: r, apps=lambda: [dict(state="RUNNING")])
            api = SimpleNamespace(Client=lambda **kw: contextlib.nullcontext(object()))
            stack.enter_context(patch.dict(sys.modules, truenas_api_client=api))
            stack.enter_context(patch.object(sys, 'argv', [str(base / r['current'] / 'control.pyz')]))
            stack.enter_context(patch.object(m, 'Manager', return_value=fake))
            stack.enter_context(patch.object(m, 'safe_directory'))
            stack.enter_context(patch.object(control.socket, 'socket', Socket))
            stack.enter_context(patch.object(control, 'status', check_status))
            stack.enter_context(patch.object(control.time, 'sleep', side_effect=[None, EndOfPoll()]))
            with self.assertRaises(EndOfPoll):
                control.run()
            self.assertTrue(acquired, 'background status poll blocked the installer')
            with entry['socket_lock']():
                with self.assertRaisesRegex(m.Stop, 'another shell'):
                    with entry['socket_lock']():
                        self.fail('permitted concurrent installers')
            self.assertFalse(held)

    def test_wait_for_old_controller_poll(self):
        # The previous release held the lock for the duration of a poll.
        contended = []

        class OldController(contextlib.AbstractContextManager):
            def bind(self, name):
                if name == b'\0xel-truenas-install':
                    contended.append(name)
                    if len(contended) == 1:
                        raise OSError(errno.EADDRINUSE, 'already bound')

            def __exit__(self, *args):
                pass

        with patch.object(control.socket, 'socket', return_value=OldController()), \
                patch.object(control.time, 'sleep', side_effect=[None, AssertionError('stalled')]), \
                contextlib.redirect_stdout(io.StringIO()), entry['socket_lock']():
            self.assertEqual(len(contended), 2)



class Reinstall(unittest.TestCase):
    def setUp(self):
        test_setup.Install.setUp(self)
        self.server = Server()
        self.payload = Payload()
        self.payload.path = self.base / 'payload.zip'
        with zipfile.ZipFile(self.payload.path, 'x') as out:
            out.writestr('dplus.tar', b'disposable app runtime')
        self.manager = m.Manager(self.server, self.payload, lambda msg: None)
        self.assertIsNone(self.manager.locate())
        # Exercise the actual startup record reconciliation, never call systemctl.
        for p in (patch.object(m.Manager, 'service', simulated_service),
                  patch.object(control, 'status', return_value={'requested': {'cpu': 2, 'ram_gib': 4}})):
            p.start()
            self.addCleanup(p.stop)
        # Model only uid changes for disposable paths so the D+ tests run unprivileged.
        owners = self.server.owners
        stat = Path.stat

        def fake_chown(path, uid, gid):
            self.assertTrue(Path(path).is_relative_to(self.base))
            owners[Path(path)] = uid

        def fake_stat(path, *a, **kw):
            st = stat(path, *a, **kw)
            if path.is_relative_to(self.base):
                fields = list(st)
                fields[4] = owners.get(path, 0)
                return os.stat_result(fields)
            return st

        for p in (patch.object(os, 'chown', fake_chown), patch.object(os, 'fchown'),
                  patch.object(Path, 'is_mount', lambda path: path.is_relative_to(self.base)
                               and str(path.relative_to(self.base)) in self.server.datasets),
                  patch.object(Path, 'stat', fake_stat)):
            p.start()
            self.addCleanup(p.stop)

    def launch(self, *answers):
        out = io.StringIO()
        with patch('builtins.input', side_effect=answers), contextlib.redirect_stdout(out):
            installer(self.server, SimpleNamespace(check=False), self.payload)
        return out.getvalue()

    def retained(self, method):
        if method == 'C':
            old = self.manager.install('Apps')
            private = self.manager.folder(old) / 'state.raw'
        else:
            old = dplus.deploy(self.manager, None, 'install', 'Apps')
            private = self.manager.base / old.get('state', 'app-state') / 'state.sqlite'
        private.write_bytes(b'old jobs and settings')
        archive = Path(old['share']['path'])
        for name in ('saved.img', 'damage.map', 'paused.partial', 'import.txt'):
            (archive / name).write_bytes(name.encode())
        self.snapshot = {p: (p.stat().st_ino, p.read_bytes()) for p in archive.iterdir()}
        self.assertEqual(len(self.server.scripts), 1)
        return old

    def manual_delete(self):
        # The owner deleted the app and guest outside Xel. The retained files
        # and enabled startup entry survive. A later attempt also lost the share.
        self.server.vms.clear()
        self.server.apps.clear()
        self.server.pci.update(available=False, drivers=['xhci-pci-renesas'])

    def assert_recovered(self, old, method):
        s = self.server
        r = self.manager.locate()
        self.assertTrue(r['ready'])
        self.assertEqual(r.get('method', 'C'), method)
        self.assertEqual(len(s.apps), 1)
        self.assertEqual(s.apps[0]['state'], 'RUNNING')
        self.assertTrue(self.manager.portal_owned())
        self.assertEqual(len(s.scripts), 1)
        self.assertTrue(s.scripts[0]['enabled'])
        self.assertIn(r['current'], s.scripts[0]['command'])
        self.assertEqual(r['share']['path'], old['share']['path'])
        self.assertEqual(len(s.users), 1)
        if method=='D+' and old['share']['id'] is None:
            self.assertFalse(s.shares)
            self.assertIsNone(r['share']['id'])
        else:
            self.assertEqual(len(s.shares), 1)
            self.assertEqual(s.shares[0]['id'], r['share']['id'])
            self.assertEqual(s.shares[0]['path'], old['share']['path'])
            self.assertFalse(s.shares[0]['browsable'])
            self.assertTrue(s.shares[0]['enabled'])
        if method == 'C':
            self.assertEqual(len(s.vms), 1)
            self.assertEqual(self.manager.validate(r)['status']['state'], 'RUNNING')
            private = self.manager.folder(r) / 'state.raw'
        else:
            self.assertFalse(s.vms)
            private = self.manager.base / r.get('state', 'app-state') / 'state.sqlite'
        self.assertEqual(private.read_bytes(), b'old jobs and settings')
        self.assertEqual(s.events.count('pool.dataset.create'), 2)
        self.assertNotIn('pool.dataset.delete', s.events)
        for p, expected in self.snapshot.items():
            self.assertEqual((p.stat().st_ino, p.read_bytes()), expected)
        return r

    def test_c_manual_deletion_missing_share_and_old_receipt(self):
        old = self.retained('C')
        # The deployed 23H receipt had no separately stored numeric uid.
        old['share'].pop('uid', None)
        m.save(self.manager.base, old)
        self.manual_delete()
        self.server.shares.clear()
        menu = self.launch('6', 'REINSTALL')
        self.assertIn('reinstall', menu.lower())
        updated = self.assert_recovered(old, 'C')
        self.assertNotEqual(updated['current'], old['current'])
        self.assertNotEqual(updated['share']['id'], old['share']['id'])
        self.assertEqual((self.manager.folder(old) / 'state.raw').read_bytes(), b'old jobs and settings')

    def test_missing_share_account_restores_same_owner(self):
        old = self.retained('C')
        self.manual_delete()
        self.server.users.clear()
        self.server.shares.clear()
        self.launch('6', 'REINSTALL')
        restored = self.assert_recovered(old, 'C')
        self.assertNotEqual(restored['share']['account'], old['share']['account'])
        self.assertEqual(self.server.users[0]['id'], restored['share']['account'])
        self.assertEqual(self.server.users[0]['uid'], Path(old['share']['path']).stat().st_uid)
        self.assertEqual(self.server.events.count('filesystem.setperm'), 1)

    def test_preexisting_uid_collision_preserves_files_and_permissions(self):
        old = self.retained('C')
        self.manual_delete()
        self.server.shares.clear()
        self.server.users[0].update(id=420, username='foreign')
        self.server.events.clear()
        with self.assertRaises(m.Stop):
            self.launch('6', 'REINSTALL')
        self.assertEqual(self.server.users[0]['username'], 'foreign')
        self.assertFalse(any(op.endswith(('.create', '.delete', '.update', '.setperm'))
                             for op in self.server.events))
        self.assertEqual(self.manager.locate(), old)
        for p, expected in self.snapshot.items():
            self.assertEqual((p.stat().st_ino, p.read_bytes()), expected)

    def test_old_share_owner_changed_no_permission_updates(self):
        old = self.retained('D+')
        self.manual_delete()
        archive = Path(old['share']['path'])
        self.server.owners[archive] = 6310
        self.server.events.clear()
        with self.assertRaisesRegex(m.Stop, 'owner'):
            self.launch('6', 'REINSTALL')
        self.assertEqual(archive.stat().st_uid, 6310)
        self.assertFalse(any(op.endswith(('.create', '.delete', '.update', '.setperm'))
                             for op in self.server.events))
        self.assertEqual(self.manager.locate(), old)
        for p, expected in self.snapshot.items():
            self.assertEqual((p.stat().st_ino, p.read_bytes()), expected)

    def test_owner_changed_and_former_account_missing(self):
        old = self.retained('C')
        self.manual_delete()
        self.server.users.clear()
        archive = Path(old['share']['path'])
        self.server.owners[archive] = 6301
        self.server.events.clear()
        with self.assertRaises(m.Stop):
            self.launch('6', 'REINSTALL')
        self.assertEqual(archive.stat().st_uid, 6301)
        self.assertFalse(self.server.users, 'unexpected account created')
        self.assertEqual(self.manager.locate(), old)
        self.assertNotIn('filesystem.setperm', self.server.events)

    def test_failed_upgrade_restores_previous_c(self):
        old = self.retained('C')
        with patch.object(m, 'healthy', side_effect=[False, True, True]), self.assertRaises(m.Stop):
            self.launch('6', 'REINSTALL')
        updated = self.assert_recovered(old, 'C')
        self.assertEqual(updated['current'], old['current'])

    def test_failed_upgrade_restores_previous_dplus(self):
        old = self.retained('D+')
        with patch.object(m, 'healthy', return_value=False), self.assertRaises(m.Stop):
            self.launch('6', 'REINSTALL')
        updated = self.assert_recovered(old, 'D+')
        self.assertEqual(updated['current'], old['current'])
        self.assertEqual(updated.get('state'), old.get('state'))

    def test_c_interrupted_reinstall_retries_without_duplicate_guest(self):
        old = self.retained('C')
        self.manual_delete()
        self.server.fail = 'vm.start'
        with self.assertRaises(RuntimeError):
            self.launch('6', 'REINSTALL')
        self.assertFalse(self.manager.locate()['ready'])
        self.server.fail = None
        self.launch('INSTALL')
        self.assert_recovered(old, 'C')
        self.assertEqual(self.server.events.count('vm.create'), 2)

    def test_dplus_interrupted_reinstall_retry_after_failed_web_start(self):
        old = self.retained('D+')
        self.manual_delete()
        with patch.object(m, 'healthy', return_value=False), self.assertRaises(m.Stop):
            self.launch('6', 'REINSTALL')
        self.launch('6', 'REINSTALL')
        self.assert_recovered(old, 'D+')

    def test_remove_and_reinstall_retains_data_and_single_startup(self):
        old = self.retained('C')
        self.launch('5', 'REMOVE')
        self.assertFalse(self.server.scripts or self.server.apps or self.server.vms)
        self.assertFalse(self.server.shares[0]['enabled'])
        self.assertTrue(self.server.users[0]['locked'])
        self.launch('6', 'REINSTALL')
        self.assert_recovered(old, 'C')
        self.assertFalse(self.server.users[0]['locked'])

    def test_check_and_repair_recovers_missing_guest(self):
        old = self.retained('C')
        self.manual_delete()
        self.launch('1')
        self.assert_recovered(old, 'C')

    def test_dplus_reinstall_without_vm_and_remove(self):
        old = self.retained('D+')
        self.manual_delete()
        self.launch('6', 'REINSTALL')
        updated = self.assert_recovered(old, 'D+')
        self.assertNotEqual(updated['current'], old['current'])
        self.launch('5', 'REMOVE')
        self.assertFalse(self.server.scripts or self.server.apps or self.server.vms)
        for p, expected in self.snapshot.items():
            self.assertEqual((p.stat().st_ino, p.read_bytes()), expected)


class PendingChange(unittest.TestCase):
    """R3-02/03. Each retry starts from its own interrupted C installation."""
    retained = Reinstall.retained
    launch = Reinstall.launch

    def setUp(self):
        Reinstall.setUp(self)
        self.retained('C')
        (self.base / 'Trial').mkdir()
        original = self.server.call

        def call(op, *args, **kw):
            if op == 'vm.stop':
                self.assertFalse(args[1]['force'] or args[1]['force_after_timeout'])
            if op == 'vm.device.update':
                vm = self.server.vms[0]
                self.assertEqual(vm['status']['state'], 'STOPPED')
                self.assertFalse(vm['autostart'])
            if op == 'sharing.smb.update':
                # The single-share fixture updates the last row regardless of id.
                next(s for s in self.server.shares if s['id'] == args[0]).update(args[1])
                return True
            rows = original(op, *args, **kw)
            if op == 'pool.query':
                rows.append(dict(name='Trial', status='ONLINE'))
            if op == 'sharing.smb.query' and args and args[0]:
                key, _, value = args[0][0]
                return [s for s in rows if s[key] == value]
            return rows

        self.server.call = call
        self.launch('2', '2', 'DESTINATION')
        self.launch('3', 'UPDATE')  # Retain a genuine rollback target for option 4.
        self.old = self.manager.locate()
        trial = Path(self.old['extra'][0]['path']) / 'saved.img'
        self.assertEqual(trial.parent.parent, self.base / 'Trial')
        trial.write_bytes(b'Trial image')
        self.snapshot[trial] = (trial.stat().st_ino, trial.read_bytes())
        self.datasets = self.server.datasets.copy()
        # Power loss after the durable pending record, before changing any disk.
        with patch.object(m.Manager, 'switch', side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.launch('3', 'UPDATE')
        self.server.call('vm.start', self.old['vm'], {'overcommit': False})
        self.pending = self.manager.locate()
        self.assertTrue(self.pending['ready'])
        self.assertEqual(self.pending['restore'], self.pending['current'])
        self.assertEqual(self.pending['current'], self.old['current'])
        self.assertNotEqual(self.pending['pending'], self.old['current'])
        self.assertEqual(self.manager.validate(self.pending)['status']['state'], 'RUNNING')
        self.server.events.clear()

    def check_result(self, action):
        r = self.manager.locate()
        self.assertFalse({'pending', 'restore', 'adding'}.intersection(r))
        for marker in ('transition.json', 'reinstall.json'):
            self.assertFalse((self.manager.base / marker).exists())
        self.assertEqual(r['id'], self.old['id'])
        self.assertEqual(r['share'], self.old['share'])
        self.assertEqual(r['extra'], self.old['extra'])
        self.assertEqual(self.server.datasets, self.datasets)
        self.assertNotIn('pool.dataset.delete', self.server.events)
        for path, expected in self.snapshot.items():
            self.assertEqual((path.stat().st_ino, path.read_bytes()), expected)
        self.assertEqual((self.manager.folder(self.old) / 'state.raw').read_bytes(),
                         b'old jobs and settings')
        if action == '5':
            self.assertTrue(r['removed'])
            self.assertFalse(self.server.scripts or self.server.apps or self.server.vms)
            self.assertTrue(all(not s['enabled'] for s in self.server.shares))
            return
        self.assertTrue(r['ready'])
        self.assertEqual(len(self.server.scripts), 1)
        self.assertIn(r['current'], self.server.scripts[0]['command'])
        self.assertTrue(self.manager.portal_owned())
        self.assertEqual([app['state'] for app in self.server.apps], ['RUNNING'])
        if action == '7':
            self.assertEqual(r.get('method', 'C'), 'D+')
            self.assertEqual(self.server.vms[0]['status']['state'], 'STOPPED')
            state = self.manager.base / r['state'] / 'state.sqlite'
        else:
            vm = self.manager.validate(r)
            self.assertEqual(vm['status']['state'], 'RUNNING')
            self.assertTrue(vm['autostart'])
            state = self.manager.folder(r) / 'state.raw'
        self.assertEqual(state.read_bytes(), b'old jobs and settings')
        if action in ('3', '6'):
            self.assertNotEqual(r['current'], self.old['current'])
        if action == '4':
            self.assertEqual(r['current'], self.old['previous'])
        if action == '1':
            self.assertEqual(r['current'], self.old['current'])

    def test_reinstall_or_reproduce_6_5_3(self):
        # Reproduce the reported sequence only while a retry is still needed.
        failures = []
        for choice, answer in [('6', 'REINSTALL'), ('5', 'REMOVE'), ('3', 'UPDATE')]:
            try:
                self.launch(choice, answer)
                break
            except m.Stop as exc:
                failures.append((choice, str(exc)))
                self.assertEqual(self.manager.locate(), self.pending)
        self.assertEqual(failures, [])
        self.check_result('6')

    def test_repair(self):
        self.launch('1')
        self.check_result('1')
        self.assertNotIn('vm.device.update', self.server.events)
        self.assertNotIn('vm.stop', self.server.events)

    def test_running_partial_switch_shutdown_failure_then_retry(self):
        vm = self.server.vms[0]
        vm['autostart'] = True
        # A previous attempt moved only the first disk before the VM restarted.
        first = vm['devices'][0]['attributes']
        first['path'] = str(self.manager.base / self.pending['pending'] / 'system.raw')
        self.server.fail = 'vm.stop'
        with self.assertRaises(m.Stop):
            self.launch('1')
        self.assertEqual(vm['status']['state'], 'RUNNING')
        self.assertTrue(vm['autostart'])
        self.assertNotIn('vm.device.update', self.server.events)
        self.assertEqual(self.manager.locate(), self.pending)
        self.server.fail = None
        self.launch('1')
        self.check_result('1')
        self.assertEqual(self.server.events.count('vm.device.update'), 1)

    def test_completed_switch_lost_startup_reply(self):
        self.manager.stop(self.pending)
        self.manager.switch(self.pending, self.pending['pending'])
        self.manager.start(self.pending)
        (self.manager.folder(self.pending)/'state.raw').write_bytes(b'new history')
        self.server.events.clear()
        self.launch('1')
        r=self.manager.locate()
        self.assertEqual(r['current'],self.pending['current'])
        self.assertFalse(r.get('pending'))
        self.assertNotIn('vm.stop',self.server.events)
        self.launch('4','ROLLBACK')
        self.assertEqual((self.manager.folder(self.manager.locate())/'state.raw').read_bytes(),b'new history')

    def test_unrecognized_disk_kept(self):
        vm = self.server.vms[0]
        foreign = str(self.base / 'Trial' / 'unrelated.raw')
        vm['devices'][1]['attributes']['path'] = foreign
        with self.assertRaises(m.Stop):
            self.launch('6', 'REINSTALL')
        self.assertEqual(vm['devices'][1]['attributes']['path'], foreign)
        self.assertEqual(self.manager.locate(), self.pending)
        self.assertNotIn('vm.stop', self.server.events)
        self.assertNotIn('vm.device.update', self.server.events)

    def test_update(self):
        self.launch('3', 'UPDATE')
        self.check_result('3')

    def test_rollback(self):
        self.launch('4', 'ROLLBACK')
        self.check_result('4')

    def test_remove(self):
        self.launch('5', 'REMOVE')
        self.check_result('5')

    def test_running_work_prevents_shutdown_after_reconciliation(self):
        import reinstall

        # Exercise the live status check normally reserved for a packaged payload.
        with patch.object(reinstall, 'Payload', Payload), \
                patch.object(control, 'status', return_value={'active_jobs': 1}), \
                self.assertRaises(m.Stop):
            self.launch('5', 'REMOVE')
        self.assertEqual(self.server.vms[0]['status']['state'], 'RUNNING')
        self.assertFalse({'vm.stop', 'vm.delete', 'vm.device.update', 'app.delete'}
                         .intersection(self.server.events))
        self.launch('5', 'REMOVE')
        self.check_result('5')

    def test_change_method(self):
        import transition

        def export(manager, receipt, staging):
            self.assertEqual(manager.validate(receipt)['status']['state'], 'STOPPED')
            tree = staging / 'copy'
            tree.mkdir()
            (tree / 'state.sqlite').write_bytes((manager.folder(receipt) / 'state.raw').read_bytes())
            return tree

        # Only the ext4 export is simulated. Run the actual state transfer and deploy.
        with patch.object(transition, 'read_guest', export), \
                patch.object(transition.shutil, 'which', return_value='/usr/sbin/debugfs'):
            self.launch('7', 'D+', 'SWITCH')
        self.check_result('7')


if __name__ == '__main__':
    unittest.main()
