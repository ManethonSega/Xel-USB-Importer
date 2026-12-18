# Run 7: Complete real filesystem import

**Status:** Development candidate implemented; production acquisition and target qualification remain blocked. See evidence and open gates below.

**Owns:** F03, F04, F08, F09, F10, F25, F26

[Master plan](../tasks/plan.md) | [Tasks](../tasks/todo.md) | [Previous: Run 6](RUN_6.md) | [Next: Run 8](RUN_8.md)

## Objective and dependencies

Connect protected lease to real partition/filesystem reading and authorized TrueNAS destination. Operator connects a drive, picks approved destination, creates folder and clicks Import, with clear preflight and progress. Run 6 protection/identity contracts mandatory. Destination enforcement completes F36 integration. Native imaging interruption/release retested in Run 8.

## Work breakdown

| Task | Work and likely locations | Dependency / size | Acceptance and planned evidence |
| --- | --- | --- | --- |
| 7.1 | Destination adapter, scoped TrueNAS service-account/ACL model, admin authorization review, role UI, trusted local HTTPS and durable credentials isolated from browser secrets. Safe descriptor-relative folder browse/create in storage.py, app.py, db.py. | 6.4 / L | Real SMB test share where available plus malicious path/symlink/alias tests; deny unauthorized roots, revoked grants, read-only share, expired session and self-approval. Background jobs survive browser closure; no secrets in logs. |
| 7.2 | Enumerate partitions (GPT/MBR, multiple volumes); isolated read-only filesystem access for NTFS, exFAT, FAT32, ext4 with pinned tools/drivers, no replay/repair or unprotected mount. Identify locked/unsupported types. | 6.3 / L | Real generated filesystem images, compare source before/after; dirty fixtures safe or explicitly refused. Corrupt offsets/sizes, unsupported/encrypted partitions, multi-volume and hostile links/names. |
| 7.3 | Bind reader to importer.py/source_tree.py, full tree and subtree, metadata, long paths, Unicode, empty/hidden folders, collision handling, no overwrite and staging publication. Health/space/target preview, shared reservations and quota/loss checks. | 7.1, 7.2 / L | Exact inventory and hashes for supported entries, list unsupported metadata/path exceptions; no silent rename. Combined requests exceeding space held; quota failure preserves partials, no fallback SSD. |
| 7.4 | Real interruption, identity revalidation and safe removal across all source handles, mounts and workers; durable manifests, checkpoints and resume. UI accurate safe-to-remove state. | 7.2, 7.3 / M | Revoke, unplug, restart, substitute identical-model media, stale mount and lost storage; only matching source resumes after validation. Busy handle prevents release. Unrelated jobs continue. |
| 7.5 | One-click end-to-end UX, import reports, exact exceptions, directory/hash verification, alerts and duplicate awareness; revalidate scheduling/grants at launch. | 7.1–7.4 / M | Desktop/mobile actual workflows, failed verification, restricted path, partial copy, resumption and release; cache limitation stated, read-back after close/flush where feasible, scrub separate. |
| 7.6 | Package dependencies, full common regression, lab integration, audit and handoff. | 7.1–7.5 / M | Reload exact artifact offline with real generated filesystem fixtures; verify negative cases/prior gates. Document unperformed SMB/hardware checks, refresh screenshots and successor. |

## Test matrix and exit gate

- F03/F04/F36: actual scoped ACL boundary, review workflow, revocation after scheduling, no admin secret, share identity and TOCTOU constraints; deep paths and symlink races.
- F08/F10/F11/F12/F13/F37/F38: byte corpus across required filesystems/partitions, complete vs selected tree, path/name incompatibilities, duplicate signals only, metadata limitations and read-back mismatch. Locked/unsupported media explicitly unavailable. Suspect HDD directed to safer imaging.
- F09/F25/F26: read-only preflight, health warnings without prolonged fragile-drive scan, quota/disconnect, reboot, substitute source refused, release requires all mounts/leases closed, never unmount unrelated devices.
- F27/F28/F35/F39/F43: alerts, history, authorization, scheduled revalidation and safe degradation, including fixture flows.
- H03/H04/H08 lab rehearsal, H02/H06 target tests in Run 11. Test CIFS semantics on isolated SMB where possible; local tests not equivalent to ZFS/SMB qualification.

