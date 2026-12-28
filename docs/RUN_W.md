# Xel USB Importer | Run W
## Shared Windows and Linux desktop application

**Implementation authorized · Windows and Linux · Development candidate only**

The goal is to plug USB drives into a Windows or Linux PC, open Xel from the desktop application menu, and save verified files, whole-disk images and recovery results to TrueNAS or a separate local disk. The PC runs the application and does the work. Neither Docker, WSL, a virtual machine nor a docking station is required on either PC. No internet connection is needed during installation or normal use.

**Targets.** Windows 11 x64 (W) and a supported Linux x64 desktop distribution (L), initially Ubuntu 24.04. A Windows Server runner is software evidence only. Each installer and hardware configuration requires independent qualification.

**Windows decision.** Allow normal automatic mounting. Xel identifies an eligible source, applies disk-level read-only protection and verifies it before it browses, copies, images or scans. Windows may have written to the disk before that check. The original C and D+ rules remain in force on those systems.

## Branch and scope

| Decision | Proposed rule |
| --- | --- |
| Repository | [ManethonSega/Xel-USB-Importer](https://github.com/ManethonSega/Xel-USB-Importer) |
| Independent branch | [feature/option-w-native-windows](https://github.com/ManethonSega/Xel-USB-Importer/tree/feature/option-w-native-windows) |
| Starting point | [Consolidated main at f2e98c8](https://github.com/ManethonSega/Xel-USB-Importer/commit/f2e98c8a675d007983cade3589dd436b70e7eca1). The branch inherits the full history. Review later changes to main before implementation. |
| Ownership | Keep both desktop targets, their separate installers, shared source, tests and results on this branch. Give W and L separate package identifiers and target matrix jobs. Review shared changes against C and D+. No automatic merge, deletion, deployment or new scheduled task. |
| Relationship to Run 24 | Run W is one independent run. Its tasks below are work within that run. It neither consumes nor closes the Lenovo tests for C and D+. |
| Reference | [Run 23 software acceptance](https://github.com/ManethonSega/Xel-USB-Importer/blob/f2e98c8a675d007983cade3589dd436b70e7eca1/docs/evidence/run23/software.md) and [operating limits](https://github.com/ManethonSega/Xel-USB-Importer/blob/f2e98c8a675d007983cade3589dd436b70e7eca1/docs/REQUIREMENTS.md#core-workflow). Windows must earn its own results. |

## How long it would take

**Estimated engineering effort for the entire run** is 70 to 105 working days for one experienced Windows systems developer. The nine tasks form one run. The older estimate covered Windows alone and is retained for planning context. Linux adds its separate installer, device adapter and independent tests. Revise the total after the device-adapter feasibility checks. No custom driver is planned. There is no measured AI completion time. Revisit the range after the first Windows hardware trial.

| Task | Deliverable and completion check | Working days |
| --- | --- | ---: |
| W01 | Freeze the requirements, record reusable code and dependencies, choose both test systems and prepare shared data and builds with no real-drive access. | 3 to 5 |
| W02 | Test normal Windows mounting followed by automatic disk-level read-only protection on approved USB sources. Verify the whole disk, reject unsupported configurations and record the time before protection. On L, reuse the existing pre-mount protection design and independently prove it on the target distribution. | 7 to 10 |
| W03 | Build the shared desktop application, separate signed service components, setup wizard, offline sign-in, permission controls and first installer. Reopen saved images without needing USB access. | 8 to 12 |
| W04 | Implement drive and partition discovery, large-directory browsing, full and selected imports, local and network outputs, verification and collision protection. | 10 to 15 |
| W05 | Add simultaneous transfers, scheduling, resource profiles, recovery after interruption, safe removal, history and reports. | 9 to 14 |
| W06 | Qualify whole-disk imaging, damaged media handling, saved-image browsing, direct deleted-file recovery, metadata and signature searches. | 9 to 14 |
| W07 | Complete backup, upgrades, rollback, controlled handover with C and D+, dependency review, signed offline packaging and diagnostics. | 8 to 12 |
| W08 | Run the complete software scenarios on clean Windows and Linux installations, independently. Correct failures, verify the release package separately and check shared changes against C and D+. | 6 to 9 |
| W09 | Repeat hardware-dependent scenarios on both intended desktop configurations with disposable USB drives and an isolated NAS share. Finish the operating guide, screenshots, independent review and decision. | 10 to 14 |
| **Total** | **One Windows release candidate through physical qualification** | **70 to 105** |

- **First decision at the end of W02.** Identify the Windows builds, devices and adapters that support reliable post-mount protection. Continue work on saved images independently of any unsupported source.
- **No new storage driver planned.** An unsupported device receives a clear explanation. Do not silently downgrade to a read-only application handle. Any future requirement for guaranteed protection from the instant of connection needs a separate design decision.
- Assumes a Windows development and test environment, two independent USB ports, expendable drives, a restricted TrueNAS test share, a backup and access to signing credentials. No estimate includes buying equipment, waiting for access, transferring the personal archive or completing Run 24. A release certificate and real hardware results cannot be simulated.

## What the operator would do

1. Run the signed offline installer. Use administrator permission for installation and protected configuration changes. Open Xel as a standard user. The setup wizard checks the PC, selected USB ports, storage, permissions, protection, tools and available space. The helper is installed with USB access disabled.
2. Select **Enable USB access** and choose the source ports. The wizard explains once that Windows can mount a disk and make changes before Xel protects it. A port marked **Monitoring** means Xel is watching for a connection, with no promise of prior protection.
3. Connect one drive per approved port. Windows can mount it normally. Xel automatically identifies eligible sources, protects them and reports the result separately on each drive card. Wait for **Read-only verified**. Approve access once for each source and permitted operation. Choose **Browse**, **Import files**, **Create disk image** or **Scan connected drive**. For a direct scan of a healthy drive, use its fresh permission before browsing.
4. Save to a permitted folder on TrueNAS or a separate local NTFS data disk. The PC must stay powered on and awake while transferring data. Closing the window leaves the service running. Reopen Xel to see progress. The server is unnecessary for a fully local job.
5. On interruption, return the original drive. Xel resumes eligible work automatically after confirming the drive, renewed read-only protection, selection, destination and permissions. A manually paused or cancelled job stays stopped. Check the report before relying on the result. Wait for **Safe to remove**.

## How Windows protects the drive after mounting

**The protection gap matters.** Windows may mount a volume before Xel detects it. The gap has no guaranteed duration, especially if Xel starts late. A write during that time could change the source or reduce the chance of recovering deleted data. For irreplaceable evidence or recovery where every original byte matters, use a verified write blocker before connecting the drive. A later image reflects only the bytes still present.

| Drive card | What happens automatically |
| --- | --- |
| **Detected** | Windows may assign a letter or leave an unfamiliar volume unmounted. Xel uses system device information to identify the physical disk and its volumes. It never forces a mount, repair, initialization or format. |
| **Checking source** | Confirm an approved port and source role. Exclude the system, application, backup, destination and unrelated disks before changing any attribute. Refuse ambiguous identities. Recheck the device association at the operation itself to catch a swap. |
| **Applying protection** | The restricted service requests the Windows disk read-only attribute on this source alone, preserving an existing read-only setting. A drive letter alone is insufficient. No global setting changes. |
| **Read-only verified** | Independently query the effective disk state and verify that the same device and all its volumes are covered. Check for unresolved writable access. Obtain read-only access for the authorized job. Only now may Xel read source content. |
| **Protection unavailable** | If the disk is busy, unsupported, replaced or still writable, block source work and explain the cause. Never test a personal drive by attempting to write. Other verified drives and saved-image work may continue. |

**During a job.** Monitor removal, media changes and loss of protection. Recheck before each new operation, after service restart, sleep or reconnect and before continuing a scheduled or interrupted job. Stop the affected job if confidence is lost. Preserve partial output and records. After a successful recheck, continue eligible jobs without another routine approval. Never override an explicit pause, cancellation or revoked permission.

**At release.** Close every source handle, request safe removal and wait for confirmation. A busy drive stays visibly blocked. Do not silently make a protected disk writable on exit, service failure or removal. Preserve the initial state in the report. Explain that read-only settings may persist. Any later change back to writable requires a separate deliberate action outside the import workflow.

**What the report can prove.** Record detection time, mount state if known, initial protection state, verification time and result, interruptions, rechecks and release. Label the period before verification **Earlier changes unknown**. Measure only observed intervals. No later checksum or successful scan proves that Windows made no earlier changes.

**Evidence on disposable media only.** Compare an independent preconnection snapshot with the protected baseline. Record any earlier changes separately. After verification, use a controlled independent write attempt on the expendable test disk and confirm denial. Compare the protected baseline with the final disk contents. Any unexplained change during the protected interval fails the configuration. Exercise already mounted and unmounted volumes, a previously read-only disk, fixed and removable USB adapters, an open writer, a swapped memory card, duplicate serials, unsupported protection and restarting the service. Document the result for each supported configuration.

## Platform implementation

| Component | Responsibility |
| --- | --- |
| Desktop application | A Windows executable with a native desktop window, keyboard controls, high-DPI support and notifications. Keep the operating system interface small so the same screens can serve Linux later. Retain the optional authenticated private-network desktop and mobile web interface, off until configured. No device handle or administrator privileges in either interface. |
| Background job service | Persist the queue, reports and checkpoints locally under restricted Windows permissions. Recover after process failure, logout or reboot. Reuse tested portable code and data formats where possible. Bundle required runtimes. Separate platform-specific disk, filesystem, process and credential operations from shared rules. |
| Restricted device service | Accept only authenticated local requests for an approved device, operation and job. Give workers only the necessary read access. Exclude boot, system, pagefile, application, state, backup, destination and unrelated disks, including every underlying disk of a multi-disk volume. Refuse uncertain mappings. Never expose a general administrator command or arbitrary disk path. |
| File and recovery workers | Run with restricted accounts and bounded resources. Parse approved read-only bytes, including ext4, without requiring a Windows drive letter. Evaluate Windows builds of The Sleuth Kit, PhotoRec, TestDisk and the pinned Unearth fork. Retain existing optional media previews, search and catalog functions. Verify each supported function independently. |
| Destination writer | Accept scoped local folders and explicit network share paths such as `\\nas\imports\Drive-A`. Use a service-accessible identity with minimum permissions. Store secrets in Windows-protected storage. Never rely on a user's mapped drive letter. Confirm the same destination after reconnection. Never fall back to a local folder when a share disappears. |
| Packaging | Deliver a signed offline installer with bundled tools, dependency list, licenses, checksums, rollback instructions, redacted diagnostics and an offline repair path. Test with internet disconnected. Keep settings, queue, reports, images, maps and personal output on uninstall unless separately instructed. |

## Sharing Xel with Linux

**Recommendation.** Maintain one application codebase with separate Windows and Linux builds. The [existing C and D+ software](https://github.com/ManethonSega/Xel-USB-Importer/blob/f2e98c8a675d007983cade3589dd436b70e7eca1/docs/RUN_23_SETUP.md#offline-service) already runs on Linux amd64 with a web interface. A standalone Linux desktop package would add a launcher, installation and direct USB integration for a regular Linux PC.

| Share across systems | Implement and test per system |
| --- | --- |
| Desktop screens, workflow rules, job queue, selections, scheduling, reports, image catalog and portable verification logic | Installer, startup service, permissions, credential storage, USB detection, disk protection, safe removal and resource enforcement |
| Common data formats, known test files and expected results | Native recovery binaries, filesystem access, network shares, crash recovery and hardware checks |

**Implementation choice.** Use the existing Python runtime and a shared native Tk desktop interface for W and L. The previous Avalonia suggestion was an option, but preserving the repository's Python language and avoiding a second runtime reduces porting work. This branch uses pinned pytsk3 wheels on both platforms for parsing saved images and protected read-only block streams. Preserve C and D+ unchanged. Share source, database schema, job and report logic. Keep device access, source protection, destination handling, worker isolation and packaging platform-specific.

**Linux rule.** L runs directly on Linux. Before a physical source is exposed, the Linux adapter must prove pre-mount protection and source/destination separation, using the existing C and D+ protected-device design. No Windows post-mount exception applies to L. Keep device writes unavailable if proof fails.

The current candidate includes an independent opt-in, administrator-installed device helper and an ordinary desktop client on both platforms. It supports approved protected connected sources, scheduled direct recovery scans, two-source imports and resilient healthy image copies. Hosted virtual-disk evidence demonstrates native read-only handles and the integrated desktop workflows, not USB connection event/service or target hardware qualification. See [the Run W/L evidence ledger](evidence/run-w/STATUS.md) for precise implementation and qualification gaps. No scope is waived.

### Reuse boundaries

The [pinned Unearth fork](https://github.com/ManethonSega/Unearth/tree/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210) is a candidate for guarded Windows imaging and interrupted searches. Prove its Windows behavior against the same independently generated files and bad-sector expectations used for the Linux acquisition path. Reusing an engine does not establish parity for the application. Do not mix incompatible checkpoint formats. Keep the original map and image intact when importing another engine's work.

Inventory all [16 existing integration decisions](https://github.com/ManethonSega/Xel-USB-Importer/blob/f2e98c8a675d007983cade3589dd436b70e7eca1/docs/OPEN_SOURCE_INTEGRATION.md). Record the Windows equivalent, tested version and evidence for each active function. Keep experimental tools optional and historical evaluations separate. Preserve the existing deferrals for BitLocker unlocking, VHD, VHDX, DMG and advanced APFS, HFS+ and ReFS recovery.

## Coverage of all 44 requirements

The identifiers follow the [original functional specification](https://github.com/ManethonSega/Xel-USB-Importer/blob/f2e98c8a675d007983cade3589dd436b70e7eca1/docs/Xel_USB_Importer_Functional_Specification.md) with the Run 23 decisions applied. These are release acceptance conditions for both desktops. Software passes on regular saved-image fixtures do not establish full physical-source parity. The post-mount rule changes the timing of source protection for W only. On L preserve pre-mount protection. Report this difference in the acceptance record even when all Windows checks pass.

| IDs | What must work on Windows |
| --- | --- |
| F01 to F04 | Offline desktop and private LAN interfaces, setup, local sign-in and administrator-granted folders. Browse the actual destination tree, create permitted folders and reject attempts to grant oneself access. |
| F05 to F08 | Detect new and returning drives, cards, partitions and multiple volumes. Allow Windows to mount automatically. Verify disk-level protection before Xel reads source content. Record the earlier gap. Read FAT16, FAT32, exFAT, NTFS and ext4 through qualified readers. Show locked, unreadable and unsupported volumes. Never silently omit one from a full result. |
| F09 to F13 | Reserve temporary and final space across jobs, including NAS quotas. Copy all accessible files, hidden items, empty directories, Unicode names and supported times. Preserve names and layout where possible. Report unsupported metadata. Handle long paths, reserved Windows names, case collisions, alternate streams, directory junctions and links explicitly. Reject escapes and overlapping output. Use private temporary files, publish without replacement and compare final paths, counts and SHA-256 checksums. |
| F14 to F16 | Capture the entire physical disk, partition table and unallocated space. Prioritize readable areas, bound retries, offer immediate stop and preserve a durable sector map. Separate unreadable ranges from image checksum. Never label an incomplete image complete. Avoid extra passes over a fragile source. |
| F17 to F21 | Register, search and reopen saved raw images after disconnection. Browse and extract selected paths. Scan healthy connected FAT16, FAT32, exFAT and NTFS volumes for deleted records directly. Recover saved-image metadata and search by file signature. Include type filters, previews, saved searches and free-space scans with matching FAT16 allocation tables. Save separately with provenance and report uncertain, overwritten or damaged content honestly. |
| F22 to F26 | Overlap two independent imports, queue more work, prevent conflicting jobs on the same drive, reorder, pause, resume and cancel. Show per-job and combined progress. Preserve completed files and resume after revalidation without routine reapproval. Clearly identify a scan requiring a fresh output and restart. Confirm release of all partitions and handles before indicating safe removal. |
| F27 to F30 | Retain private history, notifications and detailed text, CSV and JSON reports. Distinguish verified, retained, failed, skipped, pending and cancelled work. Persist aggregate CPU, memory, concurrency, priority and transfer-rate settings. Preserve originals, images, recovery results, reports and partial output. |
| F31 to F33 | Preserve C and D+ as separate installation methods. W uses approved ports and a restricted service to verify read-only access after Windows detection. L must independently verify pre-mount protection. W cannot guarantee unchanged media before verification. Demonstrate orderly administrator handover with C and D+ in both directions. Keep one owner, revoke old access, verify the destination again and prove rollback. A Windows result cannot substitute for either original platform's hardware test. |
| F34 to F36 | Track hardware, medium, insertion, user label and history separately. Support one-time and remembered approval, block, unblock and revoke. Separate source and destination permissions. A reused letter, port, model, serial or size alone never establishes identity. Keep both existing output and the waiting job if a match is uncertain. |
| F37 to F40 | Import selected files or folders across volumes. Show exact duplicates while retaining every original path by default. Schedule imports and scans within the current authorization window (up to 15 minutes for connected jobs). Recheck permissions, identity and capacity when due. Chain verified complete imaging, hashing, source release and approved recovery. Hold incomplete results. |
| F41 to F44 | Provide Eco, Balanced, Performance, Intensive and Custom profiles. Display requested and actual limits. Diagnose ports, tools, access and space. Disable only affected actions. Back up, upgrade, restore and relocate the registry, settings, queue, maps, reports, catalog and saved searches. Revalidate grants before continuation. |

## Simplified acceptance plan

Run the same six end-to-end journeys independently on W and L. Use different installation artifacts and preserve separate hardware records. For L replace Windows automount cases with verified pre-mount protection and Linux service checks. Shared proof may be reused only for identical platform-neutral behavior.

Use six complete journeys. Collect the safety evidence during these journeys instead of creating a separate run for each individual control. Test only with expendable data, an isolated share and an independent backup. Run the relevant failures inside each journey and repeat only affected work after changes.

| Journey | Test and required result |
| --- | --- |
| A. Install and protect | Install offline and enable monitoring as an authorized operator. Run the disposable protection checks above, including a late service start. Prove that Xel waits for verification, that blocked sources remain unused and that unrelated disks retain their settings. Include a service crash, denied credentials and safe release. |
| B. Two drives and interruption | Start two real imports on separate ports, queue a third job and show actual overlap. Disconnect A while B finishes. Reject a same-size substitute. Restore the original after reboot and continue the full and selected multi-volume cases. Confirm unchanged originals, no repeated publication, no routine approval and correct reports. |
| C. Large copy and storage failure | Browse at least 1,000,422 entries, search past the first 100,000, verify a 600-level path and transfer the 321-file selection including a file over 4 GB. Exercise local and NAS destinations. Interrupt with a quota limit or network loss. Include an existing file, a changed target, conflicting names and an intentional mismatch. Confirm no overwrite, no silent fallback and accurate incomplete totals. Distinguish listing a million paths from copying a million files. |
| D. Image and recover | Browse, copy, image and disconnect. Verify all sectors and the saved hash separately, then browse the same image, extract a folder and recover known deleted and signature-only samples. Interrupt and resume imaging. Simulate bad sectors on a controlled fixture and reject an unrelated map. Never start automatic recovery on an incomplete image. |
| E. Direct scan and schedule | Schedule direct recovery on a healthy test drive before browsing. Recover known deleted content without an intermediate image. Validate bytes independently. Revoke a scheduled job's permission or replace the drive before start and verify that no unsafe work starts. Preserve previous results on a restart. |
| F. Upgrade and handover | On populated state, verify stopped backup, clean upgrade, failed migration, restore, rollback and handover W to C and back, then W to D+ and back. Reject simultaneous ownership. Confirm saved searches, reports, maps and output survive. Reopen through the private network, check notifications and inspect redacted exports. |

Measure CPU, memory, throughput, retries and available storage during these journeys. Review the [12 existing physical checks](https://github.com/ManethonSega/Xel-USB-Importer/blob/f2e98c8a675d007983cade3589dd436b70e7eca1/docs/RUN_24.md#physical-checks) against Windows evidence. Group H01 to H03 under A, H04 to H08 under B through E, H09 and H10 under D through F, and H11 and H12 under F. Preserve separate results for both handover directions. For W, H02 must explicitly distinguish Windows mounting before protection from verified read-only operation afterward. Never record the original C or D+ pre-mount condition as passed by W.

### Closing Run W

1. Record each requirement against an actual result and package version. Mark missing proof pending. Retain failed evidence and correct its cause within Run W. Never remove a protection to turn a failed test green.
2. Run one consolidated independent review and a full regression at the release milestone. Independently reinstall the exact same signed package offline. Verify hashes and retain the installer, matching components, test records and rollback copy.
3. Publish both platform guides, updated README, current desktop screenshots, limits and tested hardware list on the desktop branch. Distinguish software passed, hardware passed on the listed configuration and ready for personal data. Missing physical evidence leaves the last two decisions open.
4. Keep release, merge and actual use of personal drives separate from development. The plan does not authorize any of those actions.

## Technical references

- [Microsoft on Windows automatic mounting](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/automount) and [disk-level read-only settings](https://learn.microsoft.com/en-us/powershell/module/storage/set-disk?view=windowsserver2025-ps)
- [Microsoft on WPF platform support](https://learn.microsoft.com/en-us/dotnet/desktop/wpf/overview/) and [Avalonia supported platforms](https://docs.avaloniaui.net/docs/supported-platforms)
- [Microsoft on opening disks and volumes](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew)
- [Microsoft on network shares for services](https://learn.microsoft.com/en-us/windows/win32/services/services-and-redirected-drives) and [managing worker processes](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
- [NIST write blocker definition](https://www.nist.gov/glossary-term/41206) and [write blocker test strategy](https://www.nist.gov/system/files/documents/2017/04/28/A-Strategy-for-Testing-Hardware-Write-Block-Devices-submitted.pdf)
