# Run 12 open-ended audit (0.12.0)

**Decision: NO-GO for production or original-media testing.** The developer has no access to the Lenovo x3650 M5, TrueNAS 25.10 host, USB controller, test pool or expendable physical media. C now has a separately privileged disposable-guest authority candidate, with kernel and IPC lab evidence; it has no qualified physical USB acquisition. D+ remains unavailable. This is a conservative software checkpoint, not a fully finished app.

## All 44 requirements

S means implemented inside the tested software scope, not physical acceptance. P means partial. M means the central production implementation is missing. Use the original [specification](Xel_USB_Importer_Functional_Specification.md) and [full acceptance register](REQUIREMENTS.md) for normative wording. Prior exact artifact evidence is in [Runs 6–10](../tasks/plan.md); Run 12 retests the integrated software candidate, including the 0.11.1 saved-image recovery update. Each ID appears exactly once.

| ID | Status | Observed software capability and remaining gate |
| --- | :---: | --- |
| F01 | S | Offline bundled UI and HTTPS desktop/mobile smoke; target LAN and trust still unperformed (H10). |
| F02 | P | Setup guide and independent prepared-guest install, tools and capacity checks; physical qualification and full appliance absent. |
| F03 | P | Local account, scoped root grants, independent review and CIFS lab; actual TrueNAS ACL/account integration open. |
| F04 | P | Descriptor-relative authorized folder browser, creation and copy controls; real target SMB permissions/quotas untested. |
| F05 | P | Guest C inventory, serial hints, partition geometry, independent authority status and connection epochs. Actual hotplug, filesystem labels and readable-space results remain open. |
| F06 | P | Implemented guest-only automatic one-way kernel read-only candidate; actual disposable loop ioctl, exclusive read, denied write and unchanged backing hash demonstrated. No target pre-automount, dirty media, controller ownership or native-job integration proof. |
| F07 | P | Controller/port/sysfs, mount namespace, swap/holder and diskseq checks, exclusive read-only worker. Actual boot, both SSDs, all pool disks and occupied controller exclusions require target validation. |
| F08 | P | Actual generated FAT16/FAT32/ext4/NTFS/exFAT and GPT parser/import fixtures; arbitrary physical filesystem and all volumes not qualified. |
| F09 | P | Destination identity, reservations/free-space and source preflight; target quotas and failing-drive policy unqualified. |
| F10 | P | Generated tree copy, read-back, Unicode/empty paths; physical sources and full metadata support open. |
| F11 | S | Iterative deep-path handling, component/collision reporting; actual SMB path limits require H04. |
| F12 | S | Exclusive publication, staging and symlink protection; target filesystem semantics unperformed. |
| F13 | S | Source/destination hashing and inventory; not cache-bypassing or ZFS scrub. |
| F14 | P | Managed ddrescue regular fixture image and map; no actual physical raw source acquisition. |
| F15 | P | Bounded retry, map checkpoints and injected errors; physical device degradation and unplug recovery unqualified. |
| F16 | S | Coverage distinct from image SHA-256, canonical map checks; physical healthy-source comparison open. |
| F17 | S | Saved image registration/index/verify and searchable linked runs; bound and geometry limits documented. |
| F18 | P | Sealed and catalog-chunk-verified native saved-image extraction; arbitrary filesystems and multi-TB combinations not proven. |
| F19 | P | Fixture image-first chaining and saved-image recovery; live healthy scan disabled. |
| F20 | P | Conservative FAT deleted metadata and bytes; arbitrary deleted filesystem support and metadata fidelity incomplete. |
| F21 | P | 0.11.1 bounded contiguous scanner identifies seven signatures on authorized saved images, plus known-fixture PhotoRec. Generic fragmentation, allocation-map-aware free-space scanning and arbitrary PhotoRec sandbox remain open. |
| F22 | P | Concurrent independent native fixture jobs and same-image queueing; two physical device locks/lifecycle absent. |
| F23 | S | Durable queue controls, pause/cancel and restart-scan separation; real physical worker control unperformed. |
| F24 | P | Stage/byte counters, conditional ETA and aggregate metrics; physical speed and errors unmeasured. |
| F25 | P | Fixture stop/resume and revocation tests; physical removal/generation lifecycle open. |
| F26 | P | Supervised worker idle-revocation/death reaping and duplicate holder lab checks added; actual controller/helper and all external FD release unproved. |
| F27 | S | Job history and authorized reports/export; no production job evidence. |
| F28 | S | Alerts for fixture approvals, failure, cancellation and completion; physical events unqualified. |
| F29 | P | Actual OCI cgroup limits and requested/enforced comparison; live physical I/O budgeting and target resource settings open. |
| F30 | S | No-overwrite/retained output, metadata backup; actual snapshot/hold and external backup policies required. |
| F31 | P | Offline prepared-guest config and local stopped mode rehearsal; no actual C/D+ ownership migration. |
| F32 | P | Distinct guest root daemon, deployment templates, UID-checked private broker and isolated worker with actual bounded loop reads and confirmed release. Real VM controller assignment/hotplug/reboot, production job integration and ownership unqualified. |
| F33 | M | D+ restricted helper unavailable; disabled descriptor prototype does not qualify TrueNAS arbitrary hotplug. |
| F34 | P | Serial hints, epochs, expiry and revoke fix, no persistent trust from model or serial. Actual identical hardware, media swaps and reliable medium fingerprints still open. |
| F35 | S | Fixture grant/revoke/block isolation and persistent block; physical permission tests unperformed. |
| F36 | P | Independent root-owned port, local one-use source ticket and reviewed CIFS destination checks plus app-source and folder authorization before and after bounded reads. Automatic ticket issuance, production app jobs and effective TrueNAS ACL still open. |
| F37 | S | Selected file, folder and volume workflows on fixtures; no real source parser integration. |
| F38 | S | Duplicate/hash reporting without automatic merging/deleting; archive-scale target performance open. |
| F39 | S | Durable schedules, timezone and missed-start reviews; physical source revalidation unperformed. |
| F40 | P | Fixture chain with complete-map gate and provenance; live image-first and general carving absent. |
| F41 | S | Resource profiles, pending changes and actual lab ceilings; target envelope review required. |
| F42 | P | Redacted diagnostics, tools, capacity, current/candidate resource checks and clearly blocked H01–H12; actual host/helper health not qualified. |
| F43 | S | Physical access fail-closed in both modes, manual activation cannot override; independent saved-image workflow remains available. |
| F44 | P | Version 2 complete import/recovery tree reconciliation, image/map and trusted range checks, restored retained-root review and independent copied bytes. Partial-job trees, arbitrary path rebind and actual cross-host migration not qualified. |

