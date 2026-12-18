# Five development runs

[Project home](../README.md) · [Baseline specification](Xel_USB_Importer_Functional_Specification.md) · [Requirement checks](REQUIREMENTS.md) · [Hardware acceptance](ACCEPTANCE.md)

**Target** · Deliver a feature-complete candidate for operator testing in five development runs. A run groups work by outcome. The number of runs does not guarantee hardware compatibility or a release date. Record current implementation and outstanding hardware results in the requirements register.

[Run 1](#run-1) · [Run 2](#run-2) · [Run 3](#run-3) · [Run 4](#run-4) · [Run 5](#run-5)

## Decisions

The complete [Revision 1.1](Xel_USB_Importer_Functional_Specification.md) is the baseline. This plan applies the following later design decisions. Preserve the baseline text and record future changes separately.

| Topic | Working decision and consequence |
| :-- | :-- |
| Scope | Keep all 44 functions. Build around existing recovery engines. Custom work covers access policy, workflow, verification, progress and the local interface. Defer refinements before compromising any protection. |
| USB access | Prioritize C, reversing the earlier D+ first rollout. Qualify D+ independently. Ship no unrestricted Docker fallback. A failed D+ prototype stays visible as blocked work. |
| First user | Assume one operator. Keep installation administration separate. Requests for additional folders can be handled manually in TrueNAS. No enterprise approval system is needed. |
| Credentials | The VM uses a dedicated non-admin SMB identity limited to approved roots. The application also checks the operator's grants. This replaces per-user SMB sessions for the single-user deployment. Additional users require a new authorization review. |
| Session lifetime | Server workers own jobs independently of the browser. Store a required SMB credential in protected operating system secret storage, outside Git, SQLite, logs and reports. Recheck effective rights on start, reconnect and resume. If unavailable, pause for intervention. |
| Local HTTPS | Choose a stable local hostname, issue a matching certificate from a private certificate authority and document client trust, expiry and renewal. Keep the signing key off the importer. Never ask users to ignore browser warnings. |
| Source strategy | Default to ordinary import for healthy, replaceable material. Recommend imaging first for unique data, deletion recovery or suspect filesystems, regardless of device type. Stop on signs of mechanical failure. No automatic extra source pass. |
| Completed data | Remove job write privileges after completion. Protect finalized images, maps and manifests with storage permissions and an administrator-managed snapshot policy. Report protection only when confirmed. Keep independent backup status separate. |
| Standalone package | Operator receives a complete offline install artifact for the selected method, including the application/runtime, UI, GNU ddrescue, The Sleuth Kit, TestDisk, PhotoRec and all transitive libraries. Acquisition of dependencies occurs at developer build time only. No individual tool installation or runtime network access. Run 3 adds a build recipe; Run 5 requires a verified packaged product and runtime environment, not just source code. |
| Switching | Stop, checkpoint, release, back up, migrate, recheck, then activate one method. A live toggle could give two services control of the same source. |

## How to execute each run

1. Read the baseline sections, this plan, the [register](REQUIREMENTS.md) and the previous run's evidence. Inspect any repository instructions and working changes. Carry open defects forward.
2. Build the planned work in dependency order. A safety rule applies from the first operation it protects, even when its final acceptance belongs to a later run.
3. Exercise normal, interrupted and rejected actions with synthetic data. Use the actual packaged tools when available. Clearly separate simulated tests, Linux integration tests and tests on the final server.
4. Save a checkpoint commit with the code, automated tests, changed documentation and a concise run report. Record revision, tools, fixture, commands, results, unresolved risks and the next action. Use sanitized evidence only.
5. From the packaging infrastructure checkpoint onward, run the [standalone CI workflow](../.github/workflows/standalone.yml) for every change. Require actual native tool execution, full browser regression, packaged offline application checks and a clean-runner archive reload. Attach evidence to the exact commit; no green claim merely because the workflow is configured or a mock passed. Distinguish tool-level qualification from production worker/hardware integration.
6. Update requirement states from evidence. A missed check stays pending or blocked. Continue independent work when possible. A blocked safety check prevents affected live operations from being enabled.

## Run 1

### Foundation, identity and USB isolation

**Owns 9 requirements** · F01, F02, F03, F04, F07, F32, F33, F36, F43. [Checks](REQUIREMENTS.md#run-1)

**Start with** the baseline and a clean development environment. No physical drives or access to Xel's TrueNAS host are needed to start.

1. Establish the Python package, locked dependencies, FastAPI service, bundled browser assets and reproducible test command. Create a synthetic storage adapter that cannot open physical disks.
2. Define persistent records for users, roots, connections, media, grants, jobs, reservations, outputs, maps, file manifests and events. Add SQLite schema migrations and recovery of interrupted state. Keep live state on the application SSD.
3. Implement sign-in, session expiry, authenticated requests, local HTTPS setup and a first-run wizard. Browse the permitted folder tree, create subfolders and validate the actual share. Refuse missing destination mounts, path escapes and unrelated server locations.
4. Specify one USB adapter interface for discovery, authorization, read-only opening, reads, release and status. Bind requests to a connection ID and physical source. Reject user-supplied device paths. Separately enforce approved port, medium and destination.
5. **C first.** Prepare an offline Linux VM configuration with guest device events, disabled automounting, scoped SMB access and a dedicated controller. Document the physical port map, controller isolation and reset requirements. Use 4 vCPUs and 8 GiB guest RAM as a test configuration only.
6. **D+ feasibility within this run.** Separate the unprivileged custom app and local helper. Try one narrow read-only interface, including descriptor passing if appropriate. Test the actual ddrescue process with seeking and interruption. Closing a helper's copy of a descriptor does not revoke a worker's copy. Demonstrate worker shutdown and handle release. Reject any design requiring blanket disk access, unrestricted privileges, the Docker socket or unsupported host edits.
7. Save a capability result for each method and every unavailable function. Unverified access must leave live USB work disabled. A failed prototype cannot block safe development against the synthetic adapter.

**Checks before handing off** · Boot offline. Reject a simulated pool member, replaced device, escaped folder, missing share and unauthorized request. Restart with an unfinished job and confirm it stays interrupted. Separately record the result of each adapter prototype and every missing hardware check.

**Deliver** · Runnable foundation, setup wizard, schema, threat controls, adapter contract, fixtures and a feasibility report for each option. Run 2 consumes the validated connection and destination interfaces.

## Run 2

### Complete file import and reliable resumption

**Owns 13 requirements** · F05, F06, F08, F09, F10, F11, F12, F13, F25, F26, F34, F35, F37. [Checks](REQUIREMENTS.md#run-2)

**Depends on** the Run 1 access checks, job persistence and scoped destinations. Start with one job but implement locks and reservations transactionally for Run 4.

1. Detect devices present at startup, insertion, removal and card replacement. Keep separate records for the reader, storage medium and current connection. Ask for approval before listing contents. Offer once, remembered approval when reliable, block and revoke.
2. Establish read-only protection before filesystem operations. Test NTFS, exFAT, FAT32 and ext4 independently. Prevent journal replay where supported. Refuse uncertain or dirty mounts. Offer raw imaging only when safe block access is established.
3. Display volumes and choose all accessible data by default. Allow selection of whole volumes, folders or files. Show the real target, conflicts, capacity estimate, quotas, outstanding reservations and minimum free space. Reject overlapping outputs.
4. Copy through bounded buffers with directory-relative traversal. Preserve hidden entries, empty folders, Unicode, case and supported timestamps. Never follow links out of the source. Keep exact path exceptions and metadata limitations outside the copied tree.
5. Stream a source hash while copying. Flush and close temporary output, read back independently, then publish without replacing an existing file. Persist a manifest and report every mismatch. Keep partial output separate.
6. On disconnect or share loss, stop the affected job. Recheck source identity, contents and destination rights before resuming. Verify previously completed files before skipping them. Release all source handles before allowing removal.

**Checks before handing off** · Import a multi-volume fixture with empty directories, Arabic and accented names, long paths, case collisions and links. Compare the inventory. Interrupt a large copy, swap in an identical model, revoke access, simulate a quota failure and inject a bad read-back. Verify that every exception is visible and previous data survives.

**Deliver** · A working import screen and copy engine, device registry, approval controls, progress events, resumable manifests and per-filesystem support results. Run 3 reuses the same source lock, policy and output handling.

## Run 3

### Disk images, image library and file recovery

**Owns 9 requirements** · F14, F15, F16, F17, F18, F19, F20, F21, F40. [Checks](REQUIREMENTS.md#run-3)

**Depends on** the Run 2 source protections, reserved storage, manifests and interruption logic.

1. Bind GNU ddrescue to an approved, unmounted whole drive and a new regular image file. Persist one durable map per job with source identity, size, sector geometry, tool version and output identity. Reject unrelated maps and raw output devices.
2. Acquire readable areas first. Bound retries, expose unreadable ranges and support a deliberate stop. Use the map to distinguish unreadable bytes from genuine zeros. Reserve full logical capacity even when sparse files or compression are enabled.
3. Compute the saved image checksum, record coverage independently and protect the finished outputs. Offer a second source comparison only for healthy media with explicit approval. Never reread a fragile drive automatically.
4. Index local and existing authorized raw images. Use The Sleuth Kit to inspect supported partitions and extract files or subtrees without changing the image. Keep unrelated filesystems and missing tools visibly unsupported.
5. Add metadata recovery with The Sleuth Kit or validated read-only TestDisk operations. Exclude all repair and partition-write options. Use PhotoRec for signature scans with selectable types and separate output. Explain missing names, duplicates and damaged files.
6. Chain acquisition, hashing, coverage review and recovery. Stop for review on incomplete coverage or insufficient space. After acquisition, later steps must work with the original disconnected. Keep image and recovery output separate.

**Checks before handing off** · Compare a known clean disk fixture with its image, exercise simulated read errors and restart from the correct map. Reject a mismatched map. Extract known files from a detached image, try both recovery methods, compare expected recoverable samples and confirm the image digest stays unchanged.

**Deliver** · Imaging and recovery workers, searchable image library, extraction interface, coverage report and tested engine compatibility list. Run 4 consumes per-engine progress and resume capabilities.

## Run 4

### Parallel jobs, performance controls and complete interface

**Owns 9 requirements** · F22, F23, F24, F27, F28, F29, F38, F39, F41. [Checks](REQUIREMENTS.md#run-4)

**Depends on** the copy and imaging workers emitting durable events, consistent job states and accurate resource needs.

1. Coordinate job slots, physical source locks, non-overlapping destinations and capacity reservations. Start with two independent jobs and one deep scan at most. Queue a second operation on the same physical drive, even on another partition.
2. Add start, reorder, safe pause, resume, cancel and retry. For engines without safe checkpoints, offer a fresh scan into a new directory. Make job actions repeat-safe. Preserve partial work after a restart.
3. Add local scheduling with explicit timezone and missed-start handling. Revalidate approvals, source identity, destination rights and remaining space at execution time. Hold ambiguous or changed jobs for review.
4. Expose aggregate CPU, RAM, concurrent-job, priority and optional rate controls. Begin with 2 CPU equivalents and 4 GiB total application memory. Validate all five profiles against actual limits. Use guest cgroups for C and supported container limits for D+. Defer unsafe changes and show effective values.
5. Complete the responsive Dashboard, Import, Imaging, Library, Recovery, History and Settings screens. Present queue reasons, stage, per-device and aggregate speeds, credible ETAs, remaining capacity and safe removal. Reconnect after browser closure.
6. Warn about earlier imports and exact duplicates. Retain every original path. Export plain summaries and CSV or JSON with coverage, checksums, errors and provenance. Restrict reports, remove secrets and avoid interpreting untrusted filenames as spreadsheet formulas.

**Checks before handing off** · Start two images, queue a third task, disconnect one drive and confirm independent progress. Measure actual limits under load. Close and reopen the browser. Change media before a scheduled job. Exercise every terminal state and verify that no mismatch, partial copy or cancelled operation appears successful.

**Deliver** · Integrated operator interface, job manager, performance controls, schedules, alerts and reports. Freeze feature changes for Run 5 except for defects found during integration.

## Run 5

### Integration, offline packaging and handoff

**Owns 4 requirements** · F30, F31, F42, F44. [Checks](REQUIREMENTS.md#run-5)  
**Retests** · All 44 requirements, both deployment paths and all seven original acceptance phases.

1. Verify retention across cancellation, failure, upgrades and automatic cleanup. Check read-only access to finalized evidence. Restore the application database, reports, image links and maps from a protected backup onto a clean test installation.
2. Package the C guest and D+ services separately with pinned dependencies, bundled web assets, recovery tools, licenses, checksums and installation documentation. If D+ lacks proof, ship its test results and disabled prototype separately. Never label that method ready.
3. Validate diagnostics, redaction and recovery from missing dependencies, expired credentials, absent storage and unsupported hardware. Test an offline clean install, reboot, upgrade and rollback. Ensure no attempt to fetch dependencies at runtime.
4. Rehearse a stopped migration in both directions on test systems. Block simultaneous ownership. Verify restored data, fresh port checks, authorization and map binding. Distinguish a simulated migration from a qualified one.
5. Run the entire regression suite. Record each result by build and access method, including real engine versions, negative tests and unresolved hardware dependencies. Fix regressions and repeat affected checks. Audit the repository and distribution for private data.
6. Prepare the versioned candidate, installation guide, quick start, troubleshooting, known limitations, rollback instructions and [operator acceptance checklist](ACCEPTANCE.md). Give Xel a single test package for the selected method only once its software checks pass.

**Exit decision** · A failed software requirement remains open. If C passes and D+ is blocked, label the build a C-only candidate and keep the full project open. If neither can safely run, distribute no live importer. No build is approved for original media until the applicable Lenovo tests pass.

**Deliver** · A release decision based on recorded results, with a precise list of what Xel can test. Operator hardware testing follows this run. Defects discovered then may require further fixes.

## How the original seven test phases fit

| Revision 1.1 phase | First exercised | Regression and final evidence |
| :-- | :-- | :-- |
| 1. USB and permissions | Runs 1 and 2 | Run 5, then H01 to H03 |
| 2. Import and verification | Run 2 | Run 5, then H04 |
| 3. Imaging and concurrency | Runs 3 and 4 | Run 5, then H05 and H06 |
| 4. Resource controls | Run 4 | Run 5, then H07 |
| 5. Storage failure and restart | Runs 2 and 4 | Run 5, then H08 |
| 6. Image browsing and recovery | Run 3 | Run 5, then H09 |
| 7. Offline release | Runs 1 and 5 | Run 5, then H10 to H12 |

The additional Revision 1.1 tests remain in force. See [the full baseline](Xel_USB_Importer_Functional_Specification.md#additional-acceptance-tests-for-revision-11) for their original wording.
