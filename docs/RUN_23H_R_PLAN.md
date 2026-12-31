# Run 23H-R | Approved repair scope

31 December 2026. [Results by method](RUN_23H_R.md) · [Previous product requirements](RUN_23H.md)

## 1. Installer entry

Offer **Clean reinstall and keep my data** when the old installation records are present, including when the app or C virtual machine has gone. List the missing components and retained storage. Explain what will be rebuilt and require no manual cleanup or separate resume mode.

## 2. Clean reinstall and recovery contract

1. **Look first.** Compare live TrueNAS objects with Xel's saved installation records. Inspect app, C VM and card assignment, D+ helper, controller, startup entry, storage, account, shares and job state. Use stable IDs and exact locations. A matching name alone does not establish ownership. Treat old records as evidence, never as the sole proof of a working installation.
2. **Preserve what exists.** Keep original drives, pools, datasets, user shares, imports, raw images, damage maps, partial files, recovered files, reports, labels, tags, saved searches, schedules, bookmarks, settings and job checkpoints. Record the original locations, sizes and available checksums. Do not format, rename, delete, overwrite or silently move user files. Do not create a replacement empty folder over a missing mount.
3. **Protect the rollback path.** Allow running jobs to finish or checkpoint them, then release device handles. Back up the private database consistently, including pending database changes, plus configuration and ownership records. Retain the former software and private state until the replacement works. Check space for the staged software and backup, without duplicating terabytes of imports. A local configuration copy cannot restore data already deleted.
4. **Rebuild in isolation.** For C, recreate a missing managed VM, private link, guest services and dedicated card connection. Preserve or recover the old virtual state disk through a separate working copy. For D+, rebuild the custom app, USB helper and startup integration without a VM. Preserve a deliberate D+ off setting. When renewing, release the old device owner before starting the new one. Do not run two writers against the same database.
5. **Reconnect storage.** Reuse confirmed datasets and permissions. If an Xel-owned share was deleted but its folder survived, show the original folder, account and intended access before restoring it. Never recreate an unrelated share or grant wider access. If the underlying folder is missing, keep its catalog entries and offer another permitted destination. Allow browsing wherever possible.
6. **Check the result.** Open the dashboard and check the USB service independently, including the valid empty-port state. Check storage access, compare retained records and verify representative files and images against saved evidence. Preserve unknown coverage and incomplete jobs accurately. Adopt the replacement only when the relevant checks pass. An unavailable optional destination must remain visible and recoverable.
7. **Recover from interruption.** Record completed setup steps privately. On the next launch, reconcile the actual state and continue safely without asking the user to choose a resume mode. If replacement fails, undo only this attempt's changes. Restore a previously working installation where possible. If it was already missing, retain the recoverable state and explain the next action. Repeating setup must not duplicate VMs, shares, users, scripts or services.

**Removal contract.** Removing Xel should stop its own services, release assigned hardware, remove its own startup registration and remove the selected runtime while preserving user data. If someone deletes components directly in TrueNAS, an orphaned controller must stop attempting normal operations. Reconcile remnants on the next launch or approved maintenance action. Distinguish a missing component from a slow boot or API outage. Do not infer consent to delete data or permissions from a missing VM.

## 3. Cumulative register and acceptance criteria

These are repair IDs. Keep them separate from the original 44 product requirement IDs. See the delivery report for current results. Unless the row names a particular component, exercise the behavior separately under C and D+. Priority totals are 14 critical, 7 high, 1 medium and 1 optional.

