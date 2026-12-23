"""Run 22 D+ Docker hotplug workaround contracts.

Only disposable records are used here. The real host rule is exercised separately
with a newly allocated loop device in the OCI lab.
"""
import unittest
from dataclasses import replace

from xel_importer.c_authority import record_token
from xel_importer.c_source import BlockIdentity
from xel_importer.dplus_authority import DplusPolicy
from xel_importer.dplus_hotplug import (
    DeviceSnapshot,
    DynamicMapper,
    HostHotplugPolicy,
    admit,
    removal_request,
)


def source(**changes):
    row = DeviceSnapshot(
        host_name="sdb",
        sysfs_path="/sys/devices/pci0000:00/0000:00:14.0/usb1/1-2/1-2:1.0/host0/target0:0:0/0:0:0:0/block/sdb",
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

    def create(self, request):
        self.events.append(("create", request.generation))

    def start(self, request):
        self.events.append(("start", request.generation))

    def stop(self, request):
        self.events.append(("stop", request.generation))

    def remove(self, request):
        self.events.append(("remove", request.generation))


class DynamicMapperTests(unittest.TestCase):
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
        self.assertEqual(
            backend.events[-2:],
            [("stop", second.generation), ("remove", second.generation)],
        )


if __name__ == "__main__":
    unittest.main()
