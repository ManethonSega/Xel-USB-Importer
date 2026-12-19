# Run 11 terminal release audit (0.11.0)

**Decision: NO-GO for production or original-media testing.** The developer has no access to the Lenovo x3650 M5, TrueNAS 25.10 host, USB controller, test pool or expendable physical media. Neither C nor D+ has qualified physical source authority. This is a conservative software checkpoint, not a fully finished app.

## All 44 requirements

S means implemented inside the tested software scope, not physical acceptance. P means partial. M means the central production implementation is missing. Use the original [specification](Xel_USB_Importer_Functional_Specification.md) and [full acceptance register](REQUIREMENTS.md) for normative wording. Prior exact artifact evidence is in [Runs 6–10](../tasks/plan.md); Run 11 retests the integrated software candidate. Each ID appears exactly once.

| ID | Status | Observed software capability and remaining gate |
| --- | :---: | --- |
| F01 | S | Offline bundled UI and HTTPS desktop/mobile smoke; target LAN and trust still unperformed (H10). |
| F02 | P | Setup guide and independent prepared-guest install, tools and capacity checks; physical qualification and full appliance absent. |
| F03 | P | Local account, scoped root grants, independent review and CIFS lab; actual TrueNAS ACL/account integration open. |
| F04 | P | Descriptor-relative authorized folder browser, creation and copy controls; real target SMB permissions/quotas untested. |
| F05 | P | Guest C metadata inventory and connection epochs; no arbitrary physical device acquisition or filesystem probe. |
| F06 | M | RO descriptor/kernel and supervised disposable loop primitives; no pre-automount deployed automatic source protection. |
| F07 | P | Controller/port/sysfs and diskseq checks, exclusive FD primitive; no target boot/pool exclusion and raw authority. |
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
| F21 | P | PhotoRec known-fixture signature workflow; arbitrary saved-image sandbox/carving unavailable. |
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
| F32 | M | C metadata-only. No deployed separately privileged read-only physical acquisition authority or qualified controller. |
| F33 | M | D+ restricted helper unavailable; disabled descriptor prototype does not qualify TrueNAS arbitrary hotplug. |
| F34 | P | Source labels, metadata epochs and once approvals; actual stable identity/card swaps unqualified. |
| F35 | S | Fixture grant/revoke/block isolation and persistent block; physical permission tests unperformed. |
| F36 | P | Separate port/source/root authorization models; physical authority/ACL revalidation unproved. |
| F37 | S | Selected file, folder and volume workflows on fixtures; no real source parser integration. |
| F38 | S | Duplicate/hash reporting without automatic merging/deleting; archive-scale target performance open. |
| F39 | S | Durable schedules, timezone and missed-start reviews; physical source revalidation unperformed. |
| F40 | P | Fixture chain with complete-map gate and provenance; live image-first and general carving absent. |
| F41 | S | Resource profiles, pending changes and actual lab ceilings; target envelope review required. |
| F42 | P | Redacted diagnostics, tools, capacity, current/candidate resource checks and clearly blocked H01–H12; actual host/helper health not qualified. |
| F43 | S | Physical access fail-closed in both modes, manual activation cannot override; independent saved-image workflow remains available. |
| F44 | P | Version 2 complete import/recovery tree reconciliation, image/map and trusted range checks, restored retained-root review and independent copied bytes. Partial-job trees, arbitrary path rebind and actual cross-host migration not qualified. |

**Totals: 16 S, 25 P, 3 M, 28 open.** No requirement was promoted merely because a partial lab improvement passed. Missing: F06, F32, F33. All 44 hardware acceptance dependencies remain unsatisfied.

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

Run 11 has no target proof, not a failed hardware experiment. [Exact software tests, CI and screenshots](evidence/run11/README.md) passed for the development candidate (126 tests; 94 actual screenshots; all three jobs). Developer work precedes any operator testing.

## Remaining engineering decision

See [next action](NEXT_ACTION.md). Do not ask Xel to test irreplaceable drives to compensate for missing software. Further engineering is required and not automatically authorized as a new run. No production tag.
