# Xel USB Importer | Run 23H-R6

2 January 2027 · Implementation and qualification in progress · No production deployment

## Evidence and decision

**Open.** Each entry below retains its original acceptance scenario. Missing proof keeps a requirement open. Generated USB providers are useful for workflow regressions. They do not prove physical drive behavior. C is the dedicated card, D+ uses standard USB, and Combined must exercise each independently. No dedicated VM controls apply to standalone D+.

[R5 register](R5_CHECKS.md) · [Screenshots](screenshots/run23hr6/README.md) · [93 focused cases](evidence/run23hr6/unit.txt) · [Browser results](evidence/run23hr6/browser.txt) · [Boundary and interruption tests](evidence/run23hr6/large-and-interrupted.txt) · [Registry](evidence/run23hr6/registry.tsv)

[Extra large-file, PhotoRec, reference and navigation checks](evidence/run23hr6/extended.txt) · [Progress replay](evidence/run23hr6/reattach.txt)

### Control and throughput audit

[Named controls](evidence/run23hr6/buttons.tsv) · [Browser events](evidence/run23hr6/actions.tsv) · [Settings tests](evidence/run23hr6/settings.txt) · [CPU allowance trials](evidence/run23hr6/scaling.txt)

The two HTML templates include hosted screens, older interfaces and conditional buttons. Zeros mean no recorded click in these tests. A click records an event only. Check the related journey for its assertions. The browser probes use disposable images and destinations. The matched writer comparison uses 32 MiB for each trial, six alternating R5 and R6 pairs per setting. The CPU allowance and optional read and write delays are simulated. Real file contents and final hashes must agree.

* The folder list was stale when returning to Settings after creating a folder in Explorer. Refreshing on entry and dropping older responses fixed the reproducer across three modes.
* The state replay checks folder shortcuts, cancel, creation, history removal and undo, restoring a library listing and a deliberate deletion of a generated image while a neighboring file survives. The mobile replay checks all seven sections at 390 pixels and keyboard navigation. These two tests use the folder repair. Earlier event traces use 8cf1a23.
* Reproduce a trace with `python tests/lab_r6_actions.py tests/lab_r6_state.py traces/state.tsv` after creating the traces folder. Generate the totals with `python tests/lab_r6_inventory.py traces results`. Set R5_BASELINE to the original managed_usb.py before running tests/lab_r6_scaling.py.

### Audit findings

