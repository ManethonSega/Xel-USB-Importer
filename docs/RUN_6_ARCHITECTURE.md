# Option C source authority candidate | Run 6

**Development candidate, not qualified for physical acquisition.** The web service operates without raw device permissions. No original data may be connected. The policy below is an administrator review contract, not a way to enable physical reads.

## Authoritative inputs

- [TrueNAS 25.10 VM devices](https://www.truenas.com/docs/scale/25.10/scaletutorials/virtualmachines/addmanagevmdevicesscale/): stopped VM PCI passthrough is configurable; warning about PCI devices without reset mechanism. Individual USB passthrough config is not a dynamic whole-controller guarantee.
- [Linux VFIO IOMMU grouping](https://docs.kernel.org/driver-api/vfio.html): group is the isolation unit. Reject any group sharing a host-required device. Our stricter candidate requires a singleton group.
- [Linux stable sysfs block ABI](https://cdn.kernel.org/doc/html/latest/admin-guide/abi-stable.html): diskseq is the drive sequence, different from a filesystem identifier. Linux UAPI `include/uapi/linux/fs.h` defines BLKROGET, BLKSSZGET, BLKGETSIZE64, BLKGETDISKSEQ.
- [Docker dynamically created devices](https://docs.docker.com/reference/cli/docker/container/run/#using-dynamically-created-devices---device-cgroup-rule): dynamic major/minor wildcard rules widen device access, not USB ancestry; do not use them to grant raw block access to the web app. [TrueNAS 25.10 container devices](https://www.truenas.com/docs/scale/25.10/scaletutorials/containers/) do not establish this application's per-medium revocation model.

## Trust boundaries and threat model

| Risk | Control and residual uncertainty |
| --- | --- |
| Wrong controller or pool/boot device | Host administrator read-only PCI preflight (no binding); guest policy pinned to one PCI USB controller and exact root-hub port paths. Exclude all other disk ancestry, non-mass-storage, non-SCSI block names and malformed metadata. Guest metadata cannot prove actual host IOMMU grouping or exclusive controller ownership. |
| Forged USB descriptors, cloned serials, swapped reader/card | Ignore serial as proof; port/type reader hint for labeling only, separate ephemeral medium observation, random connection ID, diskseq, geometry, sysfs ancestry, kernel event epoch. All changes invalidate once grants. No remembered physical allow until actual reliable medium evidence exists. |
| Writable, mounted, replay-prone, internal or busy source | No mount or parser in Run 6, no BLKROSET or writable open. Existing block RO required for disk and partitions; mountinfo, swaps and holders checked. PrivateDevices web guest. Low-level worker opens only allowed SCSI node read-only, exclusive, no symlink, close-on-exec; verifies actual descriptor type/device number, BLKROGET, diskseq, size and logical sector. An existing writable source is denied, not automatically protected. Future worker must qualify automatic protection and disable automount **before** allowing originals. Software protection is not a hardware write blocker. |
| Malicious path / stale event / hot-unplug | Kernel-only netlink events are invalidation hints, not authority; sysfs reconciled at startup, on background interval and before approval. Invalid event, overflow, unknown geometry or inaccessible metadata fails closed. Split observation and grant, no browser-provided path, FD never exposed by HTTP. Drop all active observations on monitor failure. |
| Permission misuse | Local operator session + CSRF; per-connection allow intent expires after 15 min, block/revoke/unblock independent of port policy; any observation change invalidates intent. Persistent denial/approval on ambiguous physical media not inherited. Reader labels private per user, not approval. TrueNAS ACL destination remains separate. |
| Stale or revoked I/O | Internal `SourceLease(record, authorization_callback)` requires typed `LeaseChecks(connection, port, source_grant, destination, target_qualified)` all true; checks actual FD before and after bounded reads, discards bytes and closes on revocation/failure. App C adapter never calls lease primitive, denies inspect/read/image/release regardless of manual activation. Kernel-stuck I/O and process-group/FD revocation require isolated worker supervision in Runs 8/9. |
| Privilege escalation and host damage | Web service runs unprivileged with PrivateDevices/capabilities dropped, no Docker socket or /dev mount. Separate dedicated worker to be designed and qualified, no writable disk handles or host service modification. Device names, user labels and events cannot execute shell or HTML. No current grant to raw source. |

## Administrator/controller prerequisites

Read-only diagnostic `deployment/c/host_preflight.py <admin-selected-PCI-BDF>` reports class, singleton group, vfio binding and absence of visible host hubs as hints; always `qualified: false`. Use official UI only in a planned, powered-off/spare test environment. Never change host controller ownership on an active production system. TrueNAS and guest PCI addresses may differ. Do not select a controller used by boot, app, pool, keyboard, network or other service. Obtain exact controller chipset, IOMMU group, reset/restart behavior, guest kernel/driver, power/topology and no host consumers in Run 11.

Inside the candidate Linux VM only, a root-owned, non-group/world-writable `/etc/xel-importer/c-source-policy.json` (see example under deployment/c) permits inventory of one **guest** PCI controller and exact root hub/port paths. Never copy example BDF/ports blindly. Root-hub numbering can change after reboot; review again rather than widen policy. No configuration or unreadable monitor = no candidates. The metadata web service runs with no raw device permissions. No automount or filesystem parsing may access the source; guest automount configuration requires actual review. Read-only indicates kernel/sysfs observation, never qualification. A hardware write blocker is optional for irreplaceable originals.

## Interfaces for successor runs

- `LinuxInventory.scan() -> list[BlockIdentity]`: disk name/path and major/minor stay inside service; metadata includes diskseq, geometry, port, model, reader hint, bounded partitions, eligibility hint/reason. No filesystem type or content claimed. SCSI sd* only; future supported shapes require separate tests.
- `ConnectionTracker.reconcile(records, invalidate=...)`: stable only within uninterrupted observation; removed IDs revoke once grants. `CAdapter.sources(user)` returns opaque IDs, per-connection authorization intent and bounded public metadata; no raw path, serial or FD. Background monitoring runs once a second with recheck at decision time; events during reconciliation force new epochs.
- `SourceLease` and `read_only_open`: internal primitive for a controlled isolated worker, not an installed privileged broker. Before wiring a worker, bind typed lease checks to actual port, operator, destination and method qualification, supervise timeouts/revocation, and test actual USB/kernel read-only protection. A callback returning a plain boolean is refused. No mount, file reader, production ddrescue or arbitrary read endpoint in Run 6.
- Device labels stored in schema 7 `device_labels` by operator and reader hint; `c_grant_expiry` links 15-minute physical intent to a single connection, cascade on grant removal. Data migration additive; all ordinary grants invalidated after restart.
- Unknown or unconfigured hardware remains blocked; saved-image library jobs use separate authorization and remain independent.

## D+ feasibility decision

The sealed-memfd probe passes a seekable read-only descriptor through a private socketpair to a controlled child, shows that closing the parent's descriptor **does not** prevent the child reading, and terminates the child. No real block device or host privilege demonstrated. Run 9 must qualify a restricted host helper that can authenticate peers, identify the allowed USB medium and guarantee all holder processes stop, including failure/restart; no wildcard block-access rule, broad privileged container, host /dev or Docker socket for web. TrueNAS supported dynamic device/helper installation and kernel revocation of unmanaged duplicate descriptors remain unproved. D+ stays disabled. Prefer C; if D+ cannot meet safety, F33 stays open.

## Test evidence levels

Generated sysfs and disposable regular file descriptor tests exercise actual parser, registry, API and denial logic. They do not prove physical USB, controller compatibility, automount isolation, kernel block ioctls, on-media immutability or D+ helper qualification. Host preflight is diagnostic; no controller actions have been taken.