**Totals: 16 S, 27 P, 1 M, 28 open.** F06 and F32 advance M to P because a central development implementation and actual kernel/broker evidence now exist. No requirement advances to S or Hardware passed. F33 remains missing. All applicable target acceptance gates remain unsatisfied.

## H01–H12 on the actual intended server

| Hardware check | C | D+ | Evidence still needed |
| --- | --- | --- | --- |
| H01 | Not performed / blocked | Not performed / blocked | Dedicated controller or restricted helper, RO before mount, exclusive ownership |
| H02 | Not performed / blocked | Not performed / blocked | Device insertion/swaps, grants, no writes, confirmed release |
| H03 | Not performed / blocked | Not performed / blocked | Local CA trust, exact scoped SMB share and ACL |
| H04 | Not performed / blocked | Not performed / blocked | Disposable real USB, exact corpus paths/digests and omissions |
| H05 | Not performed / blocked | Not performed / blocked | Physical geometry/coverage, retained map, simulated unreadable ranges |
| H06 | Not performed / blocked | Not performed / blocked | Independent physical drives, detach, correct identity resume |
| H07 | Not performed / blocked | Not performed / blocked | Actual target cgroup/guest limits, peak memory and throughput |
| H08 | Not performed / blocked | Not performed / blocked | Test quota, share loss, worker restart and scheduled identity |
| H09 | Not performed / blocked | Not performed / blocked | Actual saved physical image, metadata and signature recovery, unchanged source |
| H10 | Not performed / blocked | Not performed / blocked | Private LAN/offline mobile, reboot/reconnect, trusted HTTPS and redaction |
| H11 | Not performed / blocked | Not performed / blocked | Clean target restore, rollback, protected independent archive backup |
| H12 | Not performed / blocked | Not performed / blocked | Stopped handoff both directions, no simultaneous source holder |

Run 12 has no target proof, not a failed hardware experiment. See [exact software tests and artifacts](evidence/run12/README.md) for the scope of the qualification evidence. Developer work precedes operator testing.

## Remaining engineering decision

See [next action](NEXT_ACTION.md). Do not ask Xel to test irreplaceable drives to compensate for missing software. Further engineering is required. Run 13 is next and requires separate authorization from the user. No production tag.
