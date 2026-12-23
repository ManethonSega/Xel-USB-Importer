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
        item["HostConfig"]["DeviceCgroupRules"].append("b *:* rwm")
        with patch.object(host.shutil, "which", return_value="/usr/bin/docker"), \
             patch.object(host.subprocess, "run", return_value=result(item)), \
             self.assertRaises(RuntimeError):
            host.docker_guard(config, 8)


if __name__ == "__main__":
    unittest.main()
