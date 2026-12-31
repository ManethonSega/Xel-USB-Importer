# Xel USB Importer | Run 23H

**TrueNAS 25.10 • Full access in C and D+ • One setup file • Two workflow tests**  
Revision 2 • Design dated 31 December 2026 • [Implementation results and gaps](RUN_23H_RESULTS.md)

## Decisions in this revision

**Both C and D+ must be fully usable from the first launch.** All functional requirements below apply to both, except the steps that depend on how each method connects to USB. Each option ships in the same installer. Neither may be delivered as a preview, a detection-only mode, a disabled screen or a substitute for the other.

**No artificial limits.** No beginner mode, hidden advanced features, Xel login, browser code, hardware qualification, test-drive requirement, forced sample, activation checklist, expiry or manual per-drive setup. No fixed app ceilings on CPU, memory, jobs, simultaneous scans, drives, file count, path depth, results, transfer size, image size, speed, retries or elapsed time. Defaults are editable. A user-selected speed or concurrency setting is reversible. No silent reduction to a preset. Show every tool and its current state, even while a source is busy.

**Keep the protections requested for the data.** Never modify an original or overwrite existing output. A source may actually be unreadable, a destination may be full or a server may lack resources. Explain exactly which operation is affected, keep everything else usable and provide the available alternatives. Do not treat an engineering preference, a historical test threshold or a development checklist as a real limit.

**Cut repeated work.** Run one integrated workflow for C and one for D+ on the same final archive. Use parallel environments where possible. No mandatory physical trials, repeated full builds after minor edits or separate sign-off for each task. The workflow section specifies when additional checks are useful.

## What Sega and Xel should be able to do

Sega runs **Update** and keeps his existing files, images, settings and history. Xel runs **Install** on a new server using the same download. A fresh install offers **C (dedicated USB card)** or **D+ (standard USB ports)**. An update keeps the existing choice. Both open **TrueNAS → Apps → Xel USB Importer → Web UI** and see the full dashboard. Neither person needs to create a virtual machine, configure ports manually, perform a hardware trial, pair a browser or enter a separate Xel password.

Connect a drive. Open a folder. Copy selected files or everything, make an image, or recover deleted files. When Xel says the drive can be removed, disconnect it and continue working from the saved image. Every running job shows what it is doing, how fast it is going and where it is saving the result.

**Final delivery is one standalone offline setup archive, `Xel-USB-Importer-TrueNAS-25.10-Setup.zip`.** One tested version handles new installs, updates, switching and repair for C and D+. An update alone, a source archive, a build log or a promise to assemble it later does not satisfy this run.

### Scope and decisions before implementation

