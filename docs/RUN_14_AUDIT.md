# Run 14 open-ended audit (0.14.0)

**Decision: NO-GO for production or original-media testing.** Actual Lenovo x3650 M5, TrueNAS 25.10 host, USB controller, pool and physical devices were unavailable. The private reviewed native import path now connects a disposable authority session to the native parser, queue and verified writer. No production service enables the broker or physical HTTP acquisition. C and D+ target qualification remain blocked.

## All 44 requirements

S means implemented inside the tested software scope, not physical acceptance. P means partial. M means the central production implementation is missing. Use the original [specification](Xel_USB_Importer_Functional_Specification.md) and [full acceptance register](REQUIREMENTS.md) for normative wording. Prior exact artifact evidence is in [Runs 6–10](../tasks/plan.md); Run 14 retests the integrated candidate, including both prior authority candidates and the saved-image recovery workspace. Each ID appears exactly once.

| ID | Status | Observed software capability and remaining gate |
| --- | :---: | --- |
| F01 | S | Offline bundled UI and HTTPS desktop/mobile smoke; target LAN and trust still unperformed (H10). |
| F02 | P | Setup guide and independent prepared-guest install, tools and capacity checks; physical qualification and full appliance absent. |
| F03 | P | Independent one-use job/connection/operator/peer/root/folder receipts, app-local grant checks, writer ACL lab; actual TrueNAS-admin rights and persistent trusted issuance not integrated. |
| F04 | P | Exact descriptor-relative reviewed folder/parent identity, no local CIFS fallback, verified output and actual lab SMB permissions; target dataset-specific ACL, quotas and read/filter semantics remain open. |
| F05 | P | Guest C inventory, serial hints, partition geometry, independent authority status and connection epochs. Actual hotplug, filesystem labels and readable-space results remain open. |
| F06 | P | C one-way kernel read-only candidate and private native bounded parser integration; D+ requires independently preprotected mapping. Actual target pre-mount timing, dirty/fragile USB and physical acquisition unqualified. |
| F07 | P | Controller/port/sysfs, generation checks, exclusive read-only worker; static D+ rejects unknown mapping. Actual host boot, SSD and pool exclusions, mount namespaces and controller ownership require target proof. |
| F08 | P | Real four-volume GPT FAT32/ext4/NTFS/exFAT native parser through reviewed fixture sessions; C disposable loop to CIFS. Physical partition discovery, arbitrary/damaged devices and raw imaging option remain unqualified. |
| F09 | P | Reviewed identity, parent, exact job, estimated inventory, actual capacity and free-space/reservation recheck; real target quota, physical health and skip-long-inventory policy unqualified. |
| F10 | P | Native private reviewed queued copy, real C disposable loop/CIFS bytes, generated GPT deep/hidden/Unicode/empty tree and explicit metadata warnings. No arbitrary physical import, target path and full metadata qualification. |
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
| F22 | P | Two independently reviewed generated authority sessions can run private native imports; existing mixed native fixture jobs and same-image queueing. Actual simultaneous physical device/resource qualification open. |
| F23 | S | Durable queue controls, pause/cancel and restart-scan separation; real physical worker control unperformed. |
| F24 | P | Stage/byte counters, conditional ETA and aggregate metrics; physical speed and errors unmeasured. |
| F25 | P | Reviewed queued and running revoke, disconnect, capacity and restart lab checks; physical device removal/reconnect and resume remain unqualified. |
| F26 | P | Actual scoped D+ loop holder denied duplicate ownership, released on idle revoke and container teardown; actual USB unplug, physical power loss and complete device release remain unqualified. |
| F27 | S | Job history and authorized reports/export; no production job evidence. |
| F28 | S | Alerts for fixture approvals, failure, cancellation and completion; physical events unqualified. |
| F29 | P | Actual OCI cgroup limits and requested/enforced comparison; live physical I/O budgeting and target resource settings open. |
| F30 | S | No-overwrite/retained output, metadata backup; actual snapshot/hold and external backup policies required. |
| F31 | P | Offline prepared-guest config and local stopped mode rehearsal; no actual C/D+ ownership migration. |
| F32 | P | Guest-only source authority now usable by a private reviewed native import on actual disposable loop. Real VM controller/boot/pool exclusion, hotplug/reboot and production job integration unqualified. |
| F33 | P | Separate static non-root helper with actual OCI loop boundary; equivalent reviewed native import path tested with generated D+ transport, not composed physical acquisition. Safe arbitrary TrueNAS hotplug and independent pre-mount protection unresolved. |
| F34 | P | C serial hint/epoch/revoke and D+ exact pinned generation; D+ retires after loss and rejects old ticket on restart. Actual media swap, stable fingerprints and hotplug event delivery unqualified. |
| F35 | S | Fixture grant/revoke/block isolation and persistent block; physical permission tests unperformed. |
| F36 | P | Independent source and destination receipt issue/expiry/revoke plus app root and source grants rechecked during private import; actual TrueNAS ACL broker persistence and physical operator integration remain open. |
| F37 | S | Selected file, folder and volume workflows on fixtures, including native selected import through independent reviewed transport; physical selection unqualified. |
| F38 | S | Duplicate/hash reporting without automatic merging/deleting; archive-scale target performance open. |
| F39 | S | Durable schedules, timezone and missed-start reviews; physical source revalidation unperformed. |
| F40 | P | Fixture chain with complete-map gate and provenance; live image-first and general carving absent. |
| F41 | S | Resource profiles, pending changes and actual lab ceilings; target envelope review required. |
| F42 | P | Redacted diagnostics now label reviewed native import as private disposable-only; actual target helper, SMB service and USB monitor health remain unqualified. |
| F43 | S | Physical HTTP import remains fail-closed in C and D+ even with manual activation or healthy simulated authority; private lab and existing saved-image path are separate. |
| F44 | P | Version 2 complete import/recovery tree reconciliation, image/map and trusted range checks, restored retained-root review and independent copied bytes. Partial-job trees, arbitrary path rebind and actual cross-host migration not qualified. |

**Totals: 16 S, 28 P, 0 M, 28 open.** F03/F04/F08/F09/F10 advance in implementation depth; none is fully closed. No status is promoted on lab-only results. Separate target acceptance remains unsatisfied.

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

Run 14 has no target proof, not a failed hardware experiment. See [exact software tests and artifacts](evidence/run14/README.md) for the scope of the qualification evidence. Developer work precedes operator testing.

## Remaining engineering decision

See [next action](NEXT_ACTION.md). Do not ask Xel to test irreplaceable drives to compensate for missing software. Further engineering is required. Run 15 is next and requires separate authorization from the user; preserve the D+ target blocker and do not weaken source protection. No production tag.
