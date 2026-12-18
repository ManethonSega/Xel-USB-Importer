# Run 2 checkpoint: verified file imports

**Version:** 0.2.0. **Baseline:** Run 1 commit `f67312acacf58ec46e42bfd09dfae4b7e24e4a84`. This report belongs to the Run 2 checkpoint commit containing it. The original Revision 1.1 and five-run plan are unchanged.

**Decision:** proceed with the synthetic import implementation, while keeping C and D+ physical access disabled. No original data, physical disks, TrueNAS host, actual NAS credentials or pool devices were accessed. This is a development checkpoint, not a release or installation candidate.

## Delivered

- Source inventory, device/medium/connection records, history, per-connection approval, reliable remembered approvals with a media fingerprint, block/unblock and revocation. A fresh attachment gets a new connection ID. Active leases block removal until released.
- Read-only policy for NTFS3, exFAT, FAT32 and ext4, including refusal of dirty, locked, unknown or unqualified volumes. The multi-volume fixture models these policies without real formatted partitions. A guest udev diagnostic observes startup and hotplug metadata without opening a device. A separate descriptor-relative directory reader prototype refuses unqualified live mounts and links.
- A file-import screen for preview, all accessible entries or selected volumes/subtrees/files, an authorized destination, fresh output folder, free-space floor, space estimates, reservation conflicts and a quota-unknown indication.
- A single background import worker, independent of the browser. SQLite migration preserves Run 1 state and adds manifests, issues, progress and settings. Transactional reservations and device ownership protect queued jobs. Full concurrency is Run 4.
- Bounded block copying, preservation of tree structure, hidden and empty entries, supported timestamps and Unicode. Exact exceptions for unsafe names, overlong components, case/normalization collisions and unsupported entries. No path flattening or silent renaming.
- SHA-256 during copy, fsync, separate staging read-back, atomic no-replace publication, final inventory and checksum checks. Reports and staging are outside the copied directory tree.
- Interrupted jobs retain their partial files and manifest. Resume checks the medium fingerprint, authorization, destination identity, completed output and source bytes before skipping verified files. Interrupted or mismatched output is not marked verified.

## Requirement results

| Requirement | Run 2 software evidence | Remaining qualification |
| --- | --- | --- |
| F05 Discovery | Startup fixture, insert/remove/replacement and simulated udev partition events | Actual controller and USB/card swap on Linux guest |
| F06 Protect originals | Immutable fixture; dirty and unknown sources rejected; reader prototype fails closed | Real kernel/block read-only setup and independent source-byte comparison |
| F08 Filesystems | Four filesystem policy fixtures; locked and unsupported explicitly reported | Real NTFS, exFAT, FAT32, ext4 disk images and qualified drivers |
| F09 Preflight | Transactional space reservations, overlapping output refusal, free-space floor and destination loss | Real SMB volume quotas, mount stability and multi-worker pressure |
| F10 Complete import | Inventory, hidden entries, empty dirs, Unicode and timestamps checked | Real filesystem metadata and large imports |
| F11 Deep paths | Descriptor-relative paths beyond 4 KiB; exact collisions and overlong-name exceptions | Actual SMB/ZFS limits and Unicode/case behavior |
| F12 Safe output | Staging retention, exclusive publication race, post-rename recovery | Atomic no-replace and durability on actual SMB target |
| F13 Integrity | Hash mismatch, missing directory and tamper tests | Real storage path validation; checksum is not a disk-media audit |
| F25 Interruption | Disconnect/replacement, identity checked resume and another queued job | Physical unplug/replug, active parallel jobs, actual share loss |
| F26 Removal | Lease and revocation gates | Every physical volume/handle released and controller behavior |
| F34 Registry | Persistent device, connection and medium records; ambiguity handling | Real bridge/card identities and history scale |
| F35 Consent | Once, remember, block, unblock, revoke including mid-copy | Real access service and worker isolation |
| F37 Selection | Deep subtree and single file selection, exact manifest | Real volume enumeration and large selections |

No F-item is declared hardware passed. F06 and F08 are blocked on physical/filesystem qualification. The other Run 2 items have synthetic evidence with open acceptance checks. See [register](REQUIREMENTS.md#run-2).

## Verification meaning

The hash compares bytes acquired through the copy path with the separately opened destination file after flush, and a final scan verifies selected inventory and saved file digests. OS or NAS cache can still serve those reads. This is not a guarantee of persistence on each platter, proof of RAIDZ2 health, an independent backup or forensic acquisition. Retain the source and verify the pool using the administrator's storage checks. Access times may be changed by later reads, and ACLs, ownership, xattrs, alternate data streams, special files, links and filesystem-specific timestamps are not guaranteed. The reports disclose these limits; they must never be treated as an exact disk image.

The source policy references [ext4 kernel documentation](https://www.kernel.org/doc/html/latest/admin-guide/ext4.html) and [NTFS3 kernel documentation](https://www.kernel.org/doc/html/latest/filesystems/ntfs3.html). These are policy inputs, not evidence that the TrueNAS guest driver is qualified.

## Reproduction and limitations

Run from the repository root with the locked development dependencies:

```bash
python -m unittest discover -s tests -v
node --check xel_importer/static/app.js
PYTHONPATH=. python tests/browser_smoke.py --https-only
PYTHONPATH=. python tests/browser_smoke.py
python deployment/c/udev_inventory.py
```

Results on the development environment:
 
| Check | Result |
| --- | --- |
| Python unittest discovery | **35 passed**, including Run 1 regression tests, authenticated API import, multi-volume fixture, identity/revocation, reservation, deep paths, injected EDQUOT, corrupt read-back, publication races and resume. |
| JavaScript syntax | **Passed** via Node. |
| Live local HTTPS | **Passed**. Trusted temporary CA certificate, Secure session cookie. |
| Desktop/mobile browser smoke | **Blocked**. Chromium launcher exists but its executable is missing. The new import flow is included in the smoke script but was not rendered or exercised in a browser. |
| Actual udev startup inventory | **Executed**, zero candidates, explicitly unqualified. Synthetic event parser tests pass. |

All data written by tests is disposable. The full browser smoke script requires executable Chromium and Playwright; TLS checks are separate. No real filesystem formatting, mount, or USB test is possible in the current environment. No qualified SMB destination, hardware write blocker, TrueNAS controller or D+ helper is available. The fixture reader is not a production hardware adapter. The manifest builds an in-memory plan and this version has not been tested with a 12 TB archive or very large inventories. Do not start a real migration using this version.

## Next run

Run 3 owns disk acquisition, saved-image inspection and recovery (F14 through F21, F40). Reuse the locked connection contract, reservations, durable job records and exclusive output rules. Use disposable raw fixtures, and keep real imaging disabled until the actual raw source adapter and GNU ddrescue process are qualified. Run 4 owes resource limits and parallel execution. Run 5 owes full integration, offline packaging, hardware acceptance, and the operator handoff. No user test is requested yet.
