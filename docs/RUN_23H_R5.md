# Run 23H-R5 | Explorer, recovery and resources

**TrueNAS 25.10 · C, D+ and Combined · 1 January 2027**

[Setup](TRUENAS.md) · [Screenshots](screenshots/run23hr5/README.md) · [Controls](RUN_23H_R5_CONTROLS.md) · [App revision](https://github.com/ManethonSega/Xel-USB-Importer/tree/d90d372e74e768928a43868e410d2585f5f352e2) · [Build and installed checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848580)

## Decision

The release contains changes for all 29 R5 items. The register distinguishes demonstrated software behavior from missing evidence. Exhaustive control coverage, all native method combinations and hardware performance remain open. Keep the [R4 resume rules](RUN_23H_R4.md), [R3 workflows](RUN_23H_R3.md) and [original functionality](RUN_23H_RESULTS.md). This register covers R5 only. It does not change older hardware or strict acceptance decisions.

**Artifact.** [Xel-USB-Importer-TrueNAS-25.10-Setup.zip](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848580/artifacts/18396716176) contains 671,381,855 bytes. The [GitHub download](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848580/job/164514543718) and the independently reassembled copy matched SHA-256 `aac42818752b95c9c6f5942b2604287bd38983576047bed1d5b1c5045efa603c`. The launcher, guide and installer agree on the payload. Offline verification passed. All nine installer modules, 18 application and UI files, and the native filesystem reader were compared with the source or tested binary. The installer SHA-256 is `088dda0211f6732d733db5a80a02bc17d41e631bcae4491114c85d7a57c97b73`. The ZIP contains the R4-era TRUENAS.md instructions from the build revision. Follow the [updated guide](TRUENAS.md) for R5 navigation.

**Data and permissions.** No new host privilege, external service, system dependency, setup approval or operator qualification. Xel adds private SQLite tables for sessions and results. Retain Xel’s private state as well as images and destination folders. Named snapshots can retain file contents and take significant space. Unsaved scans can also accumulate. Keep the service on a trusted network. Removing an image listing, deleting an image and hiding transfer history have different effects.

## Register of the 29 requirements

References below point to the checks and scope in the next section. A software pass applies to the tested cases. The controls and performance sections state what has yet to be demonstrated.

| ID | Delivered behavior | Evidence and limits |
| --- | --- | --- |
| 01 | Saved images load the selected folder and can open the first readable volume. | Explorer, native. Full searches can still be expensive. |
| 02 | USB browsing requests folder metadata without recursively entering unrelated directories. | Explorer. ISO read trace and TSK folder request. |
| 03 | The image tree and ordinary Browse link open File explorer. Image library retains management and legacy tools. | Explorer, managed. |
| 04 | Copy to… and Copy selected both review storage and allow a new or existing folder before submission. | Explorer, managed. Exact file, cancel, empty folder and collision checks. |
| 05 | Authorized destination folders and ordinary files open in Explorer. | Explorer. Link escape refused, file preview and contents checked. |
| 06 | Manage storage pools, create a folder, refresh and explicitly use a location for new transfers. Browsing leaves the default intact. | Explorer. Provisioning tested through simulated controls only. |
| 07 | Recovery strategies, tool help, destination effects, restart and retry messages explain the actions. | [Control map](RUN_23H_R5_CONTROLS.md), browser screenshots. |
| 08 | Optional fields start empty. Missing values no longer stringify as “null” in the affected forms. | Browser and form review. |
| 09 | Build paths from one root and relative components. Legitimate repeated components are preserved. | Explorer, Recovery, managed. |
| 10 | Admit independent previews within resource availability. Explain contention and retry transient waits. | Parallel checks. Protected same-source access still applies. |
| 11 | Preview a restart, wait for work to drain and return to the requested URL. | Resources. Portal restored query and fragment with simulated service. |
| 12 | Preserve manual sockets, cores and threads on memory-only changes. Preview CPU growth separately. | Resources. Includes 1 × 8 × 16. |
| 13 | Explicit grow and shrink of the card VM. App limit controls remain separate. | Resources. C and Combined only. D+ has no such VM. |
| 14 | Distinguish host capacity, VM resources, applied app limits and live usage. | Resources, phone and desktop. |
| 15 | Choose live USB or saved image on Deleted-file recovery. Find deleted files selects Fast and Recover deleted files selects Advanced. | Recovery, live API, route review. |
| 16 | Fast searches supported deleted records and keeps recoverable path information. | Native. The first deleted FAT character was no longer present, shown as an underscore. |
| 17 | Advanced inventories volumes, considers deleted records, ext4 metadata, missing FAT16 partitions, eligible FAT16 free space and whole-source searches. | Native, scheduling. See method boundaries below. |
| 18 | Methods and scan details gives reasons and retains manual tools, recent scans, saved lists and hex preview. | Recovery and additional controls. |
| 19 | Group candidates with a matching digest, retain alternate findings and flag uncertain contents. | Scheduling and audit. Entries without proof of equal bytes can stay separate. |
| 20 | Filter, page, preview, switch to hex, select a folder or matches and keep selections when filtering. | Recovery, additional controls. |
| 21 | Navigate a writable destination, create a child or use the open folder and review the path on the same page. | Recovery, additional controls. |
| 22 | Recover only selected records and show progress, skips and final state in place. | Native and Recovery. Actual output bytes, retry and unchanged source. |
| 23 | Map controls, dialogs and job actions and verify complete workflows. | **Partial evidence.** See [controls](RUN_23H_R5_CONTROLS.md). No exhaustive all-mode interaction record for every conditional legacy control. |
| 24 | Named image snapshots preserve records, selection, filter, findings and required detached payloads. | Recovery, audit. Multiple lists preserve different filters. |
| 25 | Reopen a paged result list after restart and check its source again. | Native, Recovery. Blocked re-scan in test. Missing and changed sources refused. |
| 26 | Measure time, CPU, throughput, read and write waits and verification. | **Mixed results.** Comparisons below are local. Physical bottlenecks are unmeasured. |
| 27 | Use independent work where available, including catalog hashing, independent previews, verification, transfer and recovery. | **Partial performance evidence.** Transfer read-ahead adapts to pressure and stalls. Other stages use capacity checks. No global optimum established. |
| 28 | Overlap ordered USB reads, hashing and output. Verify independent image chunks in parallel and retain GNU ddrescue ordering and maps. | Parallel, continuation and managed. Damaged-drive behavior was exercised with disposable media. |
| 29 | Share sequential windows between signature detection and PhotoRec where supported. Merge and checkpoint results per method. | Scheduling and audit. Native stages requiring exclusive execution remain serialized. Physical speedup unproven. |

## Test evidence

- **Explorer.** [API tests](../tests/test_r5_explorer.py), [browser](../tests/lab_r5_explorer.py) and [Chromium log](evidence/run23hr5/browser.txt). Each mode used a generated hybrid ISO. Opening the parent did not read the known child directory. Image copying worked after removing the simulated USB drive. Navigation stayed on Explorer when entering a destination. Folder creation and explicitly changing the default worked.
- **Recovery.** [API](../tests/test_r5_recovery.py), [Chromium](../tests/lab_r5_recovery.py), [extra control exercise](../tests/lab_r5_controls.py) and [audit](../tests/test_r5_audit.py). C, D+ and Combined used disposable inputs with simulated device inventory. Delayed the first inventory beyond a poll, scanned, previewed a PDF across a block boundary, saved the selection, reloaded, reopened and recovered matching bytes. Also tested preview, selection, filtering, one-row pages, recent scans, manual signature start, Stop, Resume, folder navigation, duplicate export and narrow screens. Live access used an injected reader. No original drives were attached.
- **Native.** [FAT16 journey](../tests/lab_r5_native_reopen.py) and [observations](evidence/run23hr5/fat16.txt). Used a Linux TSK reader from the R5 runtime with a generated MBR disk. Explorer found DOCS/HELLO.TXT. Fast found the deleted text. Advanced added the PDF and PNG. After restarting the app, loading the list and fetching results took **28.5 ms in C, 66.3 ms in D+ and 255.8 ms in Combined**. These are individual local API observations for three matches. Opening the volume and its subfolder initially took 6.78, 8.27 and 8.51 seconds respectively in this environment. The exact deleted text bytes were recovered with the signature scanner forced to fail if rerun. The entire source still matched.
- **Method boundaries.** ext4 Unearth and lost FAT16 layout inspection require a saved image. Automatic lost partition search is a fallback when there is no readable volume. PhotoRec requires a compatible runtime and sector size. Free-space inspection depends on a supported FAT16 layout. The local native test had TSK but lacked the private PhotoRec runtime. The scheduling test used a substitute for that stage. This does not establish all native method combinations on a multi-volume physical source.
- **Resources.** [Tests](../tests/test_r5_resources.py) verified controller input, stale plans, topology preservation, explicit resize, active previews, Combined and insufficient memory. [Browser checks](../deployment/truenas/capture.py) used a simulated controller at 1280 and 390 pixels and an HTTPS portal. 10 resource checks and 42 related installer and API checks passed locally.
- **Parallel and continuation.** [Pipeline tests](../tests/test_r5_parallel.py), [interrupted images](../tests/r4_resume.py), [checkpoint tests](../tests/test_r4_checkpoints.py) and [GNU rescue](../tests/test_managed_rescue.py). Tested independent preview admission, memory pressure, interrupted reads, failed writes, corrupt read-back and byte equality. The original 2 MiB partial grew in place into the expected 5 MiB file through C, D+ and both Combined provider paths. The original job and map remain essential. Earlier sibling removal tests are retained in the regression suite.
- **Managed.** [Full C and D+ walkthrough](../tests/lab_23hr_browser.py) used HTTPS, simulated readers and disposable storage. Verified history undo, cancellation, live browse, image browse after disconnection, GNU imaging, delete-image-only with sibling data and map preserved, blank destination and stopped image resume. Combined was exercised separately by the R5 browser and API cases. [Drive actions](../tests/lab_r5_drive_actions.py) also checked recovery routing, job cancellation before confirmation, reopening a released drive, labels, filters and downloads across all modes.
- **Release.** 49 focused local tests passed together. [GitHub regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848580/job/164511214109) passed 889 tests. [Browser](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848520), [format checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848586) and [guest, ZFS and CIFS lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848606) passed. The reduced workflow omits the independent development archive reload and extended labs. Those skips do not count as passes. The [installed C and Combined job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848580/job/164514543634) passed four UEFI boots, an IP change without restarting the VM or portal, concurrent Combined copy and imaging in both provider directions, exact output and reload. The [installed D+ job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848580/job/164514543744) passed emulated drive reads, parallel copying, recovery, verified imaging and restart. See the [package comparison](evidence/run23hr5/installer.txt).

## Performance measurements

The following three comparisons use different workloads. Do not combine them into one speed estimate.

1. For 21 directory trials on a generated ISO, the median fell from 4.325 ms with a full inventory to 0.302 ms with folder lookup. Read calls went from 275 to 12 and requested bytes from 52,774 to 42,514. This isolates parser work. Native process startup, SMB round trips and a physical disk can dominate elapsed time.
2. [Two R4 and R5 comparisons](evidence/run23hr5/r4-r5.txt) used 48 MiB sources and three alternating trials per version. Fields are elapsed seconds, process CPU seconds, MiB/s, input MiB/s during reads, writer wait seconds and read-back seconds. The median image rates increased from 15.0 to 25.7 and from 53.5 to 126.2 MiB/s. Copy results diverged, 77.1 to 55.0 and 89.8 to 160.7. Recovery output fell from 21.5 to 19.9 and from 101.3 to 44.8. The shared runner varied substantially.
3. [One versus four available CPU lanes](../tests/lab_r5_throughput.py) on R5. The 64 MiB input used artificial 10 ms reads and 8 ms writes, three trials each. One lane still permits ordered asynchronous writes. All bytes matched. See [raw values](evidence/run23hr5/delayed-io.txt) and [48 MiB without delays](evidence/run23hr5/memory.txt). Each column reports its own median.

| Operation | Lanes | Elapsed s | Process CPU s | MiB/s | Read s | Writer wait s | Verify s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Image | 1 | 1.018 | 0.427 | 62.9 | 0.700 | 0.095 | 0.215 |
| Image | 4 | 0.974 | 0.743 | 65.7 | 0.666 | 0.033 | 0.277 |
| Copy | 1 | 1.100 | 0.525 | 58.2 | 0.691 | 0.107 | 0.134 |
| Copy | 4 | 1.160 | 1.194 | 55.2 | 0.706 | 0.121 | 0.184 |
| Recovery output | 1 | 1.101 | 0.542 | 58.1 | 0.675 | 0.058 | 0.116 |
| Recovery output | 4 | 1.093 | 0.791 | 58.6 | 0.686 | 0.181 | 0.188 |

[Method scheduling](evidence/run23hr5/method-scheduling.txt) compared 8 MiB inputs with CPU allowance 1 and 4 in each mode. The substitute native worker hashed the window and returned the known PDF. Each result had one confirmed file with two method labels. Columns after the mode give CPU allowance, elapsed seconds, CPU seconds and MiB/s. These timings show no consistent gain and do not estimate PhotoRec performance. The image checks preserve a sequential source and ordered checksum. Higher concurrency can cost more CPU and increase elapsed time on small or memory-backed files.

## Open-ended audit and corrections

The review covered user intent, unexpected navigation, stalled readiness, unsupported tool combinations, data identity, disconnects, extra writes, unsafe paths, previous scans, cancellation, resource contention, packaging and actual export bytes. The parent review used the reduced [execution protocol](RUN_EXECUTION_PROTOCOL.md). Source tracing, design review, focused regression, browser journeys, independent review, resource analysis, release verification and documentation were applied across this single run.

- Initial tests failed on the earlier release because the new API and VM behavior were missing. The first build then exposed a missing package inventory entry for Explorer and Recovery. The manifest was corrected and the regression suite rerun.
- A slow first inventory let a background refresh mark navigation ready before a source existed. The corrected browser waits for inventory. All three methods passed with a delayed first request.
- An earlier snapshot could change when another name was saved. New snapshots retain earlier filters and selection. Tests also reject mutation in place and preserve disconnected results.
- The review corrected PhotoRec checkpoint gaps, data spanning scan windows, duplicate method evidence, stopped task release, exports to an existing folder and image deletion during use. The API tests cover selected examples. A native operation already in progress may take time to reach a cancellation point.
- Local native tests first lacked the required reader libraries. Supplying the runtime reader and matching dependencies cleared the failure. No installed runtime checks were removed.
- The setup is for a private server. No NAS was changed. Physical installation, card hotplug under load, full device-specific button coverage, and hardware performance at terabyte scale remain unverified. Keep original media and partials intact.
