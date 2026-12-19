# Run 13 open-ended audit (0.13.0)

**Decision: NO-GO for production or original-media testing.** The developer has no access to the Lenovo x3650 M5, TrueNAS 25.10 host, USB controller, test pool or expendable physical media. C now has a separately privileged disposable-guest authority candidate, with kernel and IPC lab evidence; it has no qualified physical USB acquisition. D+ now has a restricted single-static-device OCI helper candidate with disposable-loop evidence; production automatic USB hotplug remains unavailable. This is a conservative software checkpoint, not a fully finished app.

## All 44 requirements

S means implemented inside the tested software scope, not physical acceptance. P means partial. M means the central production implementation is missing. Use the original [specification](Xel_USB_Importer_Functional_Specification.md) and [full acceptance register](REQUIREMENTS.md) for normative wording. Prior exact artifact evidence is in [Runs 6–10](../tasks/plan.md); Run 13 retests the integrated software candidate, including the Run 12 C authority and the 0.11.1 saved-image recovery update. Each ID appears exactly once.

| ID | Status | Observed software capability and remaining gate |
| --- | :---: | --- |
| F01 | S | Offline bundled UI and HTTPS desktop/mobile smoke; target LAN and trust still unperformed (H10). |
| F02 | P | Setup guide and independent prepared-guest install, tools and capacity checks; physical qualification and full appliance absent. |
| F03 | P | Local account, scoped root grants, independent review and CIFS lab; actual TrueNAS ACL/account integration open. |
| F04 | P | Descriptor-relative authorized folder browser, creation and copy controls; real target SMB permissions/quotas untested. |
| F05 | P | Guest C inventory, serial hints, partition geometry, independent authority status and connection epochs. Actual hotplug, filesystem labels and readable-space results remain open. |
| F06 | P | C one-way kernel read-only candidate; D+ requires independently preprotected static mapping and verifies actual RO at descriptor acquisition/read. Actual target pre-mount protection, dirty media and native jobs remain unqualified. |
| F07 | P | Controller/port/sysfs, generation checks, exclusive read-only worker; static D+ rejects unknown mapping. Actual host boot, SSD and pool exclusions, mount namespaces and controller ownership require target proof. |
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
| F26 | P | Actual scoped D+ loop holder denied duplicate ownership, released on idle revoke and container teardown; actual USB unplug, physical power loss and complete device release remain unqualified. |
| F27 | S | Job history and authorized reports/export; no production job evidence. |
| F28 | S | Alerts for fixture approvals, failure, cancellation and completion; physical events unqualified. |
| F29 | P | Actual OCI cgroup limits and requested/enforced comparison; live physical I/O budgeting and target resource settings open. |
| F30 | S | No-overwrite/retained output, metadata backup; actual snapshot/hold and external backup policies required. |
| F31 | P | Offline prepared-guest config and local stopped mode rehearsal; no actual C/D+ ownership migration. |
| F32 | P | Distinct guest root daemon, deployment templates, UID-checked private broker and isolated worker with actual bounded loop reads and confirmed release. Real VM controller assignment/hotplug/reboot, production job integration and ownership unqualified. |
| F33 | P | Separate non-root cap-free static helper with one exactly assigned read-only block mapping, peer/epoch checks, separate tickets, bounded seek/read and real OCI disposable loop/teardown test. TrueNAS-supported arbitrary dynamic USB assignment, pre-mount protection, real hardware hotplug and native ddrescue source integration remain unavailable. |
| F34 | P | C serial hint/epoch/revoke and D+ exact pinned generation; D+ retires after loss and rejects old ticket on restart. Actual media swap, stable fingerprints and hotplug event delivery unqualified. |
| F35 | S | Fixture grant/revoke/block isolation and persistent block; physical permission tests unperformed. |
| F36 | P | Separate C authority source/destination grants; D+ static helper enforces independent per-job source and destination receipt and app web remains disabled. Real TrueNAS ACL and native application job integration open. |
| F37 | S | Selected file, folder and volume workflows on fixtures; no real source parser integration. |
| F38 | S | Duplicate/hash reporting without automatic merging/deleting; archive-scale target performance open. |
| F39 | S | Durable schedules, timezone and missed-start reviews; physical source revalidation unperformed. |
| F40 | P | Fixture chain with complete-map gate and provenance; live image-first and general carving absent. |
| F41 | S | Resource profiles, pending changes and actual lab ceilings; target envelope review required. |
| F42 | P | Redacted diagnostics now show separate D+ helper status and mandatory blocked target gates. Actual TrueNAS host, USB monitor and helper service health remain unqualified. |
| F43 | S | Physical HTTP jobs fail closed in both methods even with healthy disposable broker status or manual activation; independent saved-image workflow remains available. |
| F44 | P | Version 2 complete import/recovery tree reconciliation, image/map and trusted range checks, restored retained-root review and independent copied bytes. Partial-job trees, arbitrary path rebind and actual cross-host migration not qualified. |

**Totals: 16 S, 28 P, 0 M, 28 open.** F33 advances M to P because a separately restricted D+ helper now implements the central bounded acquisition mechanism and passes actual OCI read-only loop and release checks. Arbitrary physical hotplug remains absent. No requirement advances to S or Hardware passed. All applicable target acceptance gates remain unsatisfied.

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

Run 13 has no target proof, not a failed hardware experiment. See [exact software tests and artifacts](evidence/run13/README.md) for the scope of the qualification evidence. Developer work precedes operator testing.

## Remaining engineering decision

See [next action](NEXT_ACTION.md). Do not ask Xel to test irreplaceable drives to compensate for missing software. Further engineering is required. Run 14 is next and requires separate authorization from the user; preserve the D+ target blocker and do not weaken source protection. No production tag.
