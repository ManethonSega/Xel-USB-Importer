# D+ static helper candidate (not a physical-source deployment)

The normal Compose file remains web-only with no devices, extra privileges, helper socket or host device paths. It is not a qualified importer. The separate runtime module implements a non-root helper restricted to a single explicitly mapped and **already protected** block generation. The included policy and ticket examples are deliberately invalid. No automatic root service, host udev changes, Docker API access, hotplug mapping or physical enable switch is shipped.

The CI-only lab creates its own disposable loop file and uses the exact verified container image, one static read-only Docker device assignment, no capabilities, no network and the helper's separate Unix UID. Its generated USB ancestry, monitor and destination receipts do not qualify the actual TrueNAS host. See [Run 13 decision and tests](../../docs/RUN_13.md). Do not use the test scripts or helper with any original disk or run the C guest authority on TrueNAS.

The production design is unresolved: a trusted administrator/orchestrator would have to provide an independently verified pre-protection, exact per-attachment mapping, boot/pool exclusion, reliable hotplug/revocation feed and real destination ACL rights. The supported TrueNAS interface and safe host lifecycle must be proven first. The web service never accepts a block FD or arbitrary host path. After a lost observation the static helper requires a newly reviewed mapping and restart; no stale approval is reused.

## Run 22.1 supported-interface gate

The 23 December 2026 official-interface review is [recorded in Run 22](../../docs/RUN_22.md). The published TrueNAS 25.10 Custom App and Container interfaces reviewed there do not establish the required live, narrow, identity-safe, read-only raw block grant. Docker's documented dynamic-device workaround widens the device rule and needs host-side node creation; Incus USB supplies libusb nodes, while upstream `unix-hotplug` is not documented in the TrueNAS 25.10 API and does not by itself prove exact medium ancestry/exclusion.

This is a blocked evidence result, not a claim that every possible host broker is impossible. Do not extend this helper with privileged mode, a broad `/dev` bind, a broad device-cgroup rule, unrestricted host D-Bus or Docker control. Production D+ work remains stopped until Sega selects a supported architecture and an expendable TrueNAS target is available.