* The [first offline build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53299683320) failed the three-PNG comparison. [The instrumented retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53301332021/job/165067627592) found one expected PNG and false Dovecot candidates. Its weak header collides with padding. The adapter now runs that detector separately and ignores pure zero padding. Earlier PhotoRec 7.1 tests did not expose this. [The isolated-detector build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53301982614/job/165069648385) recovered the three exact PNGs in two batches. Its subsequent imaging check failed. The Rust writer requires a nonblocking exclusive file lock. The imager now permits only this flock operation and the other tools retain their original syscall filters. A Linux process test exercised both filters. Full-catalog searches and private temporary copies may cost additional time and disk space.
* The review identified missing FAT12 deletion routing, ext/HFS type handling, unchecked lost slices, saved manual options, unconfirmed media error handling and masked image signatures. The revised adapter checks absolute offsets, report types, real output bytes, source identity before publication and detector-specific evidence. The review also found unclosed native resume and old interface paths. The detailed rows retain these.
* [Powered-off client](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53301331941/job/165067627096) succeeded on 71760f7. A [separate disposable crash-peer test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53301331966/job/165067627070) timed out after sending an acquisition request. The connection did not establish release. No bypass or shorter release check was introduced.
* The local harness first omitted the output directory variable for the controls script. After setting it, all three routes passed. The focused run has 91 passes and two local skips for the confined FFmpeg build. Browser-only controls, actual engine results, native fault injection and simulated providers are separate evidence classes.
* The original transfer implementation comes from 1b01115, managed_usb.py blob d1e892e7a5863d0245a2914661357d208b3780f1. Compare [paired timings](evidence/run23hr6/paired.txt) and [injected delays](evidence/run23hr6/delay.txt). Median paired throughput ratios were 1.0069 for images, 1.0053 for copies and 1.1059 for recovery writes. These are generated 48 MiB transfers on this machine. They do not time finding files, a full-drive scan or physical hardware. Parallel work can add read contention and synchronization overhead.
* [Repaired fork](https://github.com/ManethonSega/Unearth/tree/5f15ca28a38bddac2efa81af4ea7a3b293e5c605) uses the authorized search extent for supervised file lengths. Standalone defaults are preserved. Existing app state remains in place. No extra sign-in, device permission, static address, production qualification or approval step was added.

### Reproduce the local checks

Use a disposable checkout, the project test dependencies, the compiled reader on PATH, a test Chromium executable and PhotoRec. Set PYTHONPATH to the project root and tests. The browser scripts accept TEST_CHROMIUM, EXPLORER_GALLERY and RECOVERY_GALLERY. The density test needs more than 8.5 GiB of disposable free space. Nothing in this lab is an installation requirement.

```sh
python -m unittest -v test_r6_plan test_r6_paths test_r6_limits test_r6_photorec test_r5_batches test_r5_audit test_run20_recovery test_unearth_integration test_r5_recovery test_run23 test_recovery_scan test_r5_fulfillment test_run21_media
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

Agent Skills record for this run, using-agent-skills, context-engineering, planning-and-task-breakdown, source-driven-development, incremental-implementation, test-driven-development, code-review-and-quality, doubt-driven-development, security-and-hardening, git-workflow-and-versioning, documentation-and-adrs, ci-cd-and-automation, spec-driven-development, constraint-driven-development, code-simplification, debugging-and-error-recovery, api-and-interface-design, frontend-ui-engineering, browser-testing-with-devtools, performance-optimization, deprecation-and-migration, observability-and-instrumentation, shipping-and-launch.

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

**Qualification pending.** R5 Xel 1b01115 and pin eaf4ab7 recorded. Compare final package digests and complete family manifests before closing.

Record the Xel and Unearth commits, package digests, engines, supported types and effective limits. Reproduce the old cutoffs before changing them. Add this register to the existing R5 requirements.

- [ ] Keep a failing fixture for each limit. Compare exact inputs, counts and output bytes on the baseline and the candidate. A missing baseline is recorded explicitly.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-02 | Extend the reader in both projects

**Qualification pending.** New supervised commands and real Linux socket tests. Missing a full command-by-command revocation and sector trace on every provider.

Add supervised reads for Unearth scan, lost-volume search and imaging alongside undelete. Carry source identity, length, sector size and slice offsets. Keep each worker inside its existing confinement.

- [ ] Trace real reads for each command. Reject a stale handle, offset overflow, out-of-range request or revoked permission. Never give a parser a host device path.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-03 | Recover directly from USB

**Qualification pending.** Generated direct USB Fast and Advanced export passed on all four routes. Native live-engine coverage and physical hotplug are separate.

Expose the same supported methods for live C and D+ sources and registered images. In Combined, bind each job to its own provider and physical drive. Keep Image first, then recover available.

- [ ] Recover a known deleted file without creating a disk image. Remove a different drive, then the active drive. Only the affected source may pause. Detect replacement media on the same port.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-04 | Unify the old and new interfaces

**Qualification pending.** The managed legacy link now carries explicit references and inspection choices into Recovery through one-use tab storage. Back, defaults, refresh and no accidental job passed in three modes with advertised availability simulated. Old reports and the fallback for unavailable tab storage retain the old service. Full saved-report migration is open.

Route the legacy ext4 action, image library, Connected drives and existing bookmarks into the current recovery service. Preserve explicit engine and volume choices. Keep Explorer for normal files.

- [ ] Exercise each link, Back, refresh and a saved legacy search. A FAT or NTFS request must reach the right volume without being reinterpreted as ext4. No duplicate job starts.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-05 | Keep old data usable

**Qualification pending.** R5 pin and inline payloads remain readable. Results and settings tests passed on fixtures. Complete mixed-state option 6 preservation remains open.

Version any new job and report records. Preserve old image registrations, partials, map files, settings, saved lists, filters, exports and receipts. Keep a reversible migration record and an intact pre-update copy.

- [ ] Upgrade a populated R5 installation twice and exercise rollback on a clone. Verify hashes, saved IDs, history and existing resume positions, including a failed PhotoRec session.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**Start here**  Reproduce failures on R5 first. Work in the existing Xel and Unearth projects. If the broker needs a fork change, test and pin the new revision before the installer consumes it.

## Filesystem recovery | Preserve names when evidence survives

Use real deleted records in every filesystem test. A filename can survive even if the contents have changed. Record those two findings separately.

### R6-06 | Prove the six existing paths

**Qualification pending.** FAT12 deletion was checked with the real C reader. Packaged FAT16 returned the named file, large RAW and extensionless bytes. The entire nested corpus is outstanding.

Exercise FAT12, FAT16, FAT32, exFAT, NTFS and ext4 through the packaged Unearth binary. Keep The Sleuth Kit available independently. Record raw labels and independently verified volume geometry.

- [ ] For each filesystem, use deleted nested folders, a known file, an extensionless file and a live control. Verify expected bytes or the expected evidence-only record. A simulated engine cannot close a row.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-07 | Add ext2 and ext3

**Qualification pending.** Reader and volume routing accept ext2 and ext3. Real deletion, stale journal and external image coverage remain unqualified.

Identify ext2, ext3 and ext4 by on-disk features before mapping Unearth’s shared ext label. Handle surviving records, journals where applicable, overwritten blocks and missing data explicitly.

- [ ] Run separate real ext2 and ext3 fixtures and an ext4 control. Reject ambiguous geometry. Prove an unavailable journal never creates an invented name or an empty success.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-08 | Add HFS+ recovery

**Qualification pending.** HFS+ and HFSX detection added. Resource forks, case collisions and the Unicode fragmented fixture need independent verification and fixes.

Add HFS+ recognition and verified slicing. Support catalog records, parent IDs, Unicode, fragmented extents and separate handling of resource forks. Identify HFSX and case sensitivity where supported.

- [ ] Recover known data and folder names from HFS+ and test a case-sensitive example. Preserve distinct names safely on a case-insensitive destination. Account for any unavailable fork.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-09 | Search every eligible volume

**Qualification pending.** Multiple slices and absolute offsets are handled. Complete the equal-offset mixed-volume and 4Kn end-to-end comparisons.

Handle whole disks, partition images and multiple supported filesystems together. Use verified logical sectors, including 512-byte and 4 KiB cases. Translate relative evidence to absolute byte positions once.

- [ ] Place different files at equal relative offsets on two volumes. Recover both, report an unreadable third volume and reopen each location in the sector viewer. Check 512e and 4Kn fixtures.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-10 | Explain what survived

**Qualification pending.** UI labels uncertain paths, generated names and unreadable content. Verify competing names and surviving parent records with each real engine.

Keep original names and folder relationships when their records support them. Identify missing FAT characters, partial names, unknown parents, conflicting paths and evidence without readable bytes.

- [ ] Test one lost parent, an overwritten record and a file with a name from each engine. Keep the reliable path, expose alternative evidence and never claim an unknown path is the root.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**What counts as proof**  Use an independent manifest made before deletion. Compare path evidence, expected recoverability and output digests separately. Provide at least one known recoverable positive per claimed filesystem.

## Limits and data handling | Remove the hidden stopping points

Replace whole-report rejection with streamed validation and durable results. Batch sizes regulate memory and I/O. They must never determine how many valid files the user can discover.

### R6-11 | Stream Unearth reports

**Qualification pending.** Report decoder reads incrementally and passes large-report and tree fixtures. Named payloads remain staged until the entire tree passes. Durable per-batch resume after a bad final row is incomplete.

Replace the 2 MiB whole-report read, 512-file stop and 1,024-row and tree stops. Stream records, verify paths and payloads, and commit complete batches with a durable cursor. Retain reasons for rejected entries.

- [ ] Use 511, 512 and 513 files, 1,023, 1,024 and 1,025 rows, plus a report above 2 MiB and a deep tree. Verify the last entry and every earlier one. Reject a malformed final row without losing committed work.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-12 | Drain PhotoRec output continuously

**Qualification pending.** The real local PhotoRec binary recovered 2,051 generated PNG files. The adapter returned four batches of 512 plus three. All payloads matched their original bytes. A late symlink failed preflight. Rotation before native process exit and recovery from interruption in this phase are open.

Remove cumulative staging node and inode stops. Rotate private batches only after files close. Separate report files from candidates. Retain path, file type and link checks. Track disk space, quota and user cancellation.

- [ ] Recover the original three-PNG case and a run above 2,048 entries. Include a large single file and a late unsafe entry. Interrupt mid-batch, resume, verify all valid items exactly once and keep the warning.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-13 | Recover files of any supported size

**Qualification pending.** Dense 4,294,971,393-byte private staging and verified publication passed. High offsets and decoder error paths were tested separately. End-to-end large-media preview and engine memory coverage remain open.

Audit engine options, helpers, database, HTTP, previews and exports for fixed size, count, timeout and extension cutoffs. Stream bytes and hashes. Use 64-bit positions and avoid whole-file memory copies.

- [ ] Test both sides of 16, 128 and 256 MiB, 1,025 MiB, a dense file over 4 GiB and high sparse offsets. Compare full exports and last-byte previews. A sparse case alone cannot prove sustained transfer.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-14 | Generalize ext4 reference matching

**Qualification pending.** The 513 MiB reference replay found a missing hash when a file crossed a read window. Xel now streams the missing prefix through the authorized reader. All three modes matched three copies to two possible names out of 131 references and exported one exact file of 131,343 bytes. This uses discovered content. It does not reconstruct missing extents.

Keep the existing text method. Add a streamed manifest for any number of trusted path, size and digest references. Support Unicode, binary, extensionless, multiblock and large files on large volumes. Remove dependence on name tokens.

- [ ] Test 17 or more references, a volume above 512 MiB and files above 64 KiB. Match known bytes by independent digest and length. Test a wrong digest, duplicated content and two plausible names. Keep ambiguity visible.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-15 | Preserve integrity on harder cases

**Qualification pending.** Source proofs, bad ranges and pre-publication checks remain. Dirty metadata, bigalloc, reuse and fragmented allocation evidence require more fixtures.

Use verified allocation maps, surviving extent chains and candidate ranges for reference comparisons. Support fragmented candidates when extents survive. Check bigalloc and dirty-volume handling on a private read-only view. Never replay a journal onto the source.

- [ ] Use overwritten, reused and missing blocks. If evidence cannot establish a unique path or coverage, show the limitation. An approximate match, a gap filled with zeros or an unsafe path cannot become a verified original.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**The distinction that matters**  The limit on small text references exists in both the adapter and the fork. Removing a field check alone would silently overpromise. A digest can confirm matching bytes without proving the original disk location.

## Signatures and missing volumes | Use the full recovery engines

The adapter must expose each installed engine’s actual capabilities. Verify the advertised format count against the exact built binary and keep the tests reproducible.

### R6-16 | Expose Unearth signature scanning

**Qualification pending.** Registry contains 188 declarations and 155 extension labels. Offset bounds and second-read hashes have negative tests. No positive-per-family or native scan cursor claim.

Add the native scan command with structured results, source ranges, validation, categories, included types, nested-match choice and durable checkpoints. Expose all built-in families by default. Keep existing Xel signature search.

- [ ] Enumerate the pinned registry, reconcile aliases and compare discovered fixture types. Require a positive sample per claimed family and negative controls for damaged headers. Publish the exact tested count.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-17 | Open the PhotoRec catalog

**Qualification pending.** PhotoRec 7.1 matched direct BMP, WAV and ZIP bytes. Isolated weak mail detection after a bundled mismatch. Extension selection filters incoming results. Direct equivalence across all packaged families remains open.

Replace the JPEG, PNG and PDF command filter and the matching ingestion and fallback filters. Use the installed PhotoRec format list. Support all built-in families and user-selected subsets. Preserve file validation without executing content.

- [ ] Compare Xel with the same standalone binary. Exercise images, documents, archives, video, audio and less common types. Prove results enter the list, reopen and export. Malformed files must not terminate unrelated work.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-18 | Keep files across read boundaries

**Qualification pending.** PhotoRec 7.1 recovered the exact 132 MiB WAV across two old boundaries. Full seekable staging requires space. Split video and native interrupted replay are outstanding.

Give engines a continuous seekable view, or persist enough parser state to continue a candidate across windows. Avoid fixed overlap as the only solution. Keep the engine that produced each finding visible.

- [ ] Place headers, bodies and trailers across old 128 MiB boundaries. Include a long video, a split header and interrupted scan. Verify complete bytes, precise start position where known and no duplicate on replay.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-19 | Respect search scope

**Qualification pending.** Supervised free-only command rejects missing allocation data. FAT16 has independent masking tests. More allocation-map and 4Kn controls remain.

Make whole source and free space explicit. Use verified free ranges for each capable filesystem. Keep the existing FAT16 action. If an engine cannot honor the requested scope, explain why and retain other compatible methods.

- [ ] Place matching signatures in live files and unused space. Prove a free-only scan stays within its verified ranges and never quietly widens to a whole-source search. Distinguish embedded and live files from deleted ones.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-20 | Find missing partitions with Unearth

**Qualification pending.** Lost-volume reports are checked against geometry, siblings and TSK. Need end-to-end missing GPT, damaged MBR and overlapping-volume export evidence.

Add read-only lost-volume discovery alongside the existing FAT16 method. Inspect unclaimed space and damaged layouts even when another volume survives. Verify sector alignment, bounds, geometry and overlaps before searching a found volume.

- [ ] Use missing MBR and GPT entries, a large lost volume, a false boot record and overlapping candidates. Open a validated volume in Recovery, export known files and prove the on-disk partition table is unchanged.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**No inflated format claims**  Unearth advertises more than 150 formats. Record registered signatures, distinct families and successfully recovered examples separately. A type listed in help or an item found by another engine is insufficient proof.

## Recovery workspace | One page from scan to export

Keep source, method, progress, results, previews and destination together. Use clear button labels and explain side effects before actions that change a job or the displayed results.

### R6-21 | Fast recovery

**Qualification pending.** Fast record reuse and retained selection passed on a generated saved image in three configurations. Direct route preview and byte export passed. Repeat with deleted nested folders on both providers.

Read deleted filesystem records first. Show original paths as soon as possible. Let the user switch to Advanced and reuse compatible completed evidence. Avoid a full signature pass during Fast.

- [ ] From a drive and an image, recover a chosen folder by name. Trace the actual calls to prove no full carve ran. Start Advanced and retain the selection and valid prior findings.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-22 | Advanced recovery

**Qualification pending.** Advanced also schedules the Unearth free-space scan on each eligible volume. Planner tests force one missing map, retain other completed scopes and mark the search incomplete. Check mixed actual volumes and restart with a worker interruption.

Automatically plan compatible work per volume across The Sleuth Kit, Unearth, PhotoRec, Xel and the existing partition tools. Show scheduled, running, completed, unavailable, incomplete and failed methods with reasons.

- [ ] Compare expected and executed methods on a mixed image. Force one failure, keep valid results, resume only unfinished work and distinguish scan completion from export completion.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-23 | Manual recovery

**Qualification pending.** Manual controls cover records, carving, free space and lost volumes. Additional tests must trace each visible method through a packaged backend and verify output.

Expose individual record readers, Unearth signature and lost-volume scans, PhotoRec, native signatures and existing FAT16 tools. Explain search scope, expected names and time. Keep sector inspection and references accessible.

- [ ] Run every visible method from the page. Verify its backend invocation, evidence and output. For incompatible sources show the reason. No control may jump to another workspace, silently substitute an engine or do nothing.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-24 | Make results understandable

**Qualification pending.** Six category counts, percentage, generated names, filters and picture previews were exercised. Audit promotion of a late original name across all stored selections.

Group exact duplicates by verified content while preserving every genuine path, volume, offset and engine. Promote stronger name evidence without losing selections. Restore folder view, six category counts, previews, filters and progress by stage.

- [ ] Add a named result after a carved hit and include two different paths with equal content. Check category totals, selection, output folders and provenance. Show percentage only when a reliable denominator exists.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-25 | Save, clear and recover

**Qualification pending.** Save, clear, cancel, current destination, restart, original-file protection and repeat export have generated workflow evidence. Repeat across a package upgrade with named results.

Keep image-linked lists, recent scans, filters and selections through restart. Clear selection only unticks files. Clear search results asks first and clears only this view. Browse destinations, create folders and export in place.

- [ ] Cancel then confirm clear. Reopen saved results without rescanning. Export with a blank folder and a new folder. Test permission loss, insufficient space, collisions and retry. Compare every output with its independent manifest.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**Preview is separate from discovery**  Decode supported pictures or show a useful error. Keep Hex view optional, page long text and allow cancellation. Test a valid large JPEG, a 49 MP PNG, RAW, a video, a corrupted file and an unsupported type. Preview failure must never block export.

## Disk imaging | Add Unearth without losing old work

Keep Xel reader and GNU ddrescue. Offer Unearth as a third, clearly explained imaging engine. Preserve existing job choices and defaults, including the engine attached to each partial image.

### R6-26 | Connect the imaging engine

**Qualification pending.** Three engines are selectable. Supervised imager and checked segment handoff implemented. Test per-engine defaults, chained recovery and both live Combined providers.

Use the existing drive owner to give Unearth read-only access. Connect the engine to a tightly scoped destination writer with its own map and receipts. Support C, D+ and both providers in Combined. Keep raw disk.img output usable in the library.

- [ ] Select each engine in the UI and trace the actual process. Create an image, register it, browse a known folder and recover a deleted item. Verify all readable bytes and unchanged source hashes.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-27 | Handle damaged media

**Qualification pending.** Injected 4 KiB sector fault in the actual fork and exercised the Xel disconnect distinction. Complete 512-byte and 4Kn retry matrices across providers.

Use the fork’s damaged-drive passes, record unreadable ranges, report retries and preserve successful regions. Avoid competing full scans on suspected failing media. Keep direct access and image-first recovery choices.

- [ ] Inject read errors, a slow region and a disconnect. Check exact good and missing ranges against the fault map. A hole, filler or skipped range must never be reported as a successful read.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-28 | Resume from durable evidence

**Qualification pending.** Separate writer processes killed at 1%, 40% and 99% retained their inodes and byte-identical verified output. Recovery uses a verified contiguous prefix. Unearth map-based continuation still needs work.

Persist the engine, map version, source identity, geometry, destination identity, completed ranges and verification state. Flush data before committing progress. Recheck the last uncertain range after interruption.

- [ ] Interrupt early, around 40% and near the end. Kill the worker during a checkpoint and restart. Prove completed regions remain intact, retries are accounted for and a different disk on the same port cannot append.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-29 | Respect existing partials

**Qualification pending.** The 99 GiB sparse Xel partial was checked end to end, extended by 3 MiB and read back with its inode intact. A wrong source and absent ddrescue map were refused. External Unearth maps, stale map reconciliation and full installer migration still need qualification.

Keep each R5 partial with its original writer. Support existing Xel prefix checkpoints, ddrescue maps and native Unearth resume maps. Recover valid progress from corroborated records. Preserve an unmatched partial for inspection.

- [ ] Upgrade with a 99 GiB sparse partial and a smaller dense equivalent. Resume both without truncation. Test a stale map, missing receipt and changed output. Neither file length alone nor a matching filename authorizes continuation.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-30 | Show one truthful progress bar

**Qualification pending.** One progress bar showed 369.6 GiB of 931.5 GiB and 39.7% across reloads at two viewport sizes on four provider routes. Responses were synthetic. The disk writer verified the 99 GiB prefix separately. A packaged replay with damaged ranges remains open.

Count unique durable image bytes across attempts. Show reused data, current speed, elapsed time, retries and missing ranges separately. Keep transfers, reports, image-first chaining and partial coverage visible.

- [ ] For a 931.5 GiB job with 99.0 GiB reused and 270.6 GiB new, expect 369.6 GiB saved and 39.7%. Reconnect a client, retry a range and confirm it is counted once. Never show a completed recovery before export.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**Recovery after imaging**  Only expose verified available ranges. If an engine requires a complete image, explain missing coverage. Preserve partial scans and continue from the verified state when the missing data becomes available.

## Concurrency and performance | Measure throughput and isolation

The fastest useful configuration depends on the drive and workload. Use controlled tests to choose how much work to overlap. A busy CPU alone proves nothing about total recovery time.

### R6-31 | Own jobs on TrueNAS

**Qualification pending.** Powered-off client VM test passed on 71760f7 for all three modes. Repeat on the release revision. A powered-off server is a different failure.

Persist job acceptance, request identity, phase progress, failures and per-file export receipts. Browser closure and preview cancellation must not cancel server work. Reattach to the same job after a lost response.

- [ ] Power off a separate client VM during scanning, imaging and export. Reopen from a fresh session both during and after work. Check job IDs, actual bytes, final status and one export per selection.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-32 | Isolate each drive and provider

**Qualification pending.** The disposable VM crash-peer test on 71760f7 timed out during acquisition. Prior successful runs do not close this. Recheck hotplug, replacement and the fifth queued job.

Keep drive leases, release state, checkpoints and cancellation independent. Avoid global lock contention and unrelated remounts. Preserve per-worker confinement. Honor four configured transfer slots and the queue.

- [ ] Run four images, then four mixed jobs and a queued fifth. Hotplug a second C drive while the first is imaging. Repeat on D+ and across Combined. Verify unaffected jobs keep advancing and the next eligible job starts once.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-33 | Use parallel work where it helps

**Qualification pending.** Existing ordered pipeline preserved. Separate per-job disk stages allow concurrent work. The complete worker scaling matrix for new engines is open.

Pipeline ordered reads, parsing, hashing, preview generation and verified writes. Share a read pass when the engines can use the same bytes. Compare sequential and overlapping methods per source. Keep per-drive ordering when required.

- [ ] Compare one, two, four and the configured worker budget. Include a slow rotational model, a faster source and independent devices. Reject speed improvements that drop methods, results, bytes or verification.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-34 | Respect resource choices

**Qualification pending.** Resource and Settings checks passed with simulated providers. Check active changes and dedicated VM topology against the final installation.

Keep app CPU, memory, priority, slots and shared speed in Performance. Retain the unlimited speed setting. Respect explicit allocations. Resizing the dedicated VM remains separate. Never change CPU topology during an app-only edit.

- [ ] Change the budget during active jobs. Confirm unchanged VM geometry, fair progress and no lost checkpoints. Lowering slots lets running jobs finish. Standalone D+ must remain usable without a VM.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-35 | Compare against R5

**Qualification pending.** Paired transfer and injected-latency logs retained. No claim about physical speed, startup, all preview timings or extra engine passes.

Replay matched inputs and configurations on both builds. Include startup, folder open, first hit, preview, scan, image and export times, throughput, CPU, peak memory, storage, repeated reads and cancellation latency.

- [ ] Use paired repeats and record medians, spread and raw observations. Compare equal work separately from expanded coverage. Investigate reproducible slowdowns outside baseline variation. Preserve user overrides and document remaining costs.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

**Performance decision**  Choose the fastest verified schedule for each measured workload. Avoid redundant seeks on a single disk. Keep independent drives concurrent. Publish virtual measurements as virtual results and make no physical-speed promise.

## Release and audit | Prove the installed workflows

Keep the 14 development rules and the reduced test plan. These checks cover one parent run. Each row remains pending until evidence exists for the actual route and build.

### R6-36 | Run real engine comparisons

**Qualification pending.** Real reader, PhotoRec and fork examples are separated from generated reports. No complete standalone versus packaged corpus for all methods yet.

Use independent source manifests plus direct runs of the exact bundled tools. Record type, path, size, offset, expected coverage and checksum. Compare standalone, automatic and manual results. Keep unsuccessful examples.

- [ ] For every mismatch identify the responsible stage among source access, detection, parsing, ingestion, display or export. No simulated engine, test double or screenshot alone can close integration coverage.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-37 | Test every reachable control

**Qualification pending.** Chromium workflows covered controls, older actions, delayed responses and four direct drive routes. A complete action-by-action keyboard, mobile and conditional inventory remains outstanding.

Generate an inventory of visible, conditional, keyboard, mobile, legacy and error-state controls. Include every source entry point and the seven current Settings sections. Check confirmation, cancellation and repeated clicks.

- [ ] For each action capture the intended route, request, durable result, evidence and return path. Check back navigation, delayed responses, focus and selection. A successful click without its intended effect fails.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-38 | Validate upgrade and recovery

**Qualification pending.** Simulated state conversions and rollback fixtures passed. Complete option 3 and 6 on actual packaged upgrades, hash inventories and rollback remain open.

Test a new installation, option 3 Update and option 6 Clean reinstall and keep my data with existing private state. Include method changes, old saved lists, partials and export folders. Exercise D+ startup and rollback.

- [ ] Compare inventories and hashes before and after each operation. Restore from the tested rollback point if migration fails. A clean reinstall cannot recreate deleted private state. Verify settings and absence of unexpected cleanup.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-39 | Audit the final candidate

**Qualification pending.** Independent review found coverage gaps, sector handling and stale result risks. This register retains unresolved findings. R5 evidence remains tied to its original revision.

Carry forward R5-01 through R5-32 with exact evidence or affected retests. Perform one independent open-ended review covering code, failures, permissions, engine usage, translations, missing UI actions and the actual installed package.

- [ ] Retain negative results, repair causes within this run, retest affected paths and record unresolved items. A failed or missing required check keeps the parent open. No automatic next run.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

### R6-40 | Deliver one setup ZIP

**Qualification pending.** R6 package metadata, guide, updated screenshots and README prepared. Release requires the exact package verification and an explicit account of remaining gaps.

Pin the validated fork, update installer manifests, notices, README, guide, screenshots, controls, cumulative register and next-action record. Mark the Run 20 decision as historical. Build one offline TrueNAS ZIP for all modes.

- [ ] Independently download, verify, reload and install the exact package on a clean runner. Repeat after any material correction. Publish hash, application and fork revisions, test evidence, operator instructions and an explicit limitations list.
- [ ] Record C, D+, Combined card and Combined standard USB outcomes, evidence and any justified exclusions.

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

## Implementation map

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

## Source notes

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