Checkpoints after 7.2 and 7.4. Execute [common contract](../tasks/plan.md#mandatory-execution-contract-for-every-run), deliver reader, real import, destination UI, interruption/release, corpus, packaging, actual reports/screenshots. Protection, overwrite or silent omission failure blocks workflow.

## Incoming handoff

**Incoming Run 6 candidate:** [545d746](https://github.com/ManethonSega/Xel-USB-Importer/commit/545d74620b4bcd651c187e2bb70c7406eb5c097d), version 0.6.0. [Architecture and threat model](RUN_6_ARCHITECTURE.md), [Run 6 checkpoint](RUN_6.md), [CI 50372677781](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50372677781) (all three jobs passed). [Exact bundle, logs and screenshots](evidence/run6/README.md). 85 regression tests passed, including 11 new candidate tests, plus actual disposable loop RO and C metadata browser tests at both sizes. Archive digest verified independently. No physical target tests or qualified raw-source work. All Run 6 production gaps stay open.

### Revised prerequisites and integration contract

1. **7.0 (blocking prerequisite for physical input):** review Run 6's proof and exact artifacts, implement an isolated guest worker rather than giving the web process raw device access. Keep PrivateDevices and no host-wide privileges. Use `LinuxInventory.scan` and opaque `CAdapter.sources` IDs; no browser `/dev` paths. Check the physical controller, root hub/port policy and source observation independently. Diskseq, size, sector geometry, ancestry and event generation must agree; on disappearance/event loss, invalidate grants and close worker access. Never claim a reader label, serial hint or device path proves medium identity.
2. **7.0a (F06/F07/F32 carry-over):** prove a safe pre-filesystem read-only protection lifecycle in an isolated disposable guest. Run 6 only observes existing kernel RO and refuses writable/mounted/held sources. Design and test how to apply kernel read-only before any parser or mount (or explicitly require preprotected/hardware-blocked media if automatic protection cannot be safely proved). Verify automount disabled and controller not shared with host-required devices. Do not mount originals or grant broad privileges. Target controller/IOMMU, USB hotplug and source bytes still require Run 11. Until evidence exists, keep physical source gate closed; use generated filesystem images for independent Run 7 development.
3. **7.1:** connect scoped destination permission to the same worker's authorization boundary. `SourceLease(record, callback)` requires typed `LeaseChecks(connection, port, source_grant, destination, target_qualified)`, every field true, checked at open and before/after bounded reads. Do not pass synthetic booleans or use manual activation as permission. A callback must validate exact current observation, operator once intent (15-minute expiry), port and destination grant, lease exclusivity, policy and target authorization. Run 6 intentionally does not implement a privileged helper or call the lease from the web API. Design the boundary and test failures before exposing any new raw I/O.
4. **7.2–7.4:** actual parser for generated NTFS/exFAT/FAT32/ext4 fixtures independent of physical gating; no replay/repair, handle partition offsets and malformed images, unmount only app-owned private mount namespaces where supported. Add worker process lifetime, revocation and cleanup tests including blocking kernel reads and stale connection; do not mark safe removal on a metadata-only observation. Report native engine process/FD-specific work to Run 8.
5. **7.5–7.6:** preserve schema 7 `device_labels` private per user and `c_grant_expiry` cascade, registry screens and all prior synthetic workflows. Add real worker/ACL tests, updated package check, fresh screenshots and handoff. No status uplift for metadata or loop tests. Keep Run 6 F05/F34 (actual hardware discovery/identity), F06/F07/F32 (protection and real worker) and F36 (destination joint authorization) visible with their actual evidence.

### Revised acceptance emphasis

- Add actual C authority tests for denied target, port, source or destination independently, expiry, monitor failure and TOCTOU replacement; current source lease primitive tests use mock I/O for revoke and a separate lab loop check for kernel ABI. No real device mount in 0.6.0.
- Confirm all unqualified modes fail closed while authorized saved images continue. Run 7 may advance safe filesystem and destination components even when physical tests remain blocked, but cannot label physical import implemented without proof.
- Use [Run 6 architecture](RUN_6_ARCHITECTURE.md) for supported shape (USB mass-storage SCSI sd* under one configured guest controller; unknown blocks omitted), explicit reason codes and D+ findings. Carry native descriptor process supervision and no unmanaged duplicate FDs to Run 8/9.
- At the first Run 7 checkpoint reassess the extra blocking worker/protection effort, revise sizes and order in the master checklist, and keep original F pass conditions unchanged.

## Mandatory successor update

Edit [RUN_8.md](RUN_8.md): supply tested raw-handle API, mount isolation/cleanup, destination/credential API, quota and publication semantics, interruption/revalidation state, image/recovery output policy, corpus and failures. Adjust Run 8 tests to delivered storage and safety interfaces. Identify F36 status and native interruption checks remaining. Update master plan, checklist and required evidence.

## Candidate checkpoint (2026-12-18)

- Native development reader uses bounded MBR/GPT geometry, sealed regular memfd slices and a separate TSK process with a restrictive syscall allowlist. It does not mount, replay, repair, open host paths or accept physical blocks. The actual demo native file-import path is opt-in and accepts a fixed generated image. Corpus execution and package CI results must be recorded before any format-support claim.
- Schema 8 adds explicit local review administrator roles, request decisions and grant audit events. A separate administrator grants only pre-registered roots and cannot self-approve; locally managed SMB account and ACL remain external. No web credentials for SMB. New CLI registers a share without granting all users. Existing operators require explicit local admin designation.
- Native file copies use independent source/destination authorization callback, exclusive staging, separately flushed/read-back SHA-256, full inventory and retained partials. Recheck grants during bounded native worker reads and destination hashing. Physical C and D+ gates stay closed; no actual hardware or real SMB claim.

### Additional candidate tests before final gate

A supervised raw block worker prototype now checks an already read-only FD at the kernel ABI in a separate process, with bounded request/reply, independent authority checks throughout, process-group termination and confirmed child exit. It remains internal to a future isolated authority service; no API or physical acquisition enabled. Automatic kernel read-only provisioning and guest automount isolation are not qualified; require preprotected media and independent target qualification. A disposable loop lab exercises read-only access and each independent denial, including mid-read revocation.

The generated corpus now includes a real multi-volume GPT image and long Unicode ext4 paths. On the ephemeral CI runner we attempt a disposable populated exFAT image and isolated loopback Samba/CIFS checks. A failed capability check is explicitly BLOCKED, never a successful physical test. The native demo source can test an explicitly approved writable CIFS root; all other synthetic and physical input gates remain unchanged.

## Final verified result and open-ended audit

**Development candidate 0.7.0, not production-complete.** Code `7b6f733aee3d321fc125d1c8d1962f6b195f8a02`; [CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50378737895) all three jobs passed. [Final evidence](evidence/run7/README.md); [41 actual screenshots](screenshots/run7/README.md); [implementation and security boundary](RUN_7_ARCHITECTURE.md). All 94 tests passed (nine additional compared with Run 6). No user hardware or originals were used.

| Work item | Verified advance | Still open |
| --- | --- | --- |
| 7.0 / 7.0a | Supervised read-only block process; disposable loop, five independent authority conditions, live revoke/reap, denied write, medium hash unchanged | Pre-filesystem RO provisioning, trusted isolated authority service, actual hotplug/automount and hardware ownership |
| 7.1 | Schema 8 role and request review; registered roots; real isolated SMB/CIFS copy, server-side bytes, ACL denial and grant revocation; no browser admin secrets | Actual scoped TrueNAS service account / ACL / trust / quota and system setup |
| 7.2 | Real FAT16/FAT32/ext4/NTFS/exFAT allocated entries, GPT/MBR, multi-volume tree; no mounts in reader; dirty/unsupported refusal; sealed worker isolation | Arbitrary and large media, sustained parser, broader corruption/unsupported/locked cases |
| 7.3 | Native sample integrated copy, hash/tree verify, staging, no-overwrite, deep (32 levels), Unicode/hidden/empty folders | General native media and scale; 128 MiB source and 512-level parsing bound; unsupported metadata explicit; pooled quota/health tests |
| 7.4 | Actual kernel RO loop and managed child termination with denial/revocation | Physical substitution, kernel-blocked reads, durable physical resume and complete release |
| 7.5 | Native fixed sample preview/report, separate admin review, desktop and mobile, revalidate during copy/read-back | Native scheduling, arbitrary physical selection, full interruption experience, physical notifications |
| 7.6 | Full regression, actual browser screenshots, bundled build, independent archive reload and history/restore tests | Real target acceptance and finished standalone installer |

Audit findings/fixes: Native process isolation is separate from application authorization; do not make web service privileged. Python environments can omit exported seal constants: use checked Linux ABI constants and test actual sealing, not a bypass. Browser review corrected narrow-button wrapping, stale volume selection and report wording; responsive test checks action height and overflow. Native read-back verifies copy path, not physical disk or scrub. Source data unchanged in corpus and block lab. No unsupported metadata is silently claimed preserved. New local role migration requires explicit administrator action and does not grant previously unapproved roots. No production scope uplift for successful packet, protocol or fixture checks.

**Requirements:** F08 advances M to P (actual multi-format filesystem engine). F03/F04/F09/F10/F25/F26/F36 stay P; F06/F32 stay M; F07 remains P. F11 and other historical S entries stay within the original tested fixture scope, not full physical/native coverage. General directory preservation is still bound by native limits. Current totals: **15 S, 25 P, 4 M**, 29 open, zero closed by this run. Full target qualification remains blocked. [Updated register](REQUIREMENTS.md) and [updated audit](OPEN_ENDED_AUDIT.md).

**Successor:** [Run 8 revised prerequisites and acceptance](RUN_8.md#incoming-handoff). Prioritize immutable large-image descriptors and independently supervised workers before extending ddrescue/TSK/PhotoRec to arbitrary saved images. Do not remove sealed-source guard, enable physical flag, or claim a map complete just because hashes match. Reuse scoped review/callback and CIFS negative lab; carry remaining native source lifetime and target safety to Runs 8–11. Original specification unchanged.