- Work from the latest verified GitHub `main`. This design uses [a78af70](https://github.com/ManethonSega/Xel-USB-Importer/commit/a78af704f78c3cb18a535ee0408ff5c33bb19d96). Recheck changes before starting. Keep one parent run and one delivery.
- **Option C** runs the existing managed virtual machine with the dedicated USB card. Keep Sega's current installation on C when updating. No Windows computer, docking station, fixed address, special disk count or separate VM setup is required.
- **Option D+** runs as a native TrueNAS custom app with its own local USB helper. It works with suitable server USB ports, without a dedicated PCIe card or VM. Selecting D+ during setup enables its helper automatically. Keep the existing on/off control for the owner. Preserve an intentional off setting during an upgrade and show how to turn it back on. No second activation step. This supersedes the older default-off behavior for new D+ installs.
- Keep features, menus, job controls, offline operation, recovery engines, diagnostics and reports consistent on C and D+. Protect Windows and Linux desktop editions against regressions from shared changes. Keep their installers independent. No automatic change of deployment method, desktop authentication or unrelated server permissions.
- **Access change requested by Sega.** Remove Xel login, pairing, browser codes, expiry, sign-out prompts and activation gates for C and D+. The TrueNAS Web UI shortcut opens a local address. Anyone who can reach that address can browse accessible data, start jobs and change exposed Xel settings, even without signing into TrueNAS. Explain this once in setup and documentation. No extra acknowledgement or recurring prompt. Keep the selected private network, HTTPS and existing network protections. Never publish to the internet or expose administrator credentials.
- **Hardware testing skipped by request.** H01 to H12 remain separately recorded as unperformed unless there is actual evidence. Run 24 will not start automatically. No physical checklist, lab switch, spare-drive requirement or acceptance certificate may prevent ordinary use. Automatic read-only enforcement and checks that protect actual data remain in place. A failed operation must explain the real condition and leave other functions usable.
- **Permissions to disclose.** Changing the C virtual machine or the D+ app allocation requires the corresponding TrueNAS management rights. Scope the management component to the active Xel installation. D+ uses its local USB service for device operations. The browser must never receive this credential. Use an existing supported management path if possible. Before implementing any unapproved expansion of privileges, disclose its exact scope, including the impact of direct LAN access. Do not silently grant host-wide privileges. If a necessary decision is outstanding, keep working on the independent tasks.
- **Existing exclusions remain unchanged.** BitLocker unlocking, VHD, VHDX, DMG and advanced APFS, HFS+ and ReFS recovery remain deferred. No unrequested file formats, mandatory accounts or new deployment models. Preserve previously accessible capabilities even when they are outside the five core workflows.

## What failed and how to prove it is fixed

| Observed on the installed build | Required result |
| --- | --- |
| Ultra, 14.5 GiB, port 4 showed verified read-only access but Browse rejected its protective MBR. | Detect the usable filesystem independently of a misleading partition marker. Browse both source and image through the same reader. Never repair the drive. The exact layout is unknown from the screenshot. |
| A 14.48 GiB image stayed on “indexing” with all actions grey. | Existing images refresh automatically and can be reopened after source removal. New captures reuse verified data. Explain any unresolved failure and offer a remedy that preserves the image. |
| The imaging screen showed 2.9 GiB copied, zero files verified and no speed. | Show actual bytes, percent, recent and average speed, elapsed time and a reliable time estimate for each stage. File counters belong to file jobs. |
| Active settings showed 2 CPUs and 4 GiB, with a ceiling of 3 CPUs and 5 GiB. | Increasing above both that limit and the separate 8 CPU and 16 GiB software ceiling works when the host can supply it. Prove the applied values after restart. |
| A 90-day browser code replaced the login. Settings disappeared from the left menu. | Open from a clean browser without a code. All navigation remains reachable before and after a reboot, refresh or address change. |
| The old installer rejected DHCP, an initially empty private link and missing storage. | Fresh install and update handle all three. No change to a fixed address, reinstall, duplicate VM or manual recovery procedure. |

## Ordered work and acceptance checklist

Use the same 16 tasks for both methods. This is a work checklist, not 16 separate test runs. Demonstrate the user journey once on C and once on D+. Reuse shared evidence and record any method-specific gap separately.

### 01. Preserve the agreed product

- [ ] Put the 14 rules at the end of this design into the repository's `AGENTS.md` verbatim. Reconcile conflicting historical development instructions, including hardware sign-off and forced browser pairing. Preserve historical evidence.
- [ ] Extend `docs/REQUIREMENTS.md` and the task ledger with each original ID, platform, expected behavior, implementation, demonstration, result and explicit decision superseding an older rule. Inventory sidebar links, controls, screens, services, limits and installer paths before changes.
- [ ] Compare the inventory at delivery. Flag any new restriction, hidden capability, changed permission or removed workflow. Provide the reason, alternatives and impact before implementation. An earlier explicit user decision needs no repeat approval.

### 02. Reproduce the reported failures

- [ ] Reuse the reported screenshots and existing saved cases. Reproduce uncertain failures with small representative data, including previous settings, a pending index and USB layout variants. Reuse prepared upgrade state. Do not rebuild old releases or repeat a full setup solely to confirm a known error.
- [ ] Separate observed symptoms from inferred causes. No screenshot establishes the actual partition bytes, image integrity or complete hardware behavior. Do not require the user to upload personal data or recreate the image.

### 03. Restore the full interface and direct launch

- [ ] One persistent desktop sidebar and an accessible phone menu. Include Dashboard, Connected drives, File explorer, Transfers, Disk imaging, Image library, Deleted-file recovery, Storage destinations, Device history and registry, Reports, Performance, Settings and Diagnostics. Retain existing tools, themes, filters, saved searches, previews, hex viewer, advanced controls and shortcuts.
- [ ] Open C and D+ directly from TrueNAS and a local bookmark. Remove pairing from the front end, backend, setup output, maintenance menu and guides. Invalidate obsolete access links during upgrade. Check first launch, another browser, private window, page refresh and restart. Keep storage credentials separate.
- [ ] Give every control a working action. Show busy status and a reason beside unavailable actions. Clear stale spinners after errors or cancellation. Keep navigation, the destination tree and unrelated drives usable during long work. Use plain language and expandable details.

### 04. Make both installations self-contained

- [ ] **C.** Discover the Apps pool and isolated Renesas 1912:0014 controller, including if its PCI slot changes. Set up exactly one managed VM, USB access service, private link, persistent storage, portal and autostart. Keep unrelated network adapters and disks unchanged. Explain any actual missing prerequisite before making changes.
- [ ] **D+.** Install the offline custom app, USB helper, event handling and automatic startup together. Start with the existing server ports. Reconcile startup inventory, new drives and removals without a restart, manual device mapping, YAML edits or terminal commands per drive. Ensure the helper returns after reboot or update. Leave unrelated devices alone.
- [ ] **Change method from setup.** Preserve destinations, images, maps, reports, labels, pending jobs and settings. Finish or checkpoint affected work, release the previous USB service, then switch. Keep one owner of a given device. Restore the prior configuration if the switch fails. No forced migration or silent fallback.
- [ ] Support DHCP and configured private addresses. Handle link startup delay, a lost response and later address changes. Refresh the TrueNAS shortcut and local name, provide the current address if name resolution is unavailable, and reconnect the UI without restarting active jobs.
- [ ] Detect new, existing and partially completed installs automatically. Resume internal setup steps transparently after interruption using the same entry point. Back up configuration first, roll back failed changes, avoid duplicate resources, retain repair, previous-version recovery and removal without deleting user data.

### 05. Give the user real storage choices

- [ ] Browse with no destination. Allow adding, changing and selecting permitted TrueNAS destinations later from Settings. Navigate, create folders, show the full destination, usable free space and any genuine quota. Keep the existing apps-pool destination available. No assumption about an 11-drive pool.
- [ ] Retain existing folders and rights. Make completed output easy to find and open from the user's existing permitted share. Do not expose private folders or change share permissions silently. No fallback to a hidden VM disk. Never create a storage pool or format a drive.
- [ ] Check space, concurrent reservations, changed permissions and conflicts at the relevant operation. Display required versus available space where known. Allow other jobs or browsing to continue if one destination is unavailable.

### 06. Automatically recognize and protect connected drives

- [ ] Handle drives already present, hotplug, reconnect and card swaps on separate USB ports. Use the dedicated controller in C and the local USB helper in D+. Automatically detect available ports and keep the device registry, labels, history, block, unblock, revoke and release controls.
- [ ] Apply read-only protection before source access. Verify the current device and exclude boot, application and pool disks. No manual activation or repeated source approval in either method. Close handles and show when it is safe to unplug.
- [ ] D+ must provide the real data path for browsing, selected and complete copies, direct recovery, sector imaging, random reads, error reporting, reconnection and release. Bind each read to the current drive and job. Handle separate devices independently. Access through the helper requires no separate user account or registration code. Do not grant the web interface unrestricted host disk access.
- [ ] Show port, name, size, partitions, filesystem and current condition. Distinguish an empty port, a busy drive, a service failure, a locked volume and an unsupported layout. Never hide a detected drive because one partition failed.

### 07. Fix browsing at the source and in saved images

- [ ] Use one read-only volume discovery path for physical devices and raw images. Check whole-volume filesystems, normal and extended MBR, GPT, protective and hybrid layouts, nonstandard size markers, valid backup tables and multiple partitions. Include 512-byte and 4096-byte logical sectors.
- [ ] Check filesystem signatures, sizes, bounds and conflicting entries independently. Use existing filesystem readers and partition tools to find valid volumes. Avoid interpreting incidental boot data as a partition table. Deduplicate equivalent volumes. Never guess offsets, rewrite metadata or hide readable volumes behind one invalid entry.
- [ ] Navigate FAT, FAT32, exFAT, NTFS and ext4 volumes. Support nested folders, search, preview where supported, selection and back navigation. For a genuinely unreadable layout show which volume failed, why, and which actions remain usable, including raw imaging or applicable recovery.

### 08. Copy selected files or everything at scale

- [ ] Preserve relative paths, multiple volumes, deep and empty folders, hidden files, Unicode names and supported timestamps. Record duplicate names, unsupported metadata, individual read errors and incompatible destination paths. Retain originals and existing outputs.
- [ ] Remove arbitrary HDD, raw-image, directory-depth, file-count, scan-result and copied-byte limits across UI, server, readers and workers. Stream in chunks, page large lists and persist progress. Page size must never truncate the total results. Explain genuine filesystem, space or tool limits.
- [ ] Use separate job folders, temporary output, no-overwrite publication, independent destination read-back and source comparison. Verify counts, bytes and hashes. Mark incomplete work accurately and export the affected paths.

### 09. Create an image once and open it immediately

- [ ] Capture the entire device, including partition tables and unallocated space. Retain the raw image, sector size, source identity, readable coverage, damage map and progress. Keep the existing GNU ddrescue route for damaged media, controlled retries and restart from saved ranges.
- [ ] During the necessary read-back of the saved image, compute its full checksum and per-chunk verification data together. Compare with the captured stream for complete reads. Persist the verified file identity, size, coverage, checksums and library record together. Never silently treat unreadable bytes as recovered. A matching image checksum alone does not establish full source coverage.
- [ ] Commit the library entry before announcing readiness. Enable **Browse image** immediately upon successful verification. No extra full read for ordinary registration or opening. Refresh the open details page automatically. Keep explicit **Verify saved checksum** available on demand. Check changed image identity and verify chunks as they are read.

### 10. Repair access to existing images

- [ ] Preserve the current 14.48 GiB image and all other images. Reconcile old indexing, interrupted, imported and completed records after update. Reuse valid verification records. If missing, finish indexing the saved file once with visible progress. Do not require the USB drive, a new capture, manual refresh or duplicate registration.
- [ ] Distinguish an unknown original coverage map from an inability to read a saved file. Allow read-only exploration of available data, clearly identify partial or unknown coverage and never claim full recovery without evidence. If a job fails, display the reason and a working retry. Keep an existing file unchanged.
- [ ] Search the library by name, device, date, tag, status or location. Open partitions, navigate and extract selected files, subfolders or everything after disconnecting the original. Verify the destination and preserve the image unchanged.

### 11. Find and recover deleted files

- [ ] Scan a connected drive directly or use a saved image. Retain **Image first, then recover**, filesystem-based search, signature search, supported free-space scans, file-type filters, previous results, previews and selective recovery. Keep the existing integrated recovery engines and tool choices.
- [ ] Show the active scan stage and recover readable results to a different folder. Report confirmed recoveries, possible duplicates, lost names, damaged entries and failures separately. Never promise recovery of overwritten bytes. Preserve existing file names and paths where available.
- [ ] If another operation holds the same source, explain the queue and keep its controls visible. No permanent “Looking for deleted files” after an error. Verify actual recovered content against known deleted samples.

### 12. Continue interrupted work and support parallel transfers

- [ ] Run independent jobs on separate USB ports simultaneously. Queue conflicting work, keep progress independent and preserve start, reorder, pause, resume, stop, priority and scheduling. Recheck the intended source and destination when scheduled work starts.
- [ ] Persist checkpoints, selected volumes, paths, output identity and verification data. Continue matching interrupted jobs automatically after reconnect or restart without another approval. Confirm continuity by showing the verified work reused. Never attach a different drive to the previous job just because it uses the same port. Keep other jobs running.
- [ ] Preserve partial output after cancellation, quota loss or disconnection. Never automatically restart a deliberate stop or revoked job. Where an engine can only restart a scan, say so plainly and retain prior results. Close device handles and confirm safe removal.

### 13. Display live transfer and indexing details

- [ ] For copying, imaging, verification, indexing, scanning, extraction and recovery, show current operation, source, destination, processed and total bytes, percentage, current and average MB/s, elapsed time, estimated remaining time, read errors and skipped items. Include overall throughput and CPU and RAM usage. Persist final summaries and exportable reports.
- [ ] Derive live speed from byte changes over a recent interval and average speed from active time in the same stage. Show separate rates for creating and verifying an image. Treat retries, pauses and stalls accurately. When totals or estimates are unknown, show “Calculating” or “Total unknown”. Never invent a rate, count one stage twice or leave a stale speed after a stop.
- [ ] Show a job's progress even after reopening the browser. Alert on completion, interruption, low space or failure. Keep paths, coverage, errors and checksums in the private job report. Diagnostics export must omit private data. A partial job never appears as a verified success.

### 14. Put CPU, RAM and job settings under user control

- [ ] For C and D+, remove the fixed guest deduction, 3 CPU and 5 GiB practical ceiling, separate 8 CPU and 16 GiB ceiling and other arbitrary clamps throughout installer, guest, service, API and form validation. Discover actual host and guest capacity. Distinguish physical cores, logical processors and Xel's virtual CPUs. Never assign all installed memory automatically.
- [ ] Restore Eco, Balanced, Performance, Intensive and Custom. Let the user choose CPU, RAM, concurrency, new-job priority and shared transfer speed. Blank speed means unlimited. Persist across updates and reboots. Display requested, currently applied and actually used values separately. Explain genuine platform limits with the value and reason.
- [ ] Apply changes live where possible. If the VM must grow, use a narrow management operation limited to Xel's VM. Display any required restart before Apply. Wait for active transfers to finish, adjust the VM, reconnect, verify the VM and service limits, and recover the last working configuration if unsuccessful. No manual VM editing. A saved request alone is never success.
- [ ] In D+, apply the user's settings to the TrueNAS app and its workers, including the USB helper where relevant. Read back the aggregate effective limits. No dependency on VM controls. Permit simultaneous independent jobs and deep scans according to the user's settings and actual resources. No fixed one-scan rule.

### 15. Prevent recurrence and publish accurate instructions

- [ ] Automate the two workflows below using the same reusable sequence. Include visible navigation and working buttons, an unpaired browser, previously rejected layouts, old and new images, real byte counters, increased resources, no hidden size cutoffs, and an update preserving data. An intentional change must reference the user's decision and retain tests for unaffected behavior.
- [ ] Update README, setup and troubleshooting guides, requirement and acceptance records, test results and desktop and mobile screenshots for both methods taken during the same walkthroughs. Show fresh installation, update, opening from TrueNAS, sidebar, browsing, a moving transfer, image readiness, recovery, storage and actual resource changes. Use nonprivate data and label simulations.
- [ ] Conduct one consolidated review against the agreed requirements. Report each deviation, skipped check and genuine limitation. Fix regressions in this run. Keep software evidence separate from physical evidence.

### 16. Deliver the final setup file

- [ ] Build **Xel-USB-Importer-TrueNAS-25.10-Setup.zip** from the final source revision on main. Bundle the complete offline installer, C guest, D+ custom app and USB helper, shared application payloads, required tools, matching launcher, simple illustrated instructions, version and checksums. No patch chain, separate dependency downloads, test-only activation or browser code.
- [ ] Detect **Install** or **Update** automatically. Both methods support both paths. Retain the current option on update unless the owner explicitly selects a switch. Use one entry point and handle repair internally. Make the TrueNAS administrator step clear before starting. If the supported route still needs a Shell command, supply one ready-to-paste line generated for that exact payload with pictures showing where to paste it. No editing commands, IP addresses, configuration files or VM settings. Do not describe that route as one-click.
- [ ] Download the final archive independently, verify it, and exercise the C and D+ routes using those identical bytes. Cover fresh install and upgrade for each method using the short launch checks described below. Deliver a working direct download with SHA-256, main revision, test links and two brief instruction sections for Sega and Xel covering both C and D+. Keep a durable copy for Xel's later install. An expiring CI link alone is insufficient. No replacement build after testing without retesting the changed package.

## Simplified testing plan

**Two end-to-end workflows instead of six. One final ZIP. One combined report.** These replace the old test schedule. No checks are imposed on the person using the app.

| Workflow | Start with | Demonstrate in one session |
| --- | --- | --- |
| 1. C, existing installation | Update a prepared previous C installation using the final ZIP. | Keep the current destination, old image, reports and settings. Open without pairing. Recover an old indexing record, change the CPU and RAM beyond the former limits on a suitable host, then run the common sequence below. |
| 2. D+, new installation | Install D+ from the identical ZIP on a clean environment with no VM or dedicated card. | Open directly, choose storage, adjust actual app resources, insert drives after startup, run the common sequence through the D+ helper and check that USB discovery returns after a restart. |

**Common sequence, run once per method.** Use two small disposable USB sources, one with the previously rejected layout class. Browse and copy a selection. Start a complete import and an image on separate drives together. Observe measured speed, progress and remaining time. Disconnect and return the copying drive to check independent continuation. Find a known deleted file directly. Release the imaged drive, open the verified image without refreshing, then extract and recover known files. Compare source and output hashes and the final report. Capture screenshots during the run. Use the actual installed UI, services and readers. Label emulated inputs and any simulated host operations.

**Other installation paths.** In parallel where practical, check only startup and retained state on fresh C and upgraded D+. Confirm both open directly, report the correct active method and show the expected storage state and USB service. Do not copy the full collection or repeat the end-to-end sequence on these two paths. If a distinct installer defect appears, retest the affected path after the fix.

### Keep the work short

- During implementation, run only the focused checks for changed behavior. Batch related edits. No complete installation, packaging cycle or GitHub matrix per task. Use saved fixtures and snapshots, cached dependencies and unchanged build layers.
- Use small representative files and known hashes. Keep existing large-offset, high-entry-count, failure, resource and partition cases as reusable checks. Run the relevant cases if that code changed or failed. No repeated terabyte copies, long benchmarks, physical hardware tests, manual acceptance forms or detached review rounds.
- Build the candidate once. Run the two workflows concurrently when independent runners are available. Fold relevant GitHub regression checks into the same run. Use any existing required GitHub checks once for that candidate. Do not launch a second duplicate suite. Report exactly which tests ran. Do not describe a targeted set as a complete regression sweep.
- Recheck only failures and affected behavior after fixes. If delivered bytes change, verify the new package and repeat the affected installed path. Reuse unchanged evidence with the revision and reason recorded. Never pass off a result from different software as a test of the delivered file.
- Record elapsed build, queue and test times separately so the next run can target actual delays. There is no reliable fixed duration until the shortened process has been measured. Time spent implementing a missing D+ feature is separate from testing time.

**Completion standard.** One results table with separate C and D+ columns, one review during delivery and one direct download. Mark each capability passed, failed, blocked or untested based on observed behavior. C cannot stand in for D+. A browser mock, a drive listing alone or a saved setting does not prove a working transfer or resource change. Report skipped physical trials once in the release record. Never turn that omission into an app restriction. Keep any failing required function open in Run 23H.

## Requirement cross-check for the implementation team

The original 44 entries remain traceable below. A task assignment is a design reference, never a pass. The latest direct instructions override conflicting details in historical records. F03 changes for both C and D+, while destination permissions remain. F31, F32 and F33 require complete delivery of both methods and the ability to switch between them. The installer never changes an existing method on its own. F35 keeps explicit block and revoke controls. F39 remains visible as a scheduling requirement. Keep G01 through G12 in the installer checklist, replacing the fixed resource allocation and generated login with tasks 03 and 14. Preserve the existing extension and integration decisions.

| ID | Original function | Run 23H tasks |
| --- | --- | --- |
| F01 | Offline interface | 03, 04 |
| F02 | Setup wizard | 04, 05 |
| F03 | Authorization | 03, 05 |
| F04 | Actual destination tree | 05 |
| F05 | Device discovery | 06 |
| F06 | Protect originals | 06 |
| F07 | Prevent wrong-disk access | 06 |
| F08 | Filesystems and partitions | 07 |
| F09 | Preflight | 05, 08 |
| F10 | Complete file import | 08 |
| F11 | Deep directory trees | 08 |
| F12 | Safe output | 08 |
| F13 | Integrity | 08, 09 |
| F14 | Disk imaging | 09 |
| F15 | Damaged drives | 09, 12 |
| F16 | Image integrity | 09 |
| F17 | Image library | 09, 10 |
| F18 | Browse and extract | 07, 10 |
| F19 | Deleted-file recovery | 11 |
| F20 | Metadata recovery | 11 |
| F21 | Deep recovery | 11 |
| F22 | Parallel work | 12 |
| F23 | Job controls | 12 |
| F24 | Progress | 13 |
| F25 | Interruption | 12 |
| F26 | Safe removal | 06, 12 |
| F27 | Reports and history | 13 |
| F28 | Alerts | 13 |
| F29 | Resource settings | 14 |
| F30 | Data retention | 04, 12 |
| F31 | Installation and switching | 04, 16 |
| F32 | Option C | 03, 04, 06, 08 to 16 |
| F33 | Option D+ | 03, 04, 06, 08 to 16 |
| F34 | Device registry | 06 |
| F35 | Approval and revocation | 03, 06 |
| F36 | Separate permissions | 05, 06 |
| F37 | Selective imports | 08 |
| F38 | Duplicate awareness | 08 |
| F39 | Scheduling | 12 |
| F40 | Chained jobs | 11, 12 |
| F41 | Resource profiles | 14 |
| F42 | Diagnostics | 03, 13 |
| F43 | Safe degradation | 06, 07, 13 |
| F44 | Upgrade and portability | 04, 10, 16 |

### Implementation sequence and reference points

1. Start with 01 and 02. Use the existing C build and the previous D+ implementation as the baselines. Update the development instructions and traceability records during implementation.
2. Connect 03 through 06 to the real services. Review `deployment/truenas/`, `xel_importer/app.py`, the guest authority, D+ custom app and helper, and both web interfaces. Exercise D+ hotplug early so a static device mapping cannot be mistaken for a working service. Test the direct launch and upgrade path early.
3. Build 07 through 11 around a shared reader and saved-image record. Review `native_reader.py`, `managed_usb.py`, `imaging.py` and `verified_image.py`. Use the old managed image path and existing library entry format in migration tests.
4. Integrate 12 through 14 with persistent jobs, actual counters, the VM manager and D+ app controls. Read back the applied settings independently. Validate TrueNAS permissions early so resizing is never silently replaced with a cosmetic slider.
5. Finish 15 and 16 together. Include the documentation, screenshots and requirement audit with the same tested build. Publish working instructions for updating and installing either option. Do not start a later run automatically.

### Source references

- [Original 44-feature specification](https://github.com/ManethonSega/Xel-USB-Importer/blob/a78af704f78c3cb18a535ee0408ff5c33bb19d96/docs/Xel_USB_Importer_Functional_Specification.md) and [current scope decisions](https://github.com/ManethonSega/Xel-USB-Importer/blob/a78af704f78c3cb18a535ee0408ff5c33bb19d96/docs/REQUIREMENTS.md)
- [Existing managed setup and evidence](https://github.com/ManethonSega/Xel-USB-Importer/blob/a78af704f78c3cb18a535ee0408ff5c33bb19d96/docs/RUN_23G_MANAGED.md) and [current installation instructions](https://github.com/ManethonSega/Xel-USB-Importer/blob/a78af704f78c3cb18a535ee0408ff5c33bb19d96/docs/TRUENAS.md)
- [Partition detection](https://github.com/ManethonSega/Xel-USB-Importer/blob/a78af704f78c3cb18a535ee0408ff5c33bb19d96/xel_importer/native_reader.py#L154-L220), [image registration](https://github.com/ManethonSega/Xel-USB-Importer/blob/a78af704f78c3cb18a535ee0408ff5c33bb19d96/xel_importer/managed_usb.py#L227-L242) and [guest resource limits](https://github.com/ManethonSega/Xel-USB-Importer/blob/a78af704f78c3cb18a535ee0408ff5c33bb19d96/deployment/truenas/guest.py#L88-L112)
- TrueNAS 25.10 API for [VM updates and required role](https://api.truenas.com/v25.10.0/api_methods_vm.update.html) and [available VM memory](https://api.truenas.com/v25.10.0/api_methods_vm.get_available_memory.html)

## Permanent instructions for the repository and project

Apply the following text verbatim during implementation. Keep the approved rules synchronized across the repository and project instructions wherever editable. Record any copy that could not be updated. Enforce visible behavior through regression tests and the requirements register. This design document by itself changes neither location.

# Mandatory Development Rules

1. NEVER introduce restrictions, limitations, artificial
   ceilings, approval processes, authentication mechanisms
   or activation requirements without my explicit approval.

2. NEVER remove, hide, simplify or disable existing
   functionality without my explicit approval.

3. Simplicity means reducing user effort while preserving
   functionality and user control.

4. Distinguish genuine technical limitations from engineering
   preferences. Never present preferences as requirements.

5. Resource settings must remain user-configurable within
   actual hardware and operating system capabilities.

6. Development tests, laboratory restrictions and qualification
   procedures must never become production usage requirements.

7. Preserve existing essential data protections. Any additional
   protection that restricts functionality requires approval.

8. Before implementation, disclose any proposed changes that
   affect functionality, accessibility, permissions, resource
   limits or user workflows.

9. Test complete real-world user workflows. Passing individual
   automated tests does not establish functional completion.

10. Never declare a feature complete when its implementation
    remains inaccessible, simulated, disabled or unfinished.

11. Maintain a cumulative requirements register. Every update
    must preserve previously approved functionality unless
    explicitly superseded.

12. When my instructions are clear, implement them faithfully.
    Do not silently substitute your preferred solution.

13. Before delivery, audit the implementation against the
    original requirements and disclose every deviation.

14. Design for a nontechnical end user who must be able to
    install, configure and operate the application independently.