| ID | Priority | Issue and required demonstration |
| --- | --- | --- |
| F01 | Optional | **Hybrid C + D+.** Assess only after the required repairs. Proceed only if straightforward, with disjoint device ownership, one catalog and no extra permissions or delay. Otherwise record Deferred. Independent C and D+ remain mandatory. |
| F02 | Critical | **Saved-image browsing.** Disconnect the source, click Browse image, enter nested folders, preview and extract a file with the expected name and bytes. Repeat against an older registered image. A partition list or recovery screen alone fails. |
| F03 | Critical | **Filesystem support.** Check FAT16/32, exFAT, NTFS and ext4 through both entry points. Identify additional formats from evidence. Evaluate read-only FAT12 and ISO 9660 support for boot media, including whole-image detection. Confirm readable content before claiming support. The reported stick's exact format is unknown. |
| F04 | Critical | **Partition discovery.** Handle whole volumes, MBR, extended, GPT, protective and hybrid layouts, valid backup tables and 512/4096-byte sectors. Show readable volumes even if another fails. Deduplicate overlapping representations. Never invent offsets or edit the source. |
| F05 | High | **Unclear messages.** Explain the specific failed action, effect and available next action. Show technical details on demand. Distinguish missing verification data, unsupported format, access failure and read error. Never show a successful progress bar for an unavailable listing. |
| F06 | Critical | **USB service drops.** Record the real cause. Distinguish an empty port, unavailable service, failed device and lost connection. Exercise repeated connections under load. A single faulty drive must not hide another healthy one. |
| F07 | Critical | **Automatic recovery.** Recover from a stopped helper, failed monitor or stale connection. Refresh the list automatically. Recheck drive identity and read-only state before continuing the correct job. Keep unaffected jobs and saved images usable. |
| F08 | High | **Ineffective repair.** Check the actual C guest monitor or D+ helper, restart the failed component when necessary, then prove a usable response. An open web page alone is insufficient. |
| F09 | High | **In-app repair.** Add a visible Repair USB service action in Connected drives and Settings. Show progress, result and a next step if needed. Avoid interrupting unrelated work. If the app itself is absent, use setup instead. |
| F10 | High | **Storage choices.** From Settings add, select and switch permitted destinations across pools. Show full location, quota where available, usable space and permissions. Keep apps-pool available. Active jobs stay bound to the selected destination. A folder shortcut alone fails this test. |
| F11 | Medium | **Progress.** Show stage, bytes, current and average speed, elapsed time, percentage, remaining time, errors and skipped items during copying, imaging, verification, indexing, scanning, extraction and recovery. Use measured values. Say Total unknown where necessary. Clear stale values on pause or failure. |
| F12 | High | **Resource controls.** Preserve all profiles and custom settings. On a suitable host, request more than the old 3 CPU/5 GiB and 8 CPU/16 GiB limits. Compare requested, applied and in-use values after restart. Check C VM and guest limits separately, and D+ app and worker limits. A simulated host leaves actual host behavior unverified. |
| F13 | High | **GNU ddrescue.** Make the actual engine selectable in managed imaging for both methods. Exercise a read fault, recorded damage, retry and continuation from its map. Keep the existing reader available. A compatible map from another engine does not count as running ddrescue. |
| F14 | Critical | **Misleading test passes.** Use the delivered app in a browser. Require visible filenames, real navigation, actual output bytes and correct reports. A successful request, enabled button, mocked result or green build alone cannot close a workflow. |
| F15 | Critical | **Direct USB browsing.** Click Browse on a connected source, open nested folders, search, preview and copy selected files directly, without creating an image. Verify content. Record separately from F02. |
| F16 | Critical | **Reinstall after deletion.** Remove managed components from a disposable installation, restart the environment and rerun setup. Complete a clean reinstall without manual cleanup. Confirm previous data remains accessible. |
| F17 | Critical | **Installer conflict.** Reproduce concurrent controller polling and setup. Separate routine status checks from exclusive changes. Coordinate actual updates and resizing. Distinguish genuine contention from other errors. Confirm two installers cannot modify the same state together. The original lock owner is unconfirmed. |
| F18 | Critical | **Leftover records.** Reconcile outdated, missing or incomplete records with live resources. Recover after an interrupted replacement. A second run creates no duplicates and loses no existing data. |
| F19 | Critical | **Startup entry.** Handle the confirmed leftover enabled POSTINIT entry. On repair keep exactly one valid Xel entry. After full removal keep none. Recheck after a simulated reboot and leave unrelated entries alone. |
| F20 | Critical | **Incomplete cleanup.** Verify normal removal and recovery after manual deletion. Account for runtime, services, ports, network links, USB ownership and startup configuration. Preserve data, unrelated resources and a record of what was retained. |
| F21 | Critical | **Wrong setup menu.** Missing software with old records must offer Reinstall Xel and keep my data at first launch. A maintenance-only menu or a dead link fails. |
| F22 | Critical | **Missing runtime.** Recreate a missing C VM with the retained state. For D+ recreate a missing app or helper without introducing a VM. Confirm the dashboard, storage and service work afterwards. |
| F23 | High | **Missing SMB configuration.** Verify a missing Xel share, missing account, changed rights and unavailable dataset separately. Restore only proven, permitted access. C must reconnect to the share. D+ must retain its direct dataset access independently. The item deleted on the original server is unknown. |

## 4. Implementation order and decisions to disclose

After authorization, start from the then-current GitHub main and record its revision. Keep a single repair run and one delivery.

1. **Restore installability first.** F16 through F23. Use the reported deletion, restart, lock error and missing-VM sequence as the first regression scenario. Classify each symptom before changing behavior.
2. **Restore reliable access.** F06 through F09 and F05. Separate service health from drive health. Restore the dashboard with no drive connected. Remove the need to restart TrueNAS for ordinary service recovery.
3. **Restore both file explorers.** F15 and F02 through F04. Use a shared read-only discovery and listing implementation, with independent USB and image tests. Show folders first when a single volume is readable. For multiple volumes, show each with its name, size and availability. Keep recovery and the hex viewer as separate tools. Automatically prepare missing reading information when possible. A registered image with valid verification data should not require another full scan.
4. **Complete storage, performance and imaging.** F10 through F13. Show the real impact of resource changes before applying them. Wait for affected work to finish or checkpoint before a necessary restart. Restore the last working allocation on failure. Keep transfer speed, concurrency, retries and priority editable.
5. **Verify and deliver.** F14 applies throughout. Evaluate F01 only if it cannot delay the required work. Do not start a parallel hybrid project.

