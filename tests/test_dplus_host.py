"""Host-side Run 22 denial contracts, using no real device or Docker daemon."""
import importlib.util
import json
import os
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location(
    "xel_dplus_host", Path("deployment/dplus/xel_dplus_host.py")
)
host = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(host)


class HostBoundaryTests(unittest.TestCase):
    def test_installed_but_disabled_host_rule_is_inert(self):
        with patch.object(host, "host_enabled", return_value=False), \
             patch.object(host, "policy") as policy, \
             patch.object(host, "observe") as observe:
            host.add("/dev/sdz")
        policy.assert_not_called()
        observe.assert_not_called()

    def test_stale_enabled_file_without_live_manager_is_denied(self):
        with patch.object(host, "trusted_json", return_value={"enabled": True, "version": 1}), \
             patch.object(host, "manager_status", side_effect=OSError("manager lost")):
            self.assertFalse(host.host_enabled())
        with patch.object(host, "trusted_json", return_value={"enabled": True, "version": 1}), \
             patch.object(host, "manager_status", return_value={"enabled": False, "state": "blocked"}):
            self.assertFalse(host.host_enabled())

    def test_removal_waits_for_exact_generation_acknowledgement(self):
        active = {"action": "remove", "generation": "0"*64}
        candidate = {"dev": [8, 16]}
        with patch.object(host, "host_enabled", return_value=True), \
             patch.object(host, "policy", return_value={}), \
             patch.object(host, "observe", return_value=candidate) as observe, \
             patch.object(host, "docker_guard"), \
             patch.object(Path, "exists", return_value=True), \
             patch.object(host, "trusted_json", return_value=active), \
             patch.object(host, "manager_status", return_value={"state": "waiting", "active": False,
                                                               "released_generation": "1"*64}), \
             self.assertRaisesRegex(RuntimeError, "release is unconfirmed"):
            host.add("/dev/sdb")
        observe.assert_called_once_with("/dev/sdb", {}, protect=False)

    def test_invalid_helper_refused_before_protecting_device(self):
        observed = {"dev": [8, 16], "diskseq": 91}
        with patch.object(host, "host_enabled", return_value=True), \
             patch.object(host, "policy", return_value={}), \
             patch.object(host, "observe", return_value=observed) as observe, \
             patch.object(host, "docker_guard", side_effect=RuntimeError("unavailable")), \
             self.assertRaises(RuntimeError):
            host.add("/dev/sdb")
        observe.assert_called_once_with("/dev/sdb", {}, protect=False)

    def test_host_emits_exact_manager_request_and_authority_observation(self):
        from xel_importer.dplus_hotplug import HotplugRequest
        from xel_importer.dplus_authority import DplusPolicy
        record = {"host_name": "sdb", "sysfs_path": "/sys/devices/disposable/sdb",
                  "dev": [8, 16], "diskseq": 91, "size": 16384, "sector": 512,
                  "port": "usb1/2", "controller": "0000:00:14.0",
                  "model": "Fixture", "serial_hint": None, "partitions": []}
        config = {"destinations": {"root": [1]}}
        with patch.object(host, "host_enabled", return_value=True), \
             patch.object(host, "policy", return_value=config), \
             patch.object(host, "observe", return_value=record), \
             patch.object(host, "docker_guard"), \
             patch.object(Path, "exists", return_value=False), \
             patch.object(host, "manager_status", return_value={"state": "waiting", "active": False}), \
             patch.object(host, "atomic_json") as write:
            host.add("/dev/sdb")
        self.assertEqual(write.call_args_list[0].args[0], host.ACTIVE)
        self.assertEqual(write.call_args_list[-1].args[0], host.CONFIG / "hotplug.json")
        rows = {str(c.args[0]): c.args[1] for c in write.call_args_list}
        request = HotplugRequest.parse(rows[str(host.CONFIG / "hotplug.json")])
        authority = DplusPolicy.parse(rows[str(host.CONFIG / "policy.json")])
        self.assertTrue(authority.matches(request.record()))

    def test_reused_device_number_refused_before_readonly_ioctl(self):
        with patch.object(host.os, "open", return_value=42), \
             patch.object(host.os, "fstat", return_value=SimpleNamespace(
                 st_mode=stat.S_IFBLK, st_rdev=os.makedev(8, 16))), \
             patch.object(host.os, "close"), \
             patch.object(host, "ioctl_number", return_value=99), \
             patch.object(host.fcntl, "ioctl") as mutate, \
             self.assertRaises(RuntimeError):
            host.set_read_only("/dev/sdb", (8, 16), (91, 16384, 512))
        mutate.assert_not_called()

    def test_zpool_paths_are_resolved_to_device_numbers(self):
        result = SimpleNamespace(
            returncode=0,
            stdout="  /dev/disk/by-id/usb-fixture\n  /dev/sdz1\n",
        )
        devices = {
            "/dev/disk/by-id/usb-fixture": os.makedev(8, 240),
            "/dev/sdz1": os.makedev(65, 1),
        }
        with patch.object(host.shutil, "which", return_value="/usr/sbin/zpool"), \
             patch.object(host.subprocess, "run", return_value=result), \
             patch.object(host.os, "stat", side_effect=lambda path: SimpleNamespace(
                 st_mode=stat.S_IFBLK | 0o600, st_rdev=devices[str(path)]
             )):
            self.assertEqual(host.zpool_members(), {(8, 240), (65, 1)})

    def test_docker_guard_requires_exact_read_mknod_rule_set(self):
        config = {
            "container": "xel-dplus-helper",
            "allowed_majors": [8, 65],
        }
        item = {
            "State": {"Running": True},
            "Config": {"Labels": {"org.xel.dplus-helper": "1"}},
            "Mounts": [
                {"Type": "bind", "Source": "/var/lib/xel-dplus/config", "Destination": "/etc/xel-dplus", "RW": False},
                {"Type": "bind", "Source": "/var/lib/xel-dplus/state", "Destination": "/var/lib/xel-dplus", "RW": True},
                {"Type": "bind", "Source": "/var/lib/xel-dplus/runtime", "Destination": "/run/xel-dplus", "RW": True},
            ],
            "HostConfig": {
                "DeviceCgroupRules": ["b 8:* rm", "b 65:* rm"],
                "CapAdd": ["CAP_MKNOD", "CAP_SETUID", "CAP_SETGID"],
                "CapDrop": ["CAP_ALL"],
                "SecurityOpt": ["no-new-privileges:true"],
                "Binds": [], "Devices": [], "PidMode": "",
                "Privileged": False, "ReadonlyRootfs": True,
                "NetworkMode": "none",
            },
        }
        def result(value):
            return SimpleNamespace(returncode=0, stdout=json.dumps([value]))
        with patch.object(host.shutil, "which", return_value="/usr/bin/docker"), \
             patch.object(host.subprocess, "run", return_value=result(item)):
            host.docker_guard(config, 8)
        item["Mounts"].append({"Type": "bind", "Source": "/var/run/docker.sock",
                               "Destination": "/tmp/socket", "RW": True})
        with patch.object(host.shutil, "which", return_value="/usr/bin/docker"), \
             patch.object(host.subprocess, "run", return_value=result(item)), \
             self.assertRaises(RuntimeError):
            host.docker_guard(config, 8)
        item["Mounts"].pop()
        item["HostConfig"]["DeviceCgroupRules"].append("b *:* rwm")
        with patch.object(host.shutil, "which", return_value="/usr/bin/docker"), \
             patch.object(host.subprocess, "run", return_value=result(item)), \
             self.assertRaises(RuntimeError):
            host.docker_guard(config, 8)


if __name__ == "__main__":
    unittest.main()
