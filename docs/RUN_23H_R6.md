# Xel USB Importer | Run 23H-R6

2 January 2027 · Release candidate under review · No production deployment

## Evidence and decision

[Setup ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706564/artifacts/18471548249) · [Checksums, builds and limitations](R6_AUDIT.md#package-record) · [Guide](TRUENAS.md)

**22 of 40 passed in the stated lab scope. 18 remain open.** Each entry below retains its original acceptance scenario. Missing proof keeps a requirement open. Generated USB providers are useful for workflow regressions. They do not prove physical drive behavior. C is the dedicated card, D+ uses standard USB, and Combined must exercise each independently. No dedicated VM controls apply to standalone D+.

[R5 register](R5_CHECKS.md) · [Screenshots](screenshots/run23hr6/README.md) · [97 focused cases](evidence/run23hr6/unit.txt) · [Browser results](evidence/run23hr6/browser.txt) · [Boundary and interruption tests](evidence/run23hr6/large-and-interrupted.txt) · [Registry](evidence/run23hr6/registry.tsv)

[Extra large-file, PhotoRec, reference and navigation checks](evidence/run23hr6/extended.txt) · [Progress replay](evidence/run23hr6/reattach.txt)

[Detailed audit and R5 cross-check](R6_AUDIT.md) · [Additional controls and all three imaging engines](evidence/run23hr6/extra-controls.txt) · [Failure examples](evidence/run23hr6/failed-exports.txt)

### Control and throughput audit

[Named controls](evidence/run23hr6/buttons.tsv) · [Browser events](evidence/run23hr6/actions.tsv) · [Settings tests](evidence/run23hr6/settings.txt) · [CPU allowance trials](evidence/run23hr6/scaling.txt)

The two HTML templates include hosted screens, older interfaces and conditional buttons. Zeros mean no recorded click in these tests. A click records an event only. Check the related journey for its assertions. The browser probes use disposable images and destinations. The matched writer comparison uses 32 MiB for each trial, six alternating R5 and R6 pairs per setting. The CPU allowance and optional read and write delays are simulated. Real file contents and final hashes must agree.

* The folder list was stale when returning to Settings after creating a folder in Explorer. Refreshing on entry and dropping older responses fixed the reproducer across three modes.
* The state replay checks folder shortcuts, cancel, creation, history removal and undo, restoring a library listing and a deliberate deletion of a generated image while a neighboring file survives. The mobile replay checks all seven sections at 390 pixels and keyboard navigation. These two tests use the folder repair. The event inventory combines earlier traces and targeted repeats after the fixes. See the audit for scope.
* Reproduce a trace with `python tests/lab_r6_actions.py tests/lab_r6_state.py traces/state.tsv` after creating the traces folder. Generate the totals with `python tests/lab_r6_inventory.py traces results`. Set R5_BASELINE to the original managed_usb.py before running tests/lab_r6_scaling.py.

### Audit findings

* The [first offline build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53299683320) failed the three-PNG comparison. [The instrumented retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53301332021/job/165067627592) found one expected PNG and false Dovecot candidates. Its weak header collides with padding. The adapter now runs that detector separately and ignores pure zero padding. Earlier PhotoRec 7.1 tests did not expose this. [The isolated-detector build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53301982614/job/165069648385) recovered the three exact PNGs in two batches. Its subsequent imaging check failed. The Rust writer requires a nonblocking exclusive file lock. The imager now permits only this flock operation and the other tools retain their original syscall filters. A Linux process test exercised both filters. Full-catalog searches and private temporary copies may cost additional time and disk space.
* The review identified missing FAT12 deletion routing, ext/HFS type handling, unchecked lost slices, saved manual options, unconfirmed media error handling and masked image signatures. The revised adapter checks absolute offsets, report types, real output bytes, source identity before publication and detector-specific evidence. The review also found unclosed native resume and old interface paths. The detailed rows retain these.
* [Powered-off client](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53301331941/job/165067627096) succeeded on 71760f7. A [separate disposable crash-peer test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53301331966/job/165067627070) timed out after sending an acquisition request. The connection did not establish release. No bypass or shorter release check was introduced.
* The local harness first omitted the output directory variable for the controls script. After setting it, all three routes passed. The focused run has 95 passes and two local skips for the confined FFmpeg build. Browser-only controls, actual engine results, native fault injection and simulated providers are separate evidence classes.
* The original transfer implementation comes from 1b01115, managed_usb.py blob d1e892e7a5863d0245a2914661357d208b3780f1. Compare [paired timings](evidence/run23hr6/paired.txt) and [injected delays](evidence/run23hr6/delay.txt). Median paired throughput ratios were 1.0069 for images, 1.0053 for copies and 1.1059 for recovery writes. These are generated 48 MiB transfers on this machine. They do not time finding files, a full-drive scan or physical hardware. Parallel work can add read contention and synchronization overhead.
* [Repaired fork](https://github.com/ManethonSega/Unearth/tree/5f15ca28a38bddac2efa81af4ea7a3b293e5c605) uses the authorized search extent for supervised file lengths. Standalone defaults are preserved. Existing app state remains in place. No extra sign-in, device permission, static address, production qualification or approval step was added.

### Reproduce the local checks

Use a disposable checkout, the project test dependencies, the compiled reader on PATH, a test Chromium executable and PhotoRec. Set PYTHONPATH to the project root and tests. The browser scripts accept TEST_CHROMIUM, EXPLORER_GALLERY and RECOVERY_GALLERY. The density test needs more than 8.5 GiB of disposable free space. Nothing in this lab is an installation requirement.

```sh
python -m unittest -v test_r6_plan test_r6_paths test_r6_limits test_r6_photorec test_r5_batches test_r5_audit test_run20_recovery test_unearth_integration test_r5_recovery test_run23 test_recovery_scan test_r5_fulfillment test_run21_media
python tests/lab_r6_slice.py
python tests/lab_r6_video.py
python tests/lab_r6_devices.py
python tests/lab_r6_boundary.py
python tests/lab_r6_dense.py
python tests/lab_r6_interrupt.py
python tests/lab_r6_sparse.py
python tests/lab_r6_many.py
python tests/lab_r6_references.py
python tests/lab_r6_handoff.py
python tests/lab_r6_progress.py
python tests/lab_r5_recovery.py
python tests/lab_r5_drive_actions.py --live
python tests/lab_r5_drive_actions.py
python tests/lab_r5_recovery_races.py
python tests/lab_r5_sort_profiles.py
python tests/lab_r5_legacy.py
python tests/lab_r5_controls.py
```

### Run process

Planning and constraint review used the original register, user rules and source review. Reproducers preceded changes for count and size problems, broad PhotoRec ingestion and extending a Fast scan. Independent review, read-only range inspection, UI journeys, regression checkpoints, migration compatibility, paired timings and CI were used for this parent run. Earlier evidence stays linked to the earlier build.


Extend deleted-file recovery and disk imaging across C, D+ and Combined. Keep the existing workflows, saved searches and partial images usable through the update.

## Outcomes

**Find named files**  Fast searches filesystem records. Advanced also uses compatible carving and lost-volume tools. Manual lets you choose each engine and inspect its findings.

**Remove hidden limits**  Stream reports, saved data and previews. Replace cutoffs that reject valid jobs. Preserve real evidence, disk-space checks and source protection.

**Image a failing drive**  Add Unearth alongside Xel reader and GNU ddrescue. Continue old partials with their own engines and reuse verified progress after interruption.

**Keep the server working**  Run four jobs, disconnect the client and return to the same progress. Removing a different drive must leave the active job alone.

**Require real evidence**  Compare actual recovered bytes and names. Test both providers in Combined and every route in the installer before claiming coverage.

## Delivery order

The design keeps existing access rights. Large scans can use more temporary storage. Before implementation, disclose workflow or permission changes and identify any new dependencies or schema changes under the project rules.

**01 to 05   |   Foundations**  Start with R5 fixtures, receipts and the broker contract. Extend the fork only where the pinned binary lacks a required interface. Then connect both providers and the saved-image reader.

**06 to 15   |   Files and limits**  After source binding, qualify each filesystem and the streamed result store together. Finish the new reference matcher against independent manifests.

**16 to 20   |   Discovery**  Use the same reader and result store for signature scanning, range handling and lost volumes. Validate report provenance before publishing findings.

**21 to 25   |   Recovery page**  Wire each supported engine through to preview and verified export as it becomes available. Merge provenance and check legacy links, resume and saved lists.

**26 to 30   |   Imaging**  Begin once the broker and state migration are ready. Work independently of the carving catalog. Join the workflows for image-first recovery and old partials.

**31 to 35   |   Performance**  Record baseline timings first. Measure each changed route as it lands. Compare complete workflows once discovery, imaging and export are connected.

**36 to 40   |   Release**  Collect evidence during implementation. Audit the integrated candidate once, fix findings, qualify the exact ZIP and deliver one decision for this run.

## Access and continuity | One recovery path for every source

The source stays read-only. The reader that already owns it supplies checked byte ranges to each engine. Saved images, live drives and older links must reach the same controls.

### R6-01 | Inventory the two builds

**Qualification pending.** The R5 inputs are Xel 1b01115 and Unearth eaf4ab7. This candidate uses Xel ff51e9b and Unearth 5f15ca2. Old count and detector failures were reproduced, but the paired R5 baseline does not cover every file family.

Record the Xel and Unearth commits, package digests, engines, supported types and effective limits. Reproduce the old cutoffs before changing them. Add this register to the existing R5 requirements.

- [ ] Keep a failing fixture for each limit. Compare exact inputs, counts and output bytes on the baseline and the candidate. A missing baseline is recorded explicitly.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-02 | Extend the reader in both projects

**Passed in the stated lab scope.** The [four real commands](evidence/run23hr6/broker.txt) refused revoked access. At both 512 and 4,096 bytes the [socket contract](evidence/run23hr6/slice.txt) refused stale, oversized, empty, outside and overflowing ranges before a second source read. [Slice tests](evidence/run23hr6/geometry.txt) cover separate equal offsets. The installed sandbox and external broker traces cover different fixtures.

Add supervised reads for Unearth scan, lost-volume search and imaging alongside undelete. Carry source identity, length, sector size and slice offsets. Keep each worker inside its existing confinement.

- [x] Trace real reads for each command. Reject a stale handle, offset overflow, out-of-range request or revoked permission. Never give a parser a host device path.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-03 | Recover directly from USB

**Passed in the stated lab scope.** [80 direct checks](evidence/run23hr6/direct.txt) covered generated C, D+ and both Combined routes. The [removal test](evidence/run23hr6/detach.txt) kept the first reader active, refused replacement media and recovered both files when the original returned. [60 saved-image checks](evidence/run23hr6/saved.txt) cover the corresponding filesystems. No physical hotplug claim.

Expose the same supported methods for live C and D+ sources and registered images. In Combined, bind each job to its own provider and physical drive. Keep Image first, then recover available.

- [x] Recover a known deleted file without creating a disk image. Remove a different drive, then the active drive. Only the affected source may pause. Detect replacement media on the same port.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-04 | Unify the old and new interfaces

**Qualification pending.** The managed legacy link now carries explicit references and inspection choices into Recovery through one-use tab storage. Back, defaults, refresh and no accidental job passed in three modes with advertised availability simulated. Old reports and the fallback for unavailable tab storage retain the old service. Full saved-report migration is open.

Route the legacy ext4 action, image library, Connected drives and existing bookmarks into the current recovery service. Preserve explicit engine and volume choices. Keep Explorer for normal files.

- [ ] Exercise each link, Back, refresh and a saved legacy search. A FAT or NTFS request must reach the right volume without being reinterpreted as ext4. No duplicate job starts.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-05 | Keep old data usable

**Passed in the stated lab scope.** [R5 state and rollback](evidence/run23hr6/state.txt), [two updates and a reinstall](evidence/run23hr6/menu.txt) and [twelve actual R5 interruption points](evidence/run23hr6/upgrade-image.txt) passed. The old PhotoRec failure and map in the menu test are seeded. The menu uses the real storage routines with simulated NAS operations. Physical installation remains outside this result.

Version any new job and report records. Preserve old image registrations, partials, map files, settings, saved lists, filters, exports and receipts. Keep a reversible migration record and an intact pre-update copy.

- [x] Upgrade a populated R5 installation twice and exercise rollback on a clone. Verify hashes, saved IDs, history and existing resume positions, including a failed PhotoRec session.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**Start here**  Reproduce failures on R5 first. Work in the existing Xel and Unearth projects. If the broker needs a fork change, test and pin the new revision before the installer consumes it.

## Filesystem recovery | Preserve names when evidence survives

Use real deleted records in every filesystem test. A filename can survive even if the contents have changed. Record those two findings separately.

### R6-06 | Prove the six existing paths

**Qualification pending.** [Nested FAT12, FAT16 and FAT32](evidence/run23hr6/fat-workspaces.txt) and [external targets](evidence/run23hr6/independent.txt) include an NTFS alternate stream and exFAT. Both [direct](evidence/run23hr6/direct.txt) and [saved](evidence/run23hr6/saved.txt) searches ran across all six. Deleted parents, extensionless files and live controls were not present in every fixture. Three fragmented FAT targets differed.

Exercise FAT12, FAT16, FAT32, exFAT, NTFS and ext4 through the packaged Unearth binary. Keep The Sleuth Kit available independently. Record raw labels and independently verified volume geometry.

- [ ] For each filesystem, use deleted nested folders, a known file, an extensionless file and a live control. Verify expected bytes or the expected evidence-only record. A simulated engine cannot close a row.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-07 | Add ext2 and ext3

**Passed in the stated lab scope.** [Real ext2 and ext3 searches](evidence/run23hr6/ext-workspaces.txt) returned the expected payloads. The [no-journal control](evidence/run23hr6/nojournal.txt) rejected ambiguous and out-of-bounds slices. Fast exposed uncertainty without publication. Explicit ext4 inspection recovered both known fixture payloads on all seven source routes. Raw metadata remains uncertain.

Identify ext2, ext3 and ext4 by on-disk features before mapping Unearth’s shared ext label. Handle surviving records, journals where applicable, overwritten blocks and missing data explicitly.

- [x] Run separate real ext2 and ext3 fixtures and an ext4 control. Reject ambiguous geometry. Prove an unavailable journal never creates an invented name or an empty success.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-08 | Add HFS+ recovery

**Qualification pending.** [Synthetic catalogs](evidence/run23hr6/hfs.txt) and [full generated volumes](evidence/run23hr6/hfs-volume.txt) passed. TSK classified HFS+ and HFSX. The workspace recovered Unicode folders and case-distinct names. Resource forks and case-insensitive destinations remain open.

Add HFS+ recognition and verified slicing. Support catalog records, parent IDs, Unicode, fragmented extents and separate handling of resource forks. Identify HFSX and case sensitivity where supported.

- [ ] Recover known data and folder names from HFS+ and test a case-sensitive example. Preserve distinct names safely on a case-insensitive destination. Account for any unavailable fork.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-09 | Search every eligible volume

**Passed in the stated lab scope.** [Six saved-image checks](evidence/run23hr6/geometry.txt) recovered two files at identical volume-relative offsets, returned both absolute sectors and reported the unreadable third volume. Each configuration used both logical sector sizes. The image reader is independent of USB attachment.

Handle whole disks, partition images and multiple supported filesystems together. Use verified logical sectors, including 512-byte and 4 KiB cases. Translate relative evidence to absolute byte positions once.

- [x] Place different files at equal relative offsets on two volumes. Recover both, report an unreadable third volume and reopen each location in the sector viewer. Check 512e and 4Kn fixtures.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-10 | Explain what survived

**Qualification pending.** Generated names, uncertain paths and evidence-only records are labeled. Competing name references passed. Lost parents and reallocation across the full filesystem set remain open.

Keep original names and folder relationships when their records support them. Identify missing FAT characters, partial names, unknown parents, conflicting paths and evidence without readable bytes.

- [ ] Test one lost parent, an overwritten record and a file with a name from each engine. Keep the reliable path, expose alternative evidence and never claim an unknown path is the root.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**What counts as proof**  Use an independent manifest made before deletion. Compare path evidence, expected recoverability and output digests separately. Provide at least one known recoverable positive per claimed filesystem.

## Limits and data handling | Remove the hidden stopping points

Replace whole-report rejection with streamed validation and durable results. Batch sizes regulate memory and I/O. They must never determine how many valid files the user can discover.

### R6-11 | Stream Unearth reports

**Qualification pending.** [Report tests](evidence/run23hr6/unit.txt) exercise count boundaries, nested trees and oversized reports. [Tail replay](evidence/run23hr6/space.txt) kept 1,024 committed signature offsets. Named recovery still holds metadata through validation and lacks a per-row crash replay test.

Replace the 2 MiB whole-report read, 512-file stop and 1,024-row and tree stops. Stream records, verify paths and payloads, and commit complete batches with a durable cursor. Retain reasons for rejected entries.

- [ ] Use 511, 512 and 513 files, 1,023, 1,024 and 1,025 rows, plus a report above 2 MiB and a deep tree. Verify the last entry and every earlier one. Reject a malformed final row without losing committed work.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-12 | Drain PhotoRec output continuously

**Qualification pending.** [Bundled PhotoRec 7.2](evidence/run23hr6/photorec72.txt) recovered three and 2,051 exact PNGs and a long WAV. Late links were rejected. Ingestion reads batches after a child finishes. Mid-child drainage and a mid-batch kill across all paths remain open.

Remove cumulative staging node and inode stops. Rotate private batches only after files close. Separate report files from candidates. Retain path, file type and link checks. Track disk space, quota and user cancellation.

- [ ] Recover the original three-PNG case and a run above 2,048 entries. Include a large single file and a late unsafe entry. Interrupt mid-batch, resume, verify all valid items exactly once and keep the warning.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-13 | Recover files of any supported size

**Qualification pending.** [Both sides of the thresholds](evidence/run23hr6/edges.txt) and [4,294,971,393 dense bytes](evidence/run23hr6/over-4g.txt) passed, including last-byte reads and complete export hashes in all modes. See [49 MP pixel checks](evidence/run23hr6/pixels.txt) and [large JPEG](evidence/run23hr6/large-preview.txt). Native metadata, free space and decoder limits still apply. The image continuation test at 99 GiB does not prove a large offset in every recovery engine.

Audit engine options, helpers, database, HTTP, previews and exports for fixed size, count, timeout and extension cutoffs. Stream bytes and hashes. Use 64-bit positions and avoid whole-file memory copies.

- [ ] Test both sides of 16, 128 and 256 MiB, 1,025 MiB, a dense file over 4 GiB and high sparse offsets. Compare full exports and last-byte previews. A sparse case alone cannot prove sustained transfer.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-14 | Generalize ext4 reference matching

**Passed in the stated lab scope.** [Streamed comparisons](evidence/run23hr6/extended.txt) matched 131 references against a 513 MiB image, retained two Unicode alternatives and ignored wrong digests. Covers binary input above 64 KiB, an extensionless name, a split hit, duplicate bytes and one exact export. Legacy text search remains separate.

Keep the existing text method. Add a streamed manifest for any number of trusted path, size and digest references. Support Unicode, binary, extensionless, multiblock and large files on large volumes. Remove dependence on name tokens.

- [x] Test 17 or more references, a volume above 512 MiB and files above 64 KiB. Match known bytes by independent digest and length. Test a wrong digest, duplicated content and two plausible names. Keep ambiguity visible.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-15 | Preserve integrity on harder cases

**Qualification pending.** [Independent targets](evidence/run23hr6/independent.txt) showed three fragmented FAT outputs with different bytes. A warning now separates successful publication from original integrity. Overwritten, missing and reused block cases remain open across filesystems.

Use verified allocation maps, surviving extent chains and candidate ranges for reference comparisons. Support fragmented candidates when extents survive. Check bigalloc and dirty-volume handling on a private read-only view. Never replay a journal onto the source.

- [ ] Use overwritten, reused and missing blocks. If evidence cannot establish a unique path or coverage, show the limitation. An approximate match, a gap filled with zeros or an unsafe path cannot become a verified original.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**The distinction that matters**  The limit on small text references exists in both the adapter and the fork. Removing a field check alone would silently overpromise. A digest can confirm matching bytes without proving the original disk location.

## Signatures and missing volumes | Use the full recovery engines

The adapter must expose each installed engine’s actual capabilities. Verify the advertised format count against the exact built binary and keep the tests reproducible.

### R6-16 | Expose Unearth signature scanning

**Qualification pending.** [Registry](evidence/run23hr6/registry.tsv) has 188 declarations, 155 extension labels. Unearth reproduced 26 of [27 samples](evidence/run23hr6/format-comparison.txt) exactly. PDF extent differed. Other types remain unqualified.

Add the native scan command with structured results, source ranges, validation, categories, included types, nested-match choice and durable checkpoints. Expose all built-in families by default. Keep existing Xel signature search.

- [ ] Enumerate the pinned registry, reconcile aliases and compare discovered fixture types. Require a positive sample per claimed family and negative controls for damaged headers. Publish the exact tested count.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-17 | Open the PhotoRec catalog

**Passed in the stated lab scope.** [PhotoRec direct and indexed](evidence/run23hr6/format-comparison.txt) produced the same 24 distinct hashes, including 21 exact originals. A damaged JPEG header did not stop other types. [Reopening](evidence/run23hr6/reopen.txt) and exporting all candidates or just BMP, WAV and ZIP worked with scan invocation forbidden. This covers the requested representative classes. Individual formats outside this corpus remain unqualified.

Replace the JPEG, PNG and PDF command filter and the matching ingestion and fallback filters. Use the installed PhotoRec format list. Support all built-in families and user-selected subsets. Preserve file validation without executing content.

- [x] Compare Xel with the same standalone binary. Exercise images, documents, archives, video, audio and less common types. Prove results enter the list, reopen and export. Malformed files must not terminate unrelated work.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-18 | Keep files across read boundaries

**Passed in the stated lab scope.** [The AVI was refused](evidence/run23hr6/failed-video.txt) when its declared end exceeded a single search window. The [corrected search](evidence/run23hr6/video.txt) in all modes recovered a 147,473,762-byte video with a split RIFF header and a split PDF trailer exactly once after interruption. [PhotoRec 7.2](evidence/run23hr6/photorec72.txt) separately returned an exact 132 MiB WAV across two old boundaries. Low-space window fallback is still less complete.

Give engines a continuous seekable view, or persist enough parser state to continue a candidate across windows. Avoid fixed overlap as the only solution. Keep the engine that produced each finding visible.

- [x] Place headers, bodies and trailers across old 128 MiB boundaries. Include a long video, a split header and interrupted scan. Verify complete bytes, precise start position where known and no duplicate on replay.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-19 | Respect search scope

**Passed in the stated lab scope.** [Matching live and free PNGs](evidence/run23hr6/space.txt) returned both offsets under whole-source search and only the unallocated one under free-only search. A blank image was rejected. [Ten allocation maps](evidence/run23hr6/maps.txt) passed with nested hits enabled. These are shared broker and engine tests. The [mixed app tests](evidence/run23hr6/mixed.txt) cover all routes.

Make whole source and free space explicit. Use verified free ranges for each capable filesystem. Keep the existing FAT16 action. If an engine cannot honor the requested scope, explain why and retain other compatible methods.

- [x] Place matching signatures in live files and unused space. Prove a free-only scan stays within its verified ranges and never quietly widens to a whole-source search. Distinguish embedded and live files from deleted ones.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-20 | Find missing partitions with Unearth

**Qualification pending.** [Missing MBR and damaged GPT](evidence/run23hr6/missing.txt), [empty GPT entries, 160 MiB FAT16, false boot records and overlapping volumes](evidence/run23hr6/tables.txt) tested. Sources stayed unchanged. Two aligned overlapping candidates were rejected. A second start at 1.5 MiB falls outside the 1 MiB probe grid and went unnoticed. A reported candidate does not rule out an unseen overlap.

Add read-only lost-volume discovery alongside the existing FAT16 method. Inspect unclaimed space and damaged layouts even when another volume survives. Verify sector alignment, bounds, geometry and overlaps before searching a found volume.

- [ ] Use missing MBR and GPT entries, a large lost volume, a false boot record and overlapping candidates. Open a validated volume in Recovery, export known files and prove the on-disk partition table is unchanged.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**No inflated format claims**  Unearth advertises more than 150 formats. Record registered signatures, distinct families and successfully recovered examples separately. A type listed in help or an item found by another engine is insufficient proof.

## Recovery workspace | One page from scan to export

Keep source, method, progress, results, previews and destination together. Use clear button labels and explain side effects before actions that change a job or the displayed results.

### R6-21 | Fast recovery

**Passed in the stated lab scope.** [Seven folder handoffs](evidence/run23hr6/transition.txt) traced one metadata search, no full carve during Fast, the same selection in Advanced and two exact exports. Optional native engines were offline for this trace. The [separate native matrix](R6_AUDIT.md) checks enabled engines.

Read deleted filesystem records first. Show original paths as soon as possible. Let the user switch to Advanced and reuse compatible completed evidence. Avoid a full signature pass during Fast.

- [x] From a drive and an image, recover a chosen folder by name. Trace the actual calls to prove no full carve ran. Start Advanced and retain the selection and valid prior findings.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-22 | Advanced recovery

**Passed in the stated lab scope.** [Seven mixed source tests](evidence/run23hr6/mixed.txt) traced FAT12 and ext2 commands, forced the second free-space search to fail, repeated only that search and recovered four original files once on request. [Advanced](evidence/run23hr6/advanced.txt) exported all 42 selected candidates including all 27 original hashes. The raw fixture reported absent TestDisk layout. See [generated channels](evidence/run23hr6/advanced-direct.txt) and [registered images](evidence/run23hr6/advanced-saved.txt).

Automatically plan compatible work per volume across The Sleuth Kit, Unearth, PhotoRec, Xel and the existing partition tools. Show scheduled, running, completed, unavailable, incomplete and failed methods with reasons.

- [x] Compare expected and executed methods on a mixed image. Force one failure, keep valid results, resume only unfinished work and distinguish scan completion from export completion.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-23 | Manual recovery

**Passed in the stated lab scope.** [27 manual button searches and three incompatible inputs](evidence/run23hr6/methods.txt) exercised all nine methods in Chromium on generated images in each mode. Each compatible action sent one matching request. A known file previewed and exported exactly. An unreadable volume displayed its reason and launched no substitute. The harness uses a separate CLI launcher and the export API.

Expose individual record readers, Unearth signature and lost-volume scans, PhotoRec, native signatures and existing FAT16 tools. Explain search scope, expected names and time. Keep sector inspection and references accessible.

- [x] Run every visible method from the page. Verify its backend invocation, evidence and output. For incompatible sources show the reason. No control may jump to another workspace, silently substitute an engine or do nothing.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-24 | Make results understandable

**Qualification pending.** Counts, images, generated names and competing paths have targeted checks. Two generated-name collisions were reproduced and repaired. Every late method promotion and selection combination is still unproven.

Group exact duplicates by verified content while preserving every genuine path, volume, offset and engine. Promote stronger name evidence without losing selections. Restore folder view, six category counts, previews, filters and progress by stage.

- [ ] Add a named result after a carved hit and include two different paths with equal content. Check category totals, selection, output folders and provenance. Show percentage only when a reliable denominator exists.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-25 | Save, clear and recover

**Passed in the stated lab scope.** Saved-image reopen and selection, browser cancel and confirmation, [simulated full storage](evidence/run23hr6/extra-controls.txt) and [loss of the destination grant](evidence/run23hr6/retries.txt) passed. The seven retry cases checked one successful file before loss, one after retry, two preserved collisions and a new folder. Permanent result lists require a saved image.

Keep image-linked lists, recent scans, filters and selections through restart. Clear selection only unticks files. Clear search results asks first and clears only this view. Browse destinations, create folders and export in place.

- [x] Cancel then confirm clear. Reopen saved results without rescanning. Export with a blank folder and a new folder. Test permission loss, insufficient space, collisions and retry. Compare every output with its independent manifest.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**Preview is separate from discovery**  Decode supported pictures or show a useful error. Keep Hex view optional, page long text and allow cancellation. Test a valid large JPEG, a 49 MP PNG, RAW, a video, a corrupted file and an unsupported type. Preview failure must never block export.

## Disk imaging | Add Unearth without losing old work

Keep Xel reader and GNU ddrescue. Offer Unearth as a third, clearly explained imaging engine. Preserve existing job choices and defaults, including the engine attached to each partial image.

### R6-26 | Connect the imaging engine

**Passed in the stated lab scope.** [Twelve Chromium journeys](evidence/run23hr6/extra-controls.txt) selected each real engine on four generated provider routes. Each registered image matched the source, opened the expected folder and supplied a byte-exact recovery. Engine confinement is checked separately.

Use the existing drive owner to give Unearth read-only access. Connect the engine to a tightly scoped destination writer with its own map and receipts. Support C, D+ and both providers in Combined. Keep raw disk.img output usable in the library.

- [x] Select each engine in the UI and trace the actual process. Create an image, register it, browse a known folder and recover a deleted item. Verify all readable bytes and unchanged source hashes.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-27 | Handle damaged media

**Passed in the stated lab scope.** [Twelve browser jobs](evidence/run23hr6/damage.txt) combined a delayed read, transient loss and a permanent failure. All engines on the four generated routes retained the remaining data, marked precisely one 512-byte range as missing and showed Partial. [Separate source loss and restart](evidence/run23hr6/restart.txt) and [4096-byte faults](evidence/run23hr6/broker.txt) exercised the shared adapters.

Use the fork’s damaged-drive passes, record unreadable ranges, report retries and preserve successful regions. Avoid competing full scans on suspected failing media. Keep direct access and image-first recovery choices.

- [x] Inject read errors, a slow region and a disconnect. Check exact good and missing ranges against the fault map. A hole, filler or skipped range must never be reported as a successful read.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-28 | Resume from durable evidence

**Passed in the stated lab scope.** [Nine interrupted jobs](evidence/run23hr6/restart.txt) recovered the same inode and all 100 MiB across three engines at 1%, 40% and 99%. [Three more workers](evidence/run23hr6/flush.txt) terminated at entry to the final image fsync. No early publication, replacement rejected, complete readback verified. This is worker loss with the server running. Power failure or a torn ddrescue map are distinct cases.

Persist the engine, map version, source identity, geometry, destination identity, completed ranges and verification state. Flush data before committing progress. Recheck the last uncertain range after interruption.

- [x] Interrupt early, around 40% and near the end. Kill the worker during a checkpoint and restart. Prove completed regions remain intact, retries are accounted for and a different disk on the same port cannot append.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-29 | Respect existing partials

**Qualification pending.** [99 GiB sparse continuation](evidence/run23hr6/extended.txt) retained the inode and verified the suffix. [Twelve Xel jobs](evidence/run23hr6/upgrade-image.txt) and [three genuine ddrescue maps](evidence/run23hr6/ddmap.txt) crossed R5 to R6. The test rejected missing, inconsistent and changed inputs. R6-managed Unearth uses verified Xel receipts. Importing an unrelated stand-alone Unearth map remains open.

Keep each R5 partial with its original writer. Support existing Xel prefix checkpoints, ddrescue maps and native Unearth resume maps. Recover valid progress from corroborated records. Preserve an unmatched partial for inspection.

- [ ] Upgrade with a 99 GiB sparse partial and a smaller dense equivalent. Resume both without truncation. Test a stale map, missing receipt and changed output. Neither file length alone nor a matching filename authorizes continuation.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-30 | Show one truthful progress bar

**Passed in the stated lab scope.** [Eight reconnect displays](evidence/run23hr6/reattach.txt) showed a single bar at 39.7%. The [interruption tests](evidence/run23hr6/restart.txt) counted the prefix once and the [failure replay](evidence/run23hr6/mixed.txt) confirmed a finished search wrote nothing until export. The 931.5 GiB display was replayed, and real file operations used smaller fixtures.

Count unique durable image bytes across attempts. Show reused data, current speed, elapsed time, retries and missing ranges separately. Keep transfers, reports, image-first chaining and partial coverage visible.

- [x] For a 931.5 GiB job with 99.0 GiB reused and 270.6 GiB new, expect 369.6 GiB saved and 39.7%. Reconnect a client, retry a range and confirm it is counted once. Never show a completed recovery before export.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**Recovery after imaging**  Only expose verified available ranges. If an engine requires a complete image, explain missing coverage. Preserve partial scans and continue from the verified state when the missing data becomes available.

## Concurrency and performance | Measure throughput and isolation

The fastest useful configuration depends on the drive and workload. Use controlled tests to choose how much work to overlap. A busy CPU alone proves nothing about total recovery time.

### R6-31 | Own jobs on TrueNAS

**Passed in the stated lab scope.** The [client VM shutdown test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313707089/job/165106403097) passed all nine scenarios on ff51e9b. Generated drives, real browser and separate client VM. Active job identities survived reconnect, and the final receipts and bytes agreed with the fresh client. Powering off the server is a separate failure.

Persist job acceptance, request identity, phase progress, failures and per-file export receipts. Browser closure and preview cancellation must not cancel server work. Reattach to the same job after a lost response.

- [x] Power off a separate client VM during scanning, imaging and export. Reopen from a fresh session both during and after work. Check job IDs, actual bytes, final status and one export per selection.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-32 | Isolate each drive and provider

**Passed in the stated lab scope.** [Four active images, a fifth queued job, mixed jobs and unplug](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313707089/job/165106403097) passed. [Insertion after 1 MiB](evidence/run23hr6/insertion.txt) covered C, D+, Combined with like providers and Combined in both directions. The original finished exactly. The second stayed resumable. [Crash-peer recheck](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706561/job/165106401275) passed in the guest. The insertion timing uses generated providers.

Keep drive leases, release state, checkpoints and cancellation independent. Avoid global lock contention and unrelated remounts. Preserve per-worker confinement. Honor four configured transfer slots and the queue.

- [x] Run four images, then four mixed jobs and a queued fifth. Hotplug a second C drive while the first is imaging. Repeat on D+ and across Combined. Verify unaffected jobs keep advancing and the next eligible job starts once.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-33 | Use parallel work where it helps

**Passed in the stated lab scope.** [288 trials](evidence/run23hr6/scaling.txt) compared CPU allowances. [96 multi-drive trials](evidence/run23hr6/devices.txt) measured four simulated independent sources with one or four jobs and two seek models. [Engine overlap](evidence/run23hr6/overlap.txt) checked identical result hashes. Extra concurrency did not guarantee better throughput. See the [timing notes](R6_AUDIT.md).

Pipeline ordered reads, parsing, hashing, preview generation and verified writes. Share a read pass when the engines can use the same bytes. Compare sequential and overlapping methods per source. Keep per-drive ordering when required.

- [x] Compare one, two, four and the configured worker budget. Include a slow rotational model, a faster source and independent devices. Reject speed improvements that drop methods, results, bytes or verification.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-34 | Respect resource choices

**Passed in the stated lab scope.** [Four live budget changes](evidence/run23hr6/detach.txt) lowered CPU from 4 to 2, raised RAM from 4 to 5 GiB and lowered slots from 4 to 1 without stopping either reader. Both images finished after restoring the disconnected source. The persisted budget changed without a VM request. Host limits and topology were simulated. See [settings](evidence/run23hr6/settings.txt).

Keep app CPU, memory, priority, slots and shared speed in Performance. Retain the unlimited speed setting. Respect explicit allocations. Resizing the dedicated VM remains separate. Never change CPU topology during an app-only edit.

- [x] Change the budget during active jobs. Confirm unchanged VM geometry, fair progress and no lost checkpoints. Lowering slots lets running jobs finish. Standalone D+ must remain usable without a VM.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-35 | Compare against R5

**Qualification pending.** [Initial trials](evidence/run23hr6/paired-app.txt) and a [repeat](evidence/run23hr6/paired-app-repeat.txt) cover source bytes, app startup, first result, one folder, scan, preview, export, storage, cancellation and parent CPU and memory. [Paired verified writers](evidence/run23hr6/paired.txt) cover image, copy and recovery. See [timing notes](R6_AUDIT.md#timing-notes). Full VM startup across R5 and R6 is open.

Replay matched inputs and configurations on both builds. Include startup, folder open, first hit, preview, scan, image and export times, throughput, CPU, peak memory, storage, repeated reads and cancellation latency.

- [ ] Use paired repeats and record medians, spread and raw observations. Compare equal work separately from expanded coverage. Investigate reproducible slowdowns outside baseline variation. Preserve user overrides and document remaining costs.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**Performance decision**  Choose the fastest verified schedule for each measured workload. Avoid redundant seeks on a single disk. Keep independent drives concurrent. Publish virtual measurements as virtual results and make no physical-speed promise.

## Release and audit | Prove the installed workflows

Keep the 14 development rules and the reduced test plan. These checks cover one parent run. Each row remains pending until evidence exists for the actual route and build.

### R6-36 | Run real engine comparisons

**Qualification pending.** Independent CLI results, exact hashes, app previews, imports and exports are separated in [the audit](R6_AUDIT.md). Missing format families and extent differences remain open.

Use independent source manifests plus direct runs of the exact bundled tools. Record type, path, size, offset, expected coverage and checksum. Compare standalone, automatic and manual results. Keep unsuccessful examples.

- [ ] For every mismatch identify the responsible stage among source access, detection, parsing, ingestion, display or export. No simulated engine, test double or screenshot alone can close integration coverage.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-37 | Test every reachable control

**Qualification pending.** [Event counts](evidence/run23hr6/buttons.tsv) include 50 of 50 managed IDs and 66 of 94 older IDs in at least one mode. The [route inventory](evidence/run23hr6/bookmarks.tsv) does not prove every conditional action.

Generate an inventory of visible, conditional, keyboard, mobile, legacy and error-state controls. Include every source entry point and the seven current Settings sections. Check confirmation, cancellation and repeated clicks.

- [ ] For each action capture the intended route, request, durable result, evidence and return path. Check back navigation, delayed responses, focus and selection. A successful click without its intended effect fails.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-38 | Validate upgrade and recovery

**Qualification pending.** [Installer actions](evidence/run23hr6/menu.txt) preserved populated state, verified paths and receipts through two updates, option 6 and a failed service start. C used a real ext4 container, D+ and Combined used state directories. The NAS API, ownership and service health were simulated. The [method change lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706564/job/165106401222) uses a simulated NAS too. A full populated upgrade inside the installed guest remains unverified.

Test a new installation, option 3 Update and option 6 Clean reinstall and keep my data with existing private state. Include method changes, old saved lists, partials and export folders. Exercise D+ startup and rollback.

- [ ] Compare inventories and hashes before and after each operation. Restore from the tested rollback point if migration fails. A clean reinstall cannot recreate deleted private state. Verify settings and absence of unexpected cleanup.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-39 | Audit the final candidate

**Qualification pending.** The [cross-check](R6_AUDIT.md) retains failures and prior evidence. Outstanding required checks keep this run open.

Carry forward R5-01 through R5-32 with exact evidence or affected retests. Perform one independent open-ended review covering code, failures, permissions, engine usage, translations, missing UI actions and the actual installed package.

- [ ] Retain negative results, repair causes within this run, retest affected paths and record unresolved items. A failed or missing required check keeps the parent open. No automatic next run.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-40 | Deliver one setup ZIP

**Passed in the stated lab scope.** [One ZIP, both digests, exact revisions and qualification details](R6_AUDIT.md#package-record). Downloaded the package independently and compared 14 files in the C and D+ runtimes. Installed D+ emulation and C guest boots passed. Combined used a guest over a private link and simulated standard ports. The separate full reload workflow was skipped. The parent stays open for the outstanding product checks.

Pin the validated fork, update installer manifests, notices, README, guide, screenshots, controls, cumulative register and next-action record. Mark the Run 20 decision as historical. Build one offline TrueNAS ZIP for all modes.

- [x] Independently download, verify, reload and install the exact package on a clean runner. Repeat after any material correction. Publish hash, application and fork revisions, test evidence, operator instructions and an explicit limitations list.
- [x] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**Release decision**  Separate passed tasks, overall acceptance and physical evidence. Test disposable media only. No deployment to your NAS, changes to your VM, deletion of user data or new authentication steps are part of this design.

## Test plan and audit

Use generated media and isolated VMs. Follow one finding from disk to browser to exported file and try to disprove each claim. Check fresh and upgraded installs. Report physical-device performance separately as untested.

**Source coverage**  Each of the nine filesystems on a saved image and protected live USB in C and D+. In Combined, cover saved images and each live provider, plus both providers together. Include one mixed-volume disk.

**Filesystem set**  FAT12, FAT16, FAT32, exFAT, NTFS, ext2, ext3, ext4 and HFS+. Compare Fast, Advanced and explicit Unearth where applicable. Use the actual packaged engines and one independent truth manifest per fixture.

**Format coverage**  Run the complete family corpus against each exact binary and Xel adapter. Reuse shared proof only for identical binaries and code. Verify provider-specific reads, selection and export with representative types on every route.

**Fault coverage**  Wrong disk, sibling hotplug, ACL withdrawal, quota and space loss, fixture read errors, corrupt map, duplicate request and stale browser response. Verify exact release and no writes to the source or existing files.

**R5 continuity**  01 to 10 cover Explorer, controls and preview. 11 to 14 cover resources and VM settings. 15 to 25 cover recovery and UI. 26 to 29 cover speed and continuation. 30 to 32 cover detached clients and concurrency. Keep all original IDs.

**Evidence per result**  Record requirement, revision, tool version, package digest, mode, provider, source, fixture, expected result, actual result, hashes, log and limitation. Keep every failure and the linked correction.

**Decision rule**  PASS requires observed behavior. FAIL records a defect. PENDING means evidence is missing. BLOCKED names a prerequisite. Document every inapplicable path, such as a VM editor in D+. Never count a skip as a pass.

## Original R5 implementation map

Use the paths below as starting points. Check the actual release revisions before coding. Keep the 40 IDs in the cumulative register.

| Items | Primary integration points | Required outcome |
| --- | --- | --- |
| 01 to 05 | Xel c_authority.py, dplus_authority.py, native_reader.py, native_recovery.py, recovery_scan.py and recovery_workspace.py. Unearth src/main.rs and the source reader. | Preserve source identity, logical sector size, absolute byte ranges and per-job cancellation. Supervise every command. |
| 06 to 10 | Xel native_reader.py and unearth_recovery.py. Unearth src/recover.rs, ext and HFS+ readers. | Independently identify each volume. Validate filesystem-specific output and provenance. |
| 11 to 15 | Xel native_process.py, native_recovery.py, unearth_recovery.py, recovery_data.py and recovery_catalog.py. Unearth CLI and reference search. | Stream validated records into the paged catalog. Keep old inline data readable. Take a durable checkpoint only after all referenced chunks commit. |
| 16 to 20 | Xel recovery_scan.py, native_recovery.py and recovery_workspace.py. Unearth scan, info and lost-volume functions. | Replace fixed command, ingestion and cross-window filters together. Support safe file names, content validation, scope and exact method attribution. |
| 21 to 25 | Xel static/usb.html, recovery scripts, recovery_workspace.py and media_preview.py. | Trace each visible action to its backend result, catalog state and actual exported bytes. |
| 26 to 30 | Xel imaging.py, native acquisition paths and both authorities. Unearth image command, map and source reader. | Version engine-specific progress. Keep existing writer formats and resumable partials. |
| 31 to 35 | Xel job scheduler, provider leases, telemetry, Performance and transfer UI. | Measure independent drives and overlapping methods, including read amplification and CPU costs. |
| 36 to 40 | tests/lab_r5_packaged.py, tests/qualify_large_unearth.py, browser journeys, installer and offline verification. | Extend prior tests, run the exact shipped binaries and publish the coverage matrix. |

## Recording results

Use one row per distinct observation. Link shared evidence where the tested scope is identical. Never turn an empty cell into a pass.

`Requirement | Xel SHA | fork SHA | ZIP SHA-256 | mode | provider | source | filesystem | engine | fixture | expected | observed | status | evidence | limitation`

## Historical sources for the run design

The nine filesystems cover the requested table. Keep existing engines and recovery methods. Custom plug-ins, encrypted-volume unlocking, new virtual disk containers and unrelated filesystem families are outside this run.

[01   Project rules](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/AGENTS.md)  The 14 rules, R5 continuity and earlier run decisions.

[02   Verification protocol](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/docs/RUN_EXECUTION_PROTOCOL.md#private-server-acceptance-after-run-225)  Reduced checks, evidence reuse and clean package verification.

[03   R5 register](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/docs/R5_CHECKS.md)  Baseline for the 32 inherited software requirements.

[04   R5 corrections](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/docs/R5_RECOVERY_FIXES.md)  Earlier size fixes, simulated cases and remaining boundaries.

[05   Current dispatcher](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/xel_importer/recovery_workspace.py#L799-L889)  Advanced and Manual select eligible saved-image volumes.

[06   Legacy route](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/xel_importer/recovery_scan.py#L155-L160)  The older action still selects the ext4 backend.

[07   Unearth adapter](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/xel_importer/unearth_recovery.py#L80-L194)  Text references, report length, file count and tree checks.

[08   Native tools](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/xel_importer/native_recovery.py#L147-L276)  Allowed volumes, commands and PhotoRec candidate checks.

[09   Unearth capabilities](https://github.com/ManethonSega/Unearth/blob/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210/README.md#L107)  Signature catalog, platform scope and supported commands.

[10   Reference matching](https://github.com/ManethonSega/Unearth/blob/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210/README.md#L205-L235)  Single-block text rules and maximum volume size.

[11   Command routing](https://github.com/ManethonSega/Unearth/blob/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210/src/main.rs#L796-L1450)  Compare scan, undelete, broker reads and image entry points.

[12   Historical decision](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/docs/REPAIRED_UNEARTH_INTEGRATION.md)  Earlier integration scope and the history of the pinned fork.
