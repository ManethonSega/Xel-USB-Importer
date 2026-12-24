"""Run 22 D+ Docker hotplug workaround contracts.

Only disposable records are used here. The real host rule is exercised separately
with a newly allocated loop device in the OCI lab.
"""
import os
import stat
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from xel_importer.c_authority import record_token
from xel_importer.c_source import BlockIdentity
from xel_importer.dplus_authority import DplusPolicy
from xel_importer.dplus_hotplug import (
    ContainerBackend,
    DeviceSnapshot,
    DynamicInventory,
    DynamicMapper,
    HostHotplugPolicy,
    Manager,
    admit,
    removal_request,
)


def source(**changes):
    row = DeviceSnapshot(
        host_name="sdb",
        sysfs_path="/sys/devices/pci0000:00/0000:00:14.0/usb1/1-2/1-2:1.0/host0/target0:0:0/0:0:0:0/block/sdb",
        controller="0000:00:14.0",
        dev=(8, 16),
        diskseq=91,
        size=16 * 1024 * 1024,
        sector=512,
        port="usb1/2",
        model="Disposable USB",
        serial_hint="test-only",
        read_only=True,
        removable=True,
        usb_mass_storage=True,
        in_use=False,
        pool_member=False,
    )
    return replace(row, **changes)


def policy_row(**changes):
    row = {
        "purpose": "authorized-docker-hotplug",
        "container": "xel-dplus-helper",
        "container_node": "sdz",
        "controller": "0000:00:14.0",
        "allowed_ports": ["usb1/2"],
        "allowed_majors": [8],
        "destinations": {"lab": [7]},
    }
    row.update(changes)
    return row