**Permission boundary.** The previously approved service manages Xel resources and unused USB devices. Direct access means anyone who can reach the app can operate the exposed controls. Preserve the existing network boundary. Keep administrator credentials out of the browser. Use existing permitted locations for storage selection. Any new power to create shares, change account permissions, administer additional pools, control host services or access arbitrary drives requires a specific disclosure and approval before implementation. Prefer a scoped installer action for new administrative grants. Do not silently drop in-app destination selection if a grant is missing. Keep unrelated work moving.

## 5. Reduced testing plan

**One final ZIP, two integrated journeys, one report.** Prepare small disposable sources with known files, a deleted sample, a mixed layout, saved images and an old database. Reuse prepared snapshots. Never use the original drives, private content or live storage for these tests.

| Journey | Starting state and installation evidence |
| --- | --- |
| C | Recreate the reported partial removal with old records, missing app and VM, retained files, leftover startup entry and absent share. Include a controller poll during setup. Demonstrate the clean reinstall, preservation of a previously registered image and recovery after reboot. Use a virtual dedicated controller and disposable SMB destination. |
| D+ | Install cleanly without a VM. Verify standard USB discovery, switch permitted destinations and preserve the helper preference across restart. Use a saved state near the end to remove the app and helper, then check data-preserving reinstallation and startup cleanup without repeating the full transfer sequence. |

**Common sequence, once per method**

1. Open from the Web UI without pairing. Check sidebar, phone menu, settings and the actual resource response. Open an existing image first.
2. Connect two emulated sources. Browse and copy from the live drive. Verify names, folder structure, selected bytes and source protection. Keep an existing output with the same name untouched.
3. Run a full import and imaging together. Observe changing speed, progress and remaining time. Interrupt one source and restore it. Verify correct continuation and independent progress. Include a USB service failure and automatic recovery during the sequence, then check manual repair.
4. Use a small damaged input to exercise the actual ddrescue route. Confirm the damage map, missing ranges and incomplete report. Verify a healthy image independently. Release the original, browse the saved image, open a folder and extract known bytes without reconnecting the source.
5. Recover known deleted content directly and from an image. Compare files, totals, hashes, coverage and exported reports. Confirm prior images, partial work, labels and settings survived. Capture desktop and phone screenshots in the installed application.

**Short supporting checks.** Reuse snapshots for ordinary C update, new C launch, D+ update, removal, missing shares, failure during reinstall, method switching and rollback. Use focused fixtures for filesystem variants, old image registration, large offsets, deep folders and large result sets. Exercise only affected code during development. Run the required GitHub checks once for the candidate. Verify the independently downloaded package and rerun affected paths if delivered bytes change. Skip duplicate benchmarks, repeated full builds and physical qualification. Record queue, build and test times separately.

If no real TrueNAS host is available, mark actual host provisioning, reboot, share permissions and resource expansion as unverified. Record emulation separately. No physical test or acceptance form becomes a user requirement. Keep unresolved failures open. Never report a test on sample disks as proof about the reported exact image.

## 6. Fourteen-rule audit for the future run

| Rule | Required evidence |
| --- | --- |
| 1 | No unapproved caps, new login, activation or approval gates. |
| 2 | Before and after inventory of visible actions, including advanced controls. |
| 3 | Fewer manual steps with the same user control. |
| 4 | Distinguish OS, hardware and format constraints from design choices. |
| 5 | Verify real applied resources and editable settings. |
| 6 | No production dependency on laboratory tests or hardware qualification. |
| 7 | Original drives stay read-only. Exclude boot, pool and app disks. Prevent overwrite, verify output and report incomplete jobs. |
| 8 | Disclose workflow, permission, access, restart and resource changes before implementation. Obtain approval for any additional restriction or privilege. |
| 9 | Record both complete journeys with visible outcomes and byte comparisons. |
| 10 | Leave inaccessible, simulated-only or unfinished behavior open at the appropriate level. |
| 11 | Keep all 23 repair IDs, original 44 requirements, installation tasks and approved exclusions traceable. |
| 12 | Record any requested behavior that cannot be implemented exactly. Never substitute silently. |
| 13 | Publish one C and D+ audit with evidence, failures, omissions and deviations. |
| 14 | Demonstrate the illustrated install, reinstall, update and daily-use instructions from a nontechnical user's perspective. |

## 7. Requested delivery

- One offline **Xel-USB-Importer-TrueNAS-25.10-Setup.zip** for fresh install, update, repair, clean reinstall, changing method and removal. Include a matching launcher, illustrated guide, source revision and SHA-256. Provide a durable private copy alongside the download.
- Update the README, troubleshooting guide, screenshots, requirements and test results on main. Include a short guide for the reported current partially removed installation and one for Xel's fresh installation.
- Give every repair ID a separate outcome for C and D+ with evidence. Use Passed, Failed, Blocked, Untested or Deferred with reasons. State what was simulated. F01 alone can be deferred by default. Keep all other unmet requirements open.
