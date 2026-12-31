# Xel USB Importer | Run 23H-R3
## Faster transfers, combined USB access and reliable setup

**Design for review • 31 December 2026 • TrueNAS 25.10 • One parent run on main**

**Outcome for Xel.** Connect a drive to the expansion card and another to a standard port. Open one Web UI. Browse both, copy a folder from one to Trial and create an image of the other at the same time. Unplug the original after release, browse its saved image and recover files. Keep the same library, transfer list, settings and reports across updates and reinstalls.

This is a plan. All 23 work items below are open. Run 23H-R2 remains the installed baseline. No release, host change or permission was applied during design.

[Reviewed baseline](https://github.com/ManethonSega/Xel-USB-Importer/tree/e5bc7176bafe53818dc1fa423d3091c3a73e8151) · [14 development rules](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/AGENTS.md) · [Earlier product requirements](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/docs/RUN_23H_RESULTS.md) · [Repairs F01 to F23](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/docs/RUN_23H_R.md) · [Repairs F24 to F45](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/docs/RUN_23H_R2.md) · [Reduced testing plan, section 5](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/docs/RUN_23H_R_PLAN.md)

## 1. What changes for the user

| Choice | USB sources | Where work runs and files go |
|---|---|---|
| C, dedicated card | Renesas card passed to the Xel VM | Retain the C guest and its private SMB destination path. Remove the forced encryption request. Compare a direct dataset alternative. |
| D+, standard ports | Eligible unused USB storage on the TrueNAS host | Keep the local helper and the app's direct access to selected Xel datasets. No VM or SMB required for D+ alone. |
| Combined, C + D+ | Both at once, with a source label on every drive and job | One host application writes to the selected Xel datasets. The C guest supplies read-only data from its own card. The D+ helper supplies standard-port data. |

**Fresh setup.** Show all three choices, explaining the hardware in plain language. Recommend Combined when the card and host USB access are available. When a component is missing, show exactly which part is available and how to connect the other later. Do not select or enable a different method silently.

**Existing installation.** Option 3 updates the current choice. Option 7 becomes a three-way selector with the current choice clearly marked. Select Combined to add the other source. Offer the same selection in Settings through the existing local service if it can perform the change with its approved permissions. Keep installer access regardless. Apply after transfers finish or are safely paused. Show the planned restart and reconnect the browser to the same page. No reinstall, data reimport or separate sign-in to change modes.

**Everyday use.** Keep the sidebar and independent workspaces. Connected drives shows, for example, “Expansion+ • Card, port 3” and “Ultra • Standard USB, port 2”. Provide All, Card and Standard filters. Show the actual port identifier when a physical socket number cannot be established. Keep file and folder selection, destination choice, folder creation, recovery tools, per-job controls and both imaging engines. A single-source outage leaves the other source and accessible images usable.

### Changes to permissions and data handling disclosed before implementation

- **Requested by the owner.** Enable simultaneous C and D+ use. This supersedes the earlier F01 deferral. It never gives two readers ownership of the same drive. Remove Xel's forced SMB encryption request on its private Option C mounts. No global TrueNAS changes.
- **Access consequence.** Anyone who can reach the existing open Xel app can use both sets of available drives in Combined mode. Existing abilities to choose Xel destinations, change resources and permanently delete a selected image remain. Keep the current direct Web UI and HTTPS. No browser code, new login, activation, mandatory drive tests or four-drive software ceiling.
- **Proposed internal connection.** Combined needs a read-only link from the C guest to the host app. Use the existing private VM bridge, existing installer-provisioned identities and a local socket accessible only to Xel. Bind the guest reader only on the private interface. Expose status, read, cancellation and release operations for an identified source. No LAN reader port, arbitrary path access, guest shell or general TrueNAS API privilege. Keep the host web process unprivileged. Disclose any additional credential scheme, dependency or privilege for approval before introducing it.
- **Storage consequence.** The Combined app needs the existing Xel-only dataset bindings and access to a staged copy of surviving Xel state. The original guest state remains available for rollback. Other datasets, unrelated shares and ACLs stay untouched. Do not mount the pool root or pass all host devices to the app. No data migration of the actual imports is required.
- **SMB consequence.** On a server that allows it, bytes crossing the private virtual bridge may travel without SMB encryption. Keep current account permissions, signing policy, browser HTTPS and server-required encryption. Do not change encryption at rest. Existing D+ direct mounts have no SMB encryption setting to remove.

## 2. What the investigation established

Both [C](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/xel_importer/c_authority.py) and [D+](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/deployment/truenas/usb_service.py) encode each successful read as Base64 inside JSON. The [shared client](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/xel_importer/c_client.py) parses and decodes it before Xel can write it. For each 1 MiB block, that represents about 1.33 MiB of text on that internal hop. The image file itself does not grow by one third. Both imaging engines use this path.

The [managed copy worker](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/xel_importer/managed_usb.py) also consults the [speed setting](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/xel_importer/performance.py) on each block. Unlimited skips sleeping but still queries SQLite. A local comparison reduced median lookup cost from approximately 1.80 to 0.04 ms per MiB by reusing a connection. A separate live change from Unlimited to 4 MiB/s and back took effect. This measures the lookup only.

### Measured starting point

| Operation, MB/s | Current path | Binary prototype | Ratio |
|---|---:|---:|---:|
| Xel Reader, imaging phase | 34.92 | 167.29 | 4.79× |
| Xel Reader, including verification | 30.30 | 106.81 | 3.53× |
| GNU ddrescue, imaging phase | 35.42 | 122.31 | 3.45× |
| GNU ddrescue, including verification | 30.92 | 77.18 | 2.50× |
| Verified large file copy | 26.61 | 64.50 | 2.42× |
| Verified small file batch | 1.95 | 3.18 | 1.63× |

These are medians of three local comparisons using a 96 MiB generated ext4 disk, a 64 MiB file and 128 files of 16 KiB. File rates exclude initial inventory. The test used the C request handler over local sockets, a simulated source and memory-backed output. It checked the output bytes. It omitted physical USB, the real protection worker, server storage, VM and SMB. D+ shares the encoding issue but its speedup has not been measured. The 4.79× result applies to one phase. Neither the 19.3 MB/s screenshot nor the redacted diagnostics identifies the server bottleneck.

### How to establish the actual hardware limit

For a single healthy drive, compare sustained read throughput with sustained destination writes and the transfer path between them. The slowest stage sets the ceiling. For multiple drives, compare aggregate rates with the shared controller, bridge, CPU and pool. Report whole-job wall time separately, including inventory, flushing, verification and registration.

Use passive counters by default. Record negotiated USB link speed and driver when available, source read time, wait for the next block, checksum time, write and flush time, verification time, CPU use and selected destination. Distinguish an unavailable measurement from zero. Never run a second scan of an original for benchmarking. Any optional active test uses generated bytes in a separate disposable location. Physical results require measurements on the actual server.

## 3. Implementation register

Maintain a result column for C, D+ and Combined per item. Mark only genuinely irrelevant cases N/A with a reason. Keep the established product IDs, earlier repair IDs and these R3 IDs distinct.

| ID | Deliverable | Evidence required |
|---|---|---|
| R3-01 | Refresh main, freeze the comparison baseline and update the cumulative register, including F01. | Reconcile the original 44 functions, 16 tasks, F01 through F45 and the 14 rules. Record any new deviation before editing. |
| R3-02 | Reproduce the installer failures before applying fixes. | Simulate the exact 6 → 5 → 3 failure sequence with a pending change, a running original VM, apps-pool and Trial. Capture both error messages and the state that triggers them. |
| R3-03 | Make recovery automatic and repeatable across setup actions. | Verify 1, 3, 4, 5, 6 and 7 from separate interrupted snapshots. Successful retries clear stale transaction markers. No forced shutdown or collateral deletion. |
| R3-04 | Restore partial installations and reconcile startup services. | Recreate missing app, VM, Xel share, helper, stale startup entry and controller poll contention. Retain the correct dataset on each pool and a single intended startup registration. |
| R3-05 | Add performance measurements before changing the transfer path. | One comparable baseline per source method with stage timings, hardware or emulation labels, correct units and independent expected hashes. |
| R3-06 | Replace text payloads with framed binary reads in C and D+. | Trace a real transfer on each method with no Base64 or JSON payload bytes. Verify fragmented reads, cancellation, short replies, media errors and swapped drives. |
| R3-07 | Remove repeated SQLite connection setup, including Unlimited. | Reuse a connection per job or publish current settings in memory. Demonstrate a live rate change across simultaneous jobs without stale values or per-block database opens. |
| R3-08 | Overlap sequential read, ordered hashing and destination writes. | Check verified bytes, bounded memory, live pause, resume, cancellation, read errors and full destination behavior on both engines. No unbounded read-ahead. |
| R3-09 | Optimize large files and directories of small files. | Reuse parser sessions, directory handles and file metadata where identity remains stable. Batch progress and report persistence. Compare tree, file count, per-file hashes, skipped items and elapsed time. |
| R3-10 | Remove client-forced SMB encryption on private C destinations. | Test fresh mounts, Trial and remounts on upgrade with negotiated and server-required encryption. Verify D+ remains direct and unrelated SMB configuration is unchanged. |
| R3-11 | Evaluate a direct dataset alternative for C using the Combined data path. | Compare the same healthy workload via existing encrypted SMB, negotiated SMB and direct dataset output. Record actual negotiated state, CPU use and total verified time. Preserve ordinary C access. |
| R3-12 | Split source selection from application deployment. | One scheduler, destination catalog, job history and web endpoint can handle two live source providers. A C-only installation still works without the D+ helper. D+ alone still needs no guest. |
| R3-13 | Implement concurrent C and D+ discovery, hotplug and exclusive ownership. | Use distinct simulated devices at once. Test identical models, duplicate observations, port reuse, reconnect and source loss. No host boot, pool, app or mounted disk can be offered as a source. |
| R3-14 | Run Combined with host-side direct writes, a read-only card guest and standard-port helper. | Simultaneously copy from C and image from D+, then reverse the roles with short fixtures. Prove overlap, correct paths, correct drive labels and no duplicate database writers. |
| R3-15 | Preserve settings and data when entering, leaving or repairing Combined. | Exercise C ↔ Combined, D+ ↔ Combined and existing C ↔ D+. Preserve history, image identity, partial transfers, pool choices, resources and standalone helper preferences. |
| R3-16 | Keep all controls accessible in the redesigned workspaces. | Demonstrate setup selection, source filters, simultaneous jobs, per-source repair, keyboard navigation, phone layout and both themes. No return to one long page. |
| R3-17 | Correct diagnostics and progress reporting. | Active jobs match the displayed transfers. Exports distinguish a busy protected reader from a failed one. Report the effective speed setting, measured rates, reader, link and selected storage status without private names or credentials. |
| R3-18 | Retain all essential protections and independent recovery. | Compare known source and destination bytes. Verify read-only sources, non-overwrite, damage map, correct-device continuation, browsing after release and image-only deletion with recovered files preserved. |
| R3-19 | Clear transfer history or remove one entry from the Transfers page. | Remove either stopped job independently. Clear historical entries across pages and filters. Verify active work, reports, image records and output bytes remain intact after reload and reboot. |
| R3-20 | Fix image creation with the optional folder blank. | Submit the actual dialog with either engine. Use the selected directory, register the resulting image and reopen it. Test existing names, cancellation, resume and chained recovery. |
| R3-21 | Resolve misleading stop and release status. | Stop both engines during an active read. Confirm real worker release before reporting it. Recover a lost response and distinguish read errors from cleanup warnings. |
| R3-22 | Run the reduced verification plan and one consolidated review. | Give each item evidence by method, distinguish physical results from simulation and record all unresolved failures. |
| R3-23 | Deliver a verified offline release and plain-language instructions. | One exact ZIP for all modes, checksum, release link, current README, real screenshots, setup guide, recovery instructions, timing and deviation audit. |

**Execution order.** Start with 01, reproduce 02 and capture 05. Resolve 03 and 04 before depending on updates for testing. Build 06 through 10 against standalone C and D+. Integrate 12 through 15, using the same binary reader. Measure 11 on that implementation. Integrate 16 through 21 before the journeys. Finish with 22 and 23. These are parts of one run, with no scheduled successor.


## 4. Transfers page and image destinations

### R3-19 | Clear all history or remove individual entries

Put **Clear all history** beside the Transfers heading. Put **Remove from history** on each finished, stopped, cancelled or failed transfer. Include both USB and archive jobs. Let users select several rows and choose **Remove selected**. Show the scope and count, including entries on other pages. Clearing all covers all history even when viewing a filter. Provide **Undo** after either action. Update the list and counters immediately.

This is a change to shared Xel transfer history. Anyone with access to the open app can clear those entries for other browsers. Retain the underlying job record wherever needed for reports, recovery and restart. Keep Reports and Device history independent. Preserve imported and recovered files, images, maps, logs, partial output and verification records. The existing **Delete image only** remains separate.

Use stable job IDs and a persisted history state. Apply the operation to the displayed snapshot of eligible IDs. A job that starts, resumes or finishes during the operation must not disappear unexpectedly. Leave running, queued, scheduled, paused and auto-resuming work visible and controllable. Completed cards must stay cleared across polling, reconnection, restarts and method changes. Do not lose a real unresolved drive warning when clearing a stopped card. Show it under Connected drives until resolved.

### R3-20 | Leave blank to use this folder

The screenshot shows the selected Trial directory ending in **sega tries**. The preview correctly shows **sega tries/disk.img**. The [form](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/xel_importer/static/usb.js#L533) assigns `name.required=image`, and the [API](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/xel_importer/managed_usb.py#L1051) independently rejects an empty name. Repair both. Ensure the worker, image registration and chained recovery accept a destination with no new folder.

- Label the input **New image folder (optional)**. Leave it empty to use the selected folder. Trim whitespace once. Keep the optional start time independent. Typing a name creates that child only when the job starts.
- Use one resolved destination for preview, queue, scheduled start, resume, map, library, extraction and report. Never append an empty path element. Derive a meaningful image label from the source and a distinct recovery folder name even when the new folder field is empty.
- Check for an existing image, map, reserved destination and unrelated partial work before starting. Never overwrite, silently redirect or reuse another job's partial image. Show the exact conflict and offer an available sibling name or a new folder. Recheck atomically at job start and publication. Resume the matching partial job only.
- Exercise the selected dataset root and a nested folder with spaces. Include two jobs targeting the same name, a stopped partial image, both engines, scheduled use and the real browser submit button. Compare the preview with the final path on disk and verify the image opens after releasing the drive.

### R3-21 | Stopped and release unconfirmed

The two screenshots show 489 MiB with ddrescue and 17.3 GiB with Xel Reader. Both show a release warning alongside zero read errors. Neither establishes a damaged disk or proves that the drive was released.

Trace cancellation, in-flight reads, child exit, descriptor closure and the final acknowledgement separately. The current imaging cleanup can replace an earlier failure with a release warning. Retain both causes. Let cancellation stop the next read while the control connection completes cleanup. Reconcile a lost acknowledgement against the same source generation and worker. Never invent a successful release. Close only the affected job's handles and leave another drive running. Show **Stopping**, **Stopped, drive released**, or **Stopped, checking drive release** with a specific recovery action when needed. A stopped job must stop displaying an active copying stage or ETA. Retain its last progress, partial work and report.

## 5. Engineering decisions

### Recovery before version changes

[Installer menu](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/deployment/truenas/__main__.py) · [Version switching and recovery](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/deployment/truenas/manager.py#L656) · [Reinstall](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/deployment/truenas/reinstall.py) · [Method changes](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/deployment/truenas/transition.py)

The failing C path can skip the stop when the recorded current and restore versions are equal. The disk switch still requires a stopped VM. A pending record then makes Update and Remove reject the installation. This sequence was reproduced on a simulated server. The first event that left the real server pending remains unknown.

1. Before routing maintenance, reconcile the receipt, previous backup, pending targets, actual attached disks, app state, VM identity, services and surviving storage. Show what was found and what setup will do. Give Check and repair, Update, Remove and Clean reinstall a shared recovery entry. Never infer ownership from a name alone.
2. Finish or safely pause work and confirm release before changing devices. If the correct VM already has the desired disk set, avoid an unnecessary switch. Otherwise request a graceful stop and confirm it is stopped even when the two version labels match. Prevent an automatic restart during the change. Recover a partially switched disk set using its recorded versions. If shutdown fails, leave the disks alone, restore the prior startup setting where safe and show a useful retry action.
3. Save durable before and after checkpoints. Re-read state after a lost reply. Resume the user's chosen operation without recursive repair or a second setup launch. Handle missing app, VM, D+ helper and stale startup entry separately. Reuse an existing Xel dataset and its recorded owner on each pool. Where evidence conflicts, name the exact mismatch and keep both copies.
4. For option 6 stage fresh software, preserve surviving private state and reconnect destinations. Verify reachability, database integrity, source services, history and archive bindings before committing. Preserve offline destinations as offline. Restore the last working setup on failure. Option 5 removes only Xel runtime components and leaves user data intact. Previously erased files require a surviving copy.
5. Check interruption before and after the switch, repeated retries, helper contention, reboot and rollback. Prove successful recovery from both reported errors without manually editing receipts, deleting shares or force-stopping the VM.

### Transfer pipeline

- Retain small structured control messages. Negotiate a versioned binary data frame with operation ID, source generation, offset, length and read status. Handle split replies, cancellation and release independently. Move the actual bytes without text conversion. Test mixed-version upgrade and rollback. Keep the existing source ownership, kernel write protection, identity checks and damaged-sector behavior.
- Keep a sequential reader per drive. Use reusable buffers, bounded by available memory and active jobs, to overlap the next read with ordered checksum processing and the previous write. Slow destinations must slow producers without dropping data. With ddrescue, honor its requested offsets, retry decisions and map checkpoints. Do not speculate across failing regions.
- Keep verification independent. Count a block as written only after its successful write. Flush and read back output, verify the expected bytes and retain the image manifest for browsing. Avoid a redundant indexing pass. Keep queued bytes, written bytes, verified bytes and missing ranges distinct. Preserve sparse files, Unicode names, empty files, nesting, timestamps and non-overwrite behavior.
- Use one live shared speed budget across both providers for a given installation. A blank rate incurs no artificial wait. Propagate changes promptly. Preserve priority, user-selected concurrency, pause, stop, schedule, continuation and large-file support. Do not introduce disk-size, image-size, file-count or artificial CPU/RAM limits.
- For small files measure enumeration, parser requests, metadata operations and flush time separately. Reuse validated handles and batch bookkeeping without acknowledging unverified data. Persist restart checkpoints. Never gain speed by disabling verification or concealing failed files.

### Combined mode and storage

The existing method switch transfers state and stops one method. Running two complete installations would risk competing catalogs, duplicate service ownership and conflicting job controls. Use the D+ app as the single scheduler and catalog owner in Combined. Run the card VM as a reader, with no second public portal or independently writable library. Only the host app opens destination files. Preserve the C-only path and D+-only behavior.

1. Associate each device with its provider, physical controller, stable media evidence and connection generation. Exclude the passed-through controller from host discovery even while the VM restarts. Do not deduplicate on model or capacity. Prevent double ownership, accidental resume on a replacement and access to system or pool disks.
2. Route browsing, preview, copying, imaging, direct recovery, image-first recovery and release to the selected source. Share destination reservations and resource accounting. One source disconnecting must not stall the other. When a helper restarts, refresh only its own connections.
3. Move the catalog once through a staged consistent snapshot. Include SQLite journals as required, job records, maps, labels and settings. Preserve image identity across SMB and direct dataset paths. Keep one authoritative writable state. Reconcile newer jobs on rollback and never replace them blindly with an older snapshot.
4. Show the app and guest resource allocations separately in Combined. Preserve the user's transfer and speed preferences, avoid double-counting host capacity and verify changes against the actual OS allocation. A D+-only installation remains VM-free.
5. Remove `seal` from the [private C mount](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/deployment/truenas/guest.py#L82), including additional destinations and reconnects. Retain SMB 3.1.1 and server negotiation. Confirm the effective connection state rather than inferring it from a setting. If the server requires encryption, honor it and show why. No global SMB edits. Compare direct dataset access using the same verification and data. A permanent replacement for standalone C requires evidence of benefit and equivalent behavior. Document the result even if the existing path wins.

[Linux CIFS mount options](https://man7.org/linux/man-pages/man8/mount.smb3.8.html) · [TrueNAS 25.10 SMB policy](https://api.truenas.com/v25.10/api_methods_smb.config.html)

## 6. Reduced testing and delivery

**Two full installed journeys, one short Combined extension, one candidate, one report.** Prepare small disposable sources and known hashes once. Reuse snapshots. Keep tests outside the normal user workflow.

| Check | Evidence to collect |
|---|---|
| C, once | Reproduce the running-VM pending failure. Recover using option 6 with both pools and old history, then exercise the common journey on emulated card sources and a disposable SMB target. |
| D+, once | Fresh install without a VM. Exercise the common journey with the packaged helper and direct datasets. Reuse the end snapshot to verify removal, reinstallation and retained helper preferences. |
| Combined extension | Reuse the installed snapshots. Add the second source, run simultaneous jobs, swap roles, interrupt one, reconnect the other, reboot and return to each standalone mode. Record overlap and independent verified outputs. Include an actual guest-to-host read. |
| Focused checks | Use targeted fixtures for missing VM/app/share, stale startup records, partial disk switch, host restart, failed update, identity conflicts, pool outages, insufficient space, protocol interruption, large offsets, Unicode, deep folders and damaged reads. No repeated full journeys for individual fixes. |

**Common journey.** Open directly from TrueNAS, including a library deep link during startup. Browse an old image and a live drive separately. Reconnect Trial and discover another pool. Cancel a copy, then copy selected nested files to a new folder and change the default mid-job. Verify paths and byte counts. Run import and imaging together from two sources. Disconnect one and resume it. Check real GNU ddrescue with a disposable read fault and verify a healthy image independently. Release the original, browse and extract from the image. Recover known deleted files from both sources. Verify listing removal, re-registration and image-only deletion. Preserve recovered files. Exercise blank image folders, Stop, release and history cleanup. Capture desktop and phone screenshots, keyboard use, themes, resources and reports during these journeys.

**Performance comparisons.** Use one matched before/after set per standalone method, then reuse the Combined extension for simultaneous throughput. Compare large sequential copying, small files, both imaging engines, write phase, verification and total time. Hold fixtures, destination, CPU, RAM, verification and rate settings constant. Isolate encryption by comparing the same C binary build on the same SMB endpoint with and without the forced request. If both connections encrypt, state that the comparison could not isolate encryption. Record contention and cache conditions. Repeat only inconclusive or regressed measurements. Report overhead and any remaining bottleneck. A faster progress bar, skipped work or an improvement measured only in a mock cannot establish release performance.

**Closure.** Focus checks on changed paths, consolidate one independent review and run required GitHub checks once for the candidate. Verify the independently downloaded ZIP, hash, contents and installer revision. Recheck affected paths if release bytes change. Report queue, test and build times separately. Skip benchmark loops, repeated full suites, scheduled checks and mandatory physical qualification. Leave missing evidence open. Clearly separate installed software tests, simulated host operations and physical results.

### Audit against the 14 rules

| Rules | Required evidence before delivery |
|---|---|
| 1 and 2 | Compare modes, controls and permissions against the baseline. Record any new restriction, authentication or loss of access and its explicit approval. |
| 3 and 4 | Demonstrate direct operation and recovery with plain instructions. Distinguish verified platform constraints from defaults and untested assumptions. |
| 5 and 6 | Show requested and actual resources, operation without artificial ceilings and no laboratory steps in setup. |
| 7 and 8 | Preserve sources, files, recovery state and verification. Record the disclosed SMB, combined-access, shared-history and restart effects before implementation. |
| 9 and 10 | Attach installed workflow results and accurate failure evidence. Label simulation and partially verified behavior. |
| 11 and 12 | Preserve every prior requirement unless superseded. Track Combined as the explicit change to F01 and the three new screenshot repairs as R3-19 through R3-21. |
| 13 and 14 | Publish every deviation, the final method-by-method matrix and a short installation and recovery guide that Xel can follow independently. |

**Future release package.** One offline TrueNAS 25.10 setup ZIP with fresh setup, update, repair, rollback, method selection and data-preserving clean reinstall. Include a checksum, updated README, actual installed screenshots, simple upgrade steps and a troubleshooting section covering the exact reported errors. Update the cumulative requirements, repair registers, roadmap and next action on main during implementation. Do not claim a physical speed, verified USB throughput or successful provisioning on the owner's server without direct evidence.
