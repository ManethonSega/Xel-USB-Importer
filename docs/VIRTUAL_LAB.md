# Automated Xel virtual laboratory (Run 17B infrastructure)

## Contract

Approved scope: establish the automated GitHub laboratory before further
common-safety development. No production runtime dependency, permission,
schema, or source-activation changes. Run only on GitHub-hosted disposable
Linux runners; no physical USB/device passthrough, real user files, NAS,
self-hosted runner, repository secrets or host directory sharing with VM.
No original media. This is separate from target H acceptance and does not
replace the standalone build/reload workflow.

| ID | Component / acceptance | Dependencies |
|---|---|---|
| VL01 | Boot isolated Debian guest, capture image checksum and installed versions; QEMU with emulated controller and **only** generated disks, no physical USB. Guest package provisioning may use NAT; tests run after hypervisor NIC link disconnect and guest confirmation. | Official Debian cloud image, QEMU, cloud-localds |
| VL02 | Actual Linux sysfs/udev detects emulated mass storage; allow only one known controller/port, deny other port, non-USB disk excluded, verify source-only one-way BLKROSET and exclusive RO FD, host checks both source hashes. | VL01 |
| VL03 | QMP unplug/reinsert of emulated disk, real block event, changed diskseq/connection token, old observation denied; independent holder journal persists across authority instances. UDisks2 read-only metadata/FD experiment isolated from masked-service C guard. | VL01/VL02 |
| VL04 | Independently run existing real Samba/CIFS reviewed native import, imaging, recovery, authorization/revoke/restart and fallback negative tests. | Hosted runner Samba, native tools |
| VL05 | Create **file-backed** OpenZFS pool on dedicated runner, separate ACL account, two independent SMB connections, server-side dataset and user quotas with actual writes, denied sibling, remaining server capacity, no physical disks. Clean up only lab-created resources; unavailable ZFS is BLOCKED, never substituted with simulated capacity. | Hosted runner ZFS module, Samba/CIFS |
| VL06 | Trigger on push, PR and manual; independent jobs so a failure doesn't suppress evidence from another; strict timeout, logs and evidence artifacts even on failure. Local unit tests for orchestration, then exact CI. | VL01–05 |

These are infrastructure qualification gates, not F closures. Subsequent
Run 17C uses this lab to finish the remaining shared safety contract;
an emulated controller cannot prove real PCI passthrough/IOMMU, USB bridge,
SMART, actual TrueNAS ACL or physical safe removal. D+ real hotplug remains
open. Existing native DFTT, package/reload, browser tests remain mandatory.
No resource/billing changes, no persistent paid services; GitHub Actions
minutes depend on account allowance.

## Architecture and provenance

- Debian 12 official generic (not genericcloud) image and matching published
  SHA512 manifest acquired only at build time over HTTPS, manifest exact
  member and digest checked; capture observed image digest and guest versions.
  Mutable upstream image is a recorded input, not a byte-reproducible lock.
- QEMU system emulation (GPL), cloud-init/NoCloud seed (Apache-2.0/GPL tools),
  UDisks2 (GPL/LGPL), Samba (GPL), OpenZFS (CDDL). CI-only OS packages from
  signed distro repos; not shipped in the application or offline bundle.
  Record versions with apt/dpkg; keep existing shipped license manifest.
- Real guest device events are separate from physical USB; UDisks2 only
  experiment, no replacement of source policy or unmasking in production.
- ZFS virtual pool uses a newly allocated ordinary image file, never a disk
  path, unique name and controlled mountpoint. Root privileges only in an
  ephemeral hosted runner, under a fixed test script. No force flags.
- No cache or shared package artifact with credentials; no production auth.
  Evidence is sanitized test data and timestamps/version/command outcomes.
  No guest system images or credentials uploaded.

Official source references:
- https://cloud.debian.org/images/cloud/bookworm/latest/
- https://packages.debian.org/bookworm/amd64/udisks2
- https://packages.debian.org/bookworm/amd64/ntfs-3g
- https://manpages.debian.org/bookworm/apt/apt-get.8.en.html
- https://www.qemu.org/docs/master/system/devices/usb.html
- https://www.qemu.org/docs/master/interop/qemu-qmp-ref.html
- https://cloudinit.readthedocs.io/en/latest/reference/datasources/nocloud.html
- https://storaged.org/doc/udisks2-api/latest/gdbus-org.freedesktop.UDisks2.Block.html
- https://openzfs.github.io/openzfs-docs/Basic%20Concepts/Datasets/Quotas%20and%20Reservations.html
- https://openzfs.github.io/openzfs-docs/man/8/zpool-create.8.html

## Verification and tasks

- QMP protocol test (greeting, IDs, asynchronous events, error/timeout);
  boot a disposable guest and produce guest/host evidence.
- ZFS quota and real SMB test; separately invoke existing real SMB app
  workflow, requiring nonzero for failed/blocked tests.
- Workflow permissions/trigger, no production changes; full available
  regression and exact workflow run. Publish actual statuses, never infer
  runtime success from source checks.

## Run 17B.1 correction (qualification gate)

[Run 17B.1](RUN_17B1.md) retains all VL criteria, with positive and negative
named systemd states and actual UDisks2 FD qualification distinguished from
independent C completion. The temporary guest setup can stop only the
known kernel binfmt automount after exact identity/path validation, not
exempt it from production policy. Any non-inactive automount denies admission.
UDisks2 remains a guest-only experiment, with explicit result separate from
C; an API visibility or method limitation fails the 17B.1 gate even if C
completes. Runtime `guest_guard` is read-only and fail-closed. No daemon
unmasking, host access, deployment or new runtime dependency.

Exact Run 17B.1 code `bf6c8a7`: all three [laboratory jobs](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50539404643)
passed. See [actual guard, UDisks and C evidence](evidence/run17b1/guest-ci.txt),
[unchanged source hashes](evidence/run17b1/source-checksums.json) and
[storage results](evidence/run17b1/storage-ci.txt). This closes the hosted
infrastructure gate only; 17C remains required.