class HostHotplugPolicyTests(unittest.TestCase):
    def test_dynamic_authority_rechecks_exact_sysfs_generation_without_usb_reclassification(self):
        config = HostHotplugPolicy.parse(policy_row())
        request, authority = admit(config, source())
        with tempfile.TemporaryDirectory() as folder:
            sysfs = Path(folder) / "sys"
            device = sysfs / Path(request.sysfs_path).relative_to("/sys")
            (device / "queue").mkdir(parents=True)
            (device / "dev").write_text("8:16\n")
            (device / "diskseq").write_text("91\n")
            (device / "size").write_text(str(request.size // 512) + "\n")
            (device / "queue/logical_block_size").write_text("512\n")
            (device / "ro").write_text("1\n")
            inventory = DynamicInventory(DplusPolicy.parse(authority), sysfs=sysfs)
            with patch("xel_importer.dplus_hotplug.trusted_json", return_value=request.row()):
                self.assertEqual(inventory.scan(), [request.record()])
                (device / "diskseq").write_text("92\n")
                self.assertEqual(inventory.scan(), [])

    def test_strict_configuration_rejects_broad_or_injectable_values(self):
        config = HostHotplugPolicy.parse(policy_row())
        self.assertEqual(config.container, "xel-dplus-helper")
        for change in (
            {"purpose": "production"},
            {"container": "helper;sh"},
            {"container_node": "/dev/sdz"},
            {"container_node": "sda"},
            {"allowed_ports": ["*"]},
            {"allowed_ports": ["usb1/2", "usb1/2"]},
            {"allowed_ports": ["auto", "usb1/2"]},
            {"controller": "*"},
            {"allowed_majors": [0]},
            {"allowed_majors": [8, True]},
            {"destinations": {}},
            {"extra": True},
        ):
            with self.subTest(change=change), self.assertRaises((TypeError, ValueError)):
                HostHotplugPolicy.parse(policy_row(**change))

    def test_only_exact_readonly_idle_usb_generation_is_admitted(self):
        config = HostHotplugPolicy.parse(policy_row())
        request, authority = admit(config, source())
        self.assertEqual(request.action, "add")
        self.assertEqual(request.container_node, "sdz")
        self.assertEqual(request.dev, (8, 16))
        self.assertEqual(request.diskseq, 91)
        parsed = DplusPolicy.parse(authority)
        record = BlockIdentity(
            "sdz", source().sysfs_path, source().dev, source().diskseq,
            source().size, source().sector, source().port, source().model,
            "dynamic-host-rule", (), True, True, "DOCKER_HOTPLUG_AUTHORIZED",
            source().serial_hint,
        )
        self.assertTrue(parsed.matches(record))
        self.assertEqual(authority["purpose"], "authorized-docker-hotplug")
        self.assertEqual(authority["observation"], record_token(record))

        for change in (
            {"read_only": False},
            {"removable": False},
            {"usb_mass_storage": False},
            {"in_use": True},
            {"pool_member": True},
            {"port": "usb1/3"},
            {"controller": "0000:00:15.0"},
            {"dev": (65, 1)},
            {"size": 0},
            {"diskseq": 0},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                admit(config, source(**change))

    def test_generation_and_removal_are_pinned(self):
        config = HostHotplugPolicy.parse(policy_row())
        first, _ = admit(config, source())
        second, _ = admit(config, source(diskseq=92))
        self.assertNotEqual(first.generation, second.generation)
        self.assertEqual(removal_request(first, "sdb").generation, first.generation)
        with self.assertRaises(ValueError):
            removal_request(first, "sdc")


class FakeBackend:
    def __init__(self):
        self.events = []

    def validate(self, request):
        pass

    def create(self, request):
        self.events.append(("create", request.generation))

    def start(self, request):
        self.events.append(("start", request.generation))

    def revoke(self):
        pass

    def stop(self, request):
        self.events.append(("stop", request.generation))

    def remove(self, request):
        self.events.append(("remove", request.generation))


class DynamicMapperTests(unittest.TestCase):
    def test_device_node_inherits_helper_group_without_chown_capability(self):
        config = HostHotplugPolicy.parse(policy_row())
        request, _ = admit(config, source())
        created = SimpleNamespace(
            st_mode=stat.S_IFBLK | 0o440,
            st_rdev=os.makedev(*request.dev),
            st_uid=0,
            st_gid=10001,
        )
        with (
            patch("pathlib.Path.lstat", side_effect=[FileNotFoundError, created]),
            patch("os.getegid", return_value=0),
            patch("os.setegid") as setegid,
            patch("os.mknod") as mknod,
            patch("os.chown", side_effect=AssertionError("CAP_CHOWN must not be required")),
        ):
            ContainerBackend().create(request)
        self.assertEqual(setegid.call_args_list, [call(10001), call(0)])
        mknod.assert_called_once_with(
            Path("/dev/sdz"), stat.S_IFBLK | 0o440, os.makedev(*request.dev)
        )

    def test_authority_uses_cooperative_stop_without_kill_capability(self):
        config = HostHotplugPolicy.parse(policy_row())
        request, _ = admit(config, source())
        process = Mock()
        process.wait.return_value = 0
        with (
            patch("os.pipe2", return_value=(31, 32)),
            patch("os.close") as close,
            patch("subprocess.Popen", return_value=process) as popen,
        ):
            backend = ContainerBackend()
            backend.start(request)
            backend.stop(request)
        argv = popen.call_args.args[0]
        self.assertEqual(argv[-3:], ["serve", "--stop-fd", "31"])
        self.assertEqual(popen.call_args.kwargs["pass_fds"], (31,))
        self.assertEqual(close.call_args_list, [call(31), call(32)])
        process.wait.assert_called_once_with(timeout=12)
        process.terminate.assert_not_called()
        process.kill.assert_not_called()

    def test_failed_authority_exit_never_confirms_release(self):
        request, _ = admit(HostHotplugPolicy.parse(policy_row()), source())
        backend = ContainerBackend()
        backend.process = Mock()
        backend.process.wait.return_value = 2
        with self.assertRaisesRegex(Exception, "without confirmed worker release"):
            backend.stop(request)
        self.assertIsNotNone(backend.process)

    def test_switch_stops_and_removes_before_creating_next_generation(self):
        backend = FakeBackend()
        mapper = DynamicMapper(backend)
        config = HostHotplugPolicy.parse(policy_row())
        first, _ = admit(config, source())
        second, _ = admit(config, source(diskseq=92))
        mapper.apply(first)
        mapper.apply(second)
        self.assertEqual(
            backend.events,
            [
                ("create", first.generation),
                ("start", first.generation),
                ("stop", first.generation),
                ("remove", first.generation),
                ("create", second.generation),
                ("start", second.generation),
            ],
        )

    def test_failed_release_retains_generation_and_refuses_replacement(self):
        backend = FakeBackend()
        mapper = DynamicMapper(backend)
        config = HostHotplugPolicy.parse(policy_row())
        first, _ = admit(config, source())
        second, _ = admit(config, source(diskseq=92))
        mapper.apply(first)
        with patch.object(backend, "stop", side_effect=RuntimeError("release unconfirmed")):
            with self.assertRaises(RuntimeError):
                mapper.apply(second)
        self.assertEqual(mapper.current, first)
        self.assertEqual(backend.events, [("create", first.generation), ("start", first.generation)])

    def test_stale_remove_cannot_revoke_new_generation(self):
        backend = FakeBackend()
        mapper = DynamicMapper(backend)
        config = HostHotplugPolicy.parse(policy_row())
        first, _ = admit(config, source())
        second, _ = admit(config, source(diskseq=92))
        mapper.apply(second)
        mapper.apply(removal_request(first, "sdb"))
        self.assertEqual(mapper.current, second)
        self.assertEqual(
            backend.events,
            [("create", second.generation), ("start", second.generation)],
        )
        mapper.apply(removal_request(second, "sdb"))
        self.assertIsNone(mapper.current)
        self.assertEqual(mapper.released_generation, second.generation)
        self.assertEqual(
            backend.events[-2:],
            [("stop", second.generation), ("remove", second.generation)],
        )


class ManagerToggleTests(unittest.TestCase):
    def test_authority_fails_closed_when_manager_state_unreadable_or_disabled(self):
        from xel_importer.dplus_authority import dynamic_enabled
        for row in ({"enabled": False, "version": 1}, {}, {"enabled": True, "version": 2}):
            with patch("xel_importer.dplus_authority.trusted_json", return_value=row):
                self.assertFalse(dynamic_enabled())
        with patch("xel_importer.dplus_authority.trusted_json", side_effect=OSError("lost flag")):
            self.assertFalse(dynamic_enabled())
        with patch("xel_importer.dplus_authority.trusted_json", return_value={"enabled": True, "version": 1}):
            self.assertTrue(dynamic_enabled())

    def test_cooperative_stop_pipe_denies_reads_even_if_flag_stale(self):
        from xel_importer.dplus_authority import dynamic_enabled
        read_fd, write_fd = os.pipe()
        try:
            with patch("xel_importer.dplus_authority.trusted_json",
                       return_value={"enabled": True, "version": 1}):
                self.assertTrue(dynamic_enabled(read_fd))
                os.close(write_fd)
                write_fd = None
                self.assertFalse(dynamic_enabled(read_fd))
        finally:
            os.close(read_fd)
            if write_fd is not None:
                os.close(write_fd)

    def test_auto_policy_resolves_to_observed_controller_and_port(self):
        config = HostHotplugPolicy.parse(policy_row(controller="auto", allowed_ports=["auto"]))
        _, authority = admit(config, source())
        self.assertEqual(authority["controller"], "0000:00:14.0")
        self.assertEqual(authority["port"], "usb1/2")

    def test_stale_previous_boot_request_never_creates_mapping(self):
        backend = FakeBackend()
        with tempfile.TemporaryDirectory() as folder:
            manager = Manager(backend, state_path=Path(folder) / "enabled.json")
            request, policy = admit(HostHotplugPolicy.parse(policy_row()), source())
            other = "01234567-0123-4567-89ab-0123456789ab"
            self.assertNotEqual(request.boot_id, other)
            with patch("xel_importer.dplus_hotplug.current_boot_id", return_value=other), \
                 patch("xel_importer.dplus_hotplug.trusted_json", return_value=request.row()):
                self.assertEqual(manager.set_enabled(True)["state"], "waiting")
                self.assertEqual(backend.events, [])
                self.assertEqual(DynamicInventory(DplusPolicy.parse(policy)).scan(), [])
            # Altering even just the boot ID invalidates the signed-by-hash
            # generation identity (not a cryptographic authorization).
            from xel_importer.dplus_hotplug import HotplugRequest
            with self.assertRaisesRegex(ValueError, "generation mismatch"):
                HotplugRequest.parse({**request.row(), "boot_id": other})

    def test_restart_restores_preference_without_acknowledging_unknown_removal(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "enabled.json"
            state.write_text('{"enabled": true, "version": 1}')
            backend = FakeBackend()
            request, _ = admit(HostHotplugPolicy.parse(policy_row()), source())
            removal = removal_request(request, "sdb").row()
            def read(path):
                if path == state:return {"enabled": True, "version": 1}
                if path == state.with_name("released.json"):raise FileNotFoundError
                return removal
            with patch("xel_importer.dplus_hotplug.trusted_json", side_effect=read):
                manager = Manager(backend, state_path=state)
                self.assertTrue(manager.enabled)
                manager.refresh()
            self.assertEqual(manager.status()["state"], "waiting")
            self.assertIsNone(manager.mapper.released_generation)
            self.assertEqual(backend.events, [])

    def test_normal_shutdown_preserves_enabled_then_revalidates_and_recreates(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "enabled.json"
            request, _ = admit(HostHotplugPolicy.parse(policy_row()), source())
            request_path = Path(folder) / "hotplug.json"
            def read(path):
                if path == request_path:return request.row()
                import json
                return json.loads(path.read_text())
            with patch("xel_importer.dplus_hotplug.trusted_json", side_effect=read):
                first = Manager(FakeBackend(), request_path=request_path, state_path=state)
                self.assertEqual(first.set_enabled(True)["state"], "active")
                first.shutdown()
                self.assertTrue(__import__("json").loads(state.read_text())["enabled"])
                self.assertEqual(first.status()["state"], "disabled")
                next_backend = FakeBackend()
                restarted = Manager(next_backend, request_path=request_path, state_path=state)
                self.assertTrue(restarted.enabled)
                restarted.refresh()
                self.assertEqual(restarted.status()["state"], "active")
                self.assertEqual(next_backend.events, [("create", request.generation), ("start", request.generation)])
                restarted.set_enabled(False)
                restarted.shutdown()
                off = Manager(FakeBackend(), request_path=request_path, state_path=state)
                self.assertFalse(off.enabled)
                off.refresh()
                self.assertIsNone(off.mapper.current)

    def test_interrupted_disable_preserves_intent_over_old_enabled_flag(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder)/"enabled.json"
            request_path=Path(folder)/"hotplug.json"
            request,_=admit(HostHotplugPolicy.parse(policy_row()),source())
            def read(path):
                if path==request_path:return request.row()
                import json
                return json.loads(path.read_text())
            with patch("xel_importer.dplus_hotplug.trusted_json",side_effect=read):
                first=Manager(FakeBackend(),request_path=request_path,state_path=state)
                first.set_enabled(True)
                with patch.object(first,"_save_state",side_effect=OSError("interrupted replacement")):
                    with self.assertRaises(OSError):first.set_enabled(False)
                self.assertTrue(__import__("json").loads(state.read_text())["enabled"])
                restored=Manager(FakeBackend(),request_path=request_path,state_path=state)
                restored.refresh()
                self.assertFalse(restored.enabled)
                self.assertIsNone(restored.mapper.current)
                self.assertTrue(restored.set_enabled(True)["active"])

    def test_confirmed_release_receipt_survives_normal_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "enabled.json"
            request_path = Path(folder) / "hotplug.json"
            request, _ = admit(HostHotplugPolicy.parse(policy_row()), source())
            row = request.row()
            def read(path):
                if path == request_path:return row
                import json
                return json.loads(path.read_text())
            with patch("xel_importer.dplus_hotplug.trusted_json", side_effect=read):
                first = Manager(FakeBackend(), request_path=request_path, state_path=state)
                first.set_enabled(True)
                first.shutdown()
                row = removal_request(request, "sdb").row()
                restored = Manager(FakeBackend(), request_path=request_path, state_path=state)
                restored.refresh()
                self.assertEqual(restored.status()["state"], "waiting")
                self.assertEqual(restored.mapper.released_generation, request.generation)

    def test_live_revocation_precedes_durable_disable_write(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = Manager(FakeBackend(), state_path=Path(folder) / "enabled.json")
            calls = []
            with patch.object(manager.mapper.backend, "revoke", side_effect=lambda: calls.append("revoke")), \
                 patch.object(manager, "_save_state", side_effect=lambda: calls.append("save")):
                manager.set_enabled(False)
            self.assertEqual(calls, ["revoke", "save"])

    def test_enable_maps_current_request_and_disable_revokes_and_persists(self):
        backend = FakeBackend()
        config = HostHotplugPolicy.parse(policy_row(controller="auto", allowed_ports=["auto"]))
        request, _ = admit(config, source())
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "state" / "enabled.json"
            manager = Manager(backend, request_path=Path(folder) / "request.json", state_path=state)
            with patch("xel_importer.dplus_hotplug.trusted_json", return_value=request.row()):
                status = manager.set_enabled(True)
            self.assertEqual(status["state"], "active")
            self.assertTrue(status["enabled"])
            self.assertEqual(backend.events[:2], [("create", request.generation), ("start", request.generation)])
            status = manager.set_enabled(False)
            self.assertEqual(status, {"enabled": False, "state": "disabled", "active": False})
            self.assertEqual(backend.events[-2:], [("stop", request.generation), ("remove", request.generation)])
            self.assertEqual(state.read_text(), '{"enabled": false, "version": 1}\n')

    def test_disable_persists_denial_even_when_release_unconfirmed(self):
        backend = FakeBackend()
        request, _ = admit(HostHotplugPolicy.parse(policy_row()), source())
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "state" / "enabled.json"
            manager = Manager(backend, request_path=Path(folder) / "request.json", state_path=state)
            with patch("xel_importer.dplus_hotplug.trusted_json", return_value=request.row()):
                manager.set_enabled(True)
            with patch.object(backend, "stop", side_effect=RuntimeError("release unconfirmed")):
                status = manager.set_enabled(False)
                self.assertEqual(status, {"enabled": False, "state": "blocked", "active": True})
                self.assertEqual(state.read_text(), '{"enabled": false, "version": 1}\n')
                self.assertEqual(manager.mapper.current, request)
            status = manager.set_enabled(False)
            self.assertEqual(status, {"enabled": False, "state": "disabled", "active": False})

    def test_failed_release_is_not_reported_as_disabled(self):
        from xel_importer import diagnostics
        from xel_importer.db import Database
        class Adapter:
            def summary(self):
                return {"enabled": False, "state": "blocked", "active_mapping": True,
                        "authority": {"state": "docker-hotplug", "protected": 1}}
        with tempfile.TemporaryDirectory() as folder:
            Path(folder).chmod(0o700)
            result = diagnostics.activation(Database(Path(folder) / "state"), "D+", Adapter())
            self.assertFalse(result["effective"])
            self.assertTrue(result["release_unconfirmed"])
            self.assertIn("release", result["note"].lower())

    def test_reenable_same_attachment_after_confirmed_disable(self):
        backend = FakeBackend()
        request, _ = admit(HostHotplugPolicy.parse(policy_row()), source())
        with tempfile.TemporaryDirectory() as folder:
            manager = Manager(backend, state_path=Path(folder) / "enabled.json")
            with patch("xel_importer.dplus_hotplug.trusted_json", return_value=request.row()):
                self.assertEqual(manager.set_enabled(True)["state"], "active")
                self.assertEqual(manager.set_enabled(False)["state"], "disabled")
                self.assertEqual(manager.set_enabled(True)["state"], "active")
            self.assertEqual([event for event, _ in backend.events],
                             ["create", "start", "stop", "remove", "create", "start"])

    def test_dplus_activation_changes_helper_and_database_together(self):
        from xel_importer import diagnostics
        from xel_importer.db import Database
        class Adapter:
            def __init__(self):
                self.enabled = False
            def summary(self):
                return {"enabled": self.enabled, "state": "waiting" if self.enabled else "disabled",
                        "authority": {"state": "unavailable", "protected": 0}}
            def set_enabled(self, value):
                self.enabled = value
                return {"enabled": value, "state": "waiting" if value else "disabled", "active": False}
        with tempfile.TemporaryDirectory() as folder:
            Path(folder).chmod(0o700)
            db = Database(Path(folder) / "state")
            adapter = Adapter()
            result = diagnostics.set_activation(db, "D+", True, adapter)
            self.assertTrue(result["effective"])
            with db.connect() as conn:
                self.assertEqual(conn.execute("SELECT activation_requested FROM deployment WHERE id=1").fetchone()[0], 1)
            result = diagnostics.set_activation(db, "D+", False, adapter)
            self.assertFalse(result["effective"])
            with db.connect() as conn:
                self.assertEqual(conn.execute("SELECT activation_requested FROM deployment WHERE id=1").fetchone()[0], 0)

    def test_unavailable_helper_records_intent_without_false_enablement(self):
        from xel_importer import diagnostics
        from xel_importer.db import Database
        class Adapter:
            def summary(self):
                return {"enabled": False, "state": "unavailable",
                        "authority": {"state": "unavailable", "protected": 0}}
            def set_enabled(self, value):
                raise AssertionError("Unavailable helper must not be called")
        with tempfile.TemporaryDirectory() as folder:
            Path(folder).chmod(0o700)
            db = Database(Path(folder) / "state")
            result = diagnostics.set_activation(db, "D+", True, Adapter())
            self.assertTrue(result["requested"])
            self.assertFalse(result["effective"])
            self.assertEqual(result["state"], "unavailable")

    def test_standard_install_and_one_button_contract_are_present(self):
        compose = Path("deployment/dplus/compose.example.yaml").read_text()
        rule = Path("deployment/dplus/99-xel-dplus-hotplug.rules").read_text()
        service = Path("deployment/dplus/xel-dplus-hotplug@.service").read_text()
        host = Path("deployment/dplus/xel_dplus_host.py").read_text()
        installer = Path("deployment/dplus/install_hotplug.sh").read_text()
        bundle = Path("deployment/standalone/build_bundle.sh").read_text()
        html = Path("xel_importer/static/index.html").read_text()
        javascript = Path("xel_importer/static/app.js").read_text()
        self.assertIn("device_cgroup_rules:", compose)
        self.assertIn('cap_add: [MKNOD, SETUID, SETGID]', compose)
        self.assertIn('"b 8:* rm"', compose)
        self.assertNotIn("/var/run/docker.sock", compose)
        self.assertNotIn("- /dev:/dev", compose)
        self.assertIn('ENV{ID_BUS}=="usb"', rule)
        self.assertIn("xel-dplus-hotplug@%k.service", rule)
        self.assertIn("ExecStart=/usr/libexec/xel-dplus-hotplug add /dev/%I", service)
        self.assertIn('atomic_json(CONFIG / "policy.json", authority, mode=0o640, gid=10001)', host)
        self.assertEqual(
            host.count('atomic_json(CONFIG / "hotplug.json", request, mode=0o640, gid=10001)'),
            2,
        )
        self.assertIn('install -d -o root -g 10001 -m 0750 /var/lib/xel-dplus/config', installer)
        self.assertIn('install -d -o root -g 10001 -m 2750 /var/lib/xel-dplus/runtime/manager', installer)
        self.assertIn('install -d -o 10002 -g 10001 -m 2750 /var/lib/xel-dplus/runtime/authority', installer)
        self.assertIn('{"enabled": false, "version": 1}', installer)
        for packaged in (
            "deployment/dplus/install_hotplug.sh",
            "deployment/dplus/99-xel-dplus-hotplug.rules",
            "deployment/dplus/xel-dplus-hotplug@.service",
            "deployment/dplus/host-policy.default.json",
        ):
            self.assertIn(packaged, bundle)
        self.assertIn('id="dplus-toggle"', html)
        self.assertIn('q("dplus-toggle").onclick', javascript)


if __name__ == "__main__":
    unittest.main()

