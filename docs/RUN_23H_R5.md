# Run 23H-R5 | Explorer, recovery and resources

**TrueNAS 25.10 · C, D+ and Combined · 1 January 2027**

[Setup](TRUENAS.md) · [Screenshots](screenshots/run23hr5/README.md) · [Controls](RUN_23H_R5_CONTROLS.md) · [App revision](https://github.com/ManethonSega/Xel-USB-Importer/tree/8ed2291d62be01c89c4c589835f5090febc29f99) · [Build and installed checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287116)

> Historical record for the first 29 items. Use the [current 32-item audit and package](R5_ACCEPTANCE.md) for the latest delivery.

## Earlier decision

The software audit covers the 29 requirements below in C, D+ and Combined. It combines browser actions, byte comparisons, failure tests and installation checks. The table identifies where a software service or drive was simulated. The earlier [R4 resume rules](RUN_23H_R4.md), [R3 workflows](RUN_23H_R3.md) and [original functionality](RUN_23H_RESULTS.md) still apply. Physical performance was excluded by request.

**Superseded archive** [Xel-USB-Importer-TrueNAS-25.10-Setup.zip](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287116/artifacts/18399489224) (671,414,607 bytes). Sign in to GitHub if prompted. SHA-256 `235fc58c04e4a199458bd8e289dbaca6cc0c5021e0756243a6669e7c3c28afde`.

The [download job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287116/job/164546268167) and independent reassembly from 15 parts produced the same digest. The archive passed its checksum and offline verification. The command matches the installer size and hash. Both **Open me first.html** and **TRUENAS.md** now contain R5 instructions. Nine installer modules, 19 changed application files and the native reader matched. [Verification output](evidence/run23hr5/legacy-setup.txt) · [Included instructions](screenshots/run23hr5/R5-guide.png). Use both the installer and the command from this ZIP.

**Data and permissions.** No new host privilege, external service, system dependency, setup approval or operator qualification. Xel adds private SQLite tables for sessions and results. Retain Xel’s private state as well as images and destination folders. Named snapshots can retain file contents and take significant space. Unsaved scans can also accumulate. Keep the service on a trusted network. Removing an image listing, deleting an image and hiding transfer history have different effects.

## Follow-up on requirement 23

The earlier review left Stop at checkpoint and Retry recovery chain without three-mode browser evidence. Both paths now have [repeatable tests](../tests/lab_r5_legacy.py) and [observed outcomes](evidence/run23hr5/legacy-browser.txt). The reader pause and the failed handoff were injected. Xel handled the actual checkpoint, job creation, selection, reads and writes in the disposable workspace. No controller was unplugged. This complements the existing managed Transfers resume and installed virtual USB tests.

The follow-up also found a stale theme label and accessibility state in the Image library. Both controls now indicate the action available after a switch or reload. The same application revision is included in all three installations. There are no new permissions, operator steps or resource limits.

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
| 23 | Map controls, dialogs and job actions and verify complete workflows. | [Control checks](RUN_23H_R5_CONTROLS.md) and [initial browser log](evidence/run23hr5/corrective-browser.txt), followed by [legacy checks in all three modes](evidence/run23hr5/legacy-browser.txt). Includes success, refusal, cancellation, retry and persisted effects. |
| 24 | Named image snapshots preserve records, selection, filter, findings and required detached payloads. | Recovery, audit. Multiple lists preserve different filters. |
| 25 | Reopen a paged result list after restart and check its source again. | Native, Recovery. Blocked re-scan in test. Missing and changed sources refused. |
| 26 | Measure time, CPU, throughput, read and write waits and verification. | [Paired comparisons and delay trials](evidence/run23hr5/corrective-perf.txt) include process CPU, read, write wait and verification. See measurements below. |
| 27 | Use independent work where available, including catalog hashing, independent previews, verification, transfer and recovery. | Bounded image workers, independent previews, catalog hashing and recovery scheduling. Copy and recovery output overlap writes with reading and hashing. Additional hashing and read-back queues removed on these paths. |
| 28 | Overlap ordered USB reads, hashing and output. Verify independent image chunks in parallel and retain GNU ddrescue ordering and maps. | Parallel, continuation and managed. Damaged-drive behavior was exercised with disposable media. |
| 29 | Share sequential windows between signature detection and PhotoRec where supported. Merge and checkpoint results per method. | Scheduling and audit. Native stages requiring exclusive execution remain serialized. See packaged tests below. |

## Test evidence

- **Explorer.** [API tests](../tests/test_r5_explorer.py), [browser](../tests/lab_r5_explorer.py) and [Chromium log](evidence/run23hr5/browser.txt). Each mode used a generated hybrid ISO. Opening the parent did not read the known child directory. Image copying worked after removing the simulated USB drive. Navigation stayed on Explorer when entering a destination. Folder creation and explicitly changing the default worked.
- **Recovery.** [API](../tests/test_r5_recovery.py), [Chromium](../tests/lab_r5_recovery.py), [extra control exercise](../tests/lab_r5_controls.py) and [audit](../tests/test_r5_audit.py). C, D+ and Combined used disposable inputs with simulated device inventory. Delayed the first inventory beyond a poll, scanned, previewed a PDF across a block boundary, saved the selection, reloaded, reopened and recovered matching bytes. Also tested preview, selection, filtering, one-row pages, recent scans, manual signature start, Stop, Resume, folder navigation, duplicate export and narrow screens. Live access used an injected reader. No original drives were attached.
- **Native.** [FAT16 journey](../tests/lab_r5_native_reopen.py) and [observations](evidence/run23hr5/fat16.txt). Used a Linux TSK reader from the R5 runtime with a generated MBR disk. Explorer found DOCS/HELLO.TXT. Fast found the deleted text. Advanced added the PDF and PNG. After restarting the app, loading the list and fetching results took **28.5 ms in C, 66.3 ms in D+ and 255.8 ms in Combined**. These are individual local API observations for three matches. Opening the volume and its subfolder initially took 6.78, 8.27 and 8.51 seconds respectively in this environment. The exact deleted text bytes were recovered with the signature scanner forced to fail if rerun. The entire source still matched.
- **Method boundaries.** ext4 Unearth and lost FAT16 layout inspection require a saved image. Automatic lost partition search is a fallback when there is no readable volume. PhotoRec requires a compatible runtime and sector size. Free-space inspection depends on a supported FAT16 layout. The first local timing test used a substitute for PhotoRec. The packaged test below ran the real tools.
- **Resources.** [Tests](../tests/test_r5_resources.py) verified controller input, stale plans, topology preservation, explicit resize, active previews, Combined and insufficient memory. [Browser checks](../deployment/truenas/capture.py) used a simulated controller at 1280 and 390 pixels and an HTTPS portal. 10 resource checks and 42 related installer and API checks passed locally.
- **Parallel and continuation.** [Pipeline tests](../tests/test_r5_parallel.py), [interrupted images](../tests/r4_resume.py), [checkpoint tests](../tests/test_r4_checkpoints.py) and [GNU rescue](../tests/test_managed_rescue.py). Tested independent preview admission, memory pressure, interrupted reads, failed writes, corrupt read-back and byte equality. The original 2 MiB partial grew in place into the expected 5 MiB file through C, D+ and both Combined provider paths. The original job and map remain essential. Earlier sibling removal tests are retained in the regression suite.
- **Managed.** [Full three-mode walkthrough](../tests/lab_23hr_browser.py) used HTTPS, simulated readers and disposable storage. Verified history undo, cancellation, live browse, image browse after disconnection, GNU imaging, delete-image-only with sibling data and map preserved, blank destination and stopped image resume. In each mode the **Image first, then recover** action produced a byte-identical image on Trial and the original deleted text in a separate sibling directory. Each mode also passed queue promotion, pause, resume, revocation during work and destination permission loss. [Drive actions](../tests/lab_r5_drive_actions.py) also checked recovery routing, job cancellation before confirmation, reopening a released drive, labels, filters and downloads across all modes.
- **Packaged native recovery.** [The shared Linux runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287116/job/164546268158) ran [these cases](../tests/lab_r5_packaged.py) under each of C, D+ and Combined. Fast found the deleted text record. Manual signature, PhotoRec, FAT16 free space and Advanced searches ran. Three methods agreed on one PNG in Advanced. Reopened results exported the exact expected PNG. A disk without the original partition table passed manual and automatic lost FAT16 detection. On a generated ext4 volume, the lab created and deleted a file before opening the image. Manual and automatic searches ran. A separate reference-assisted scan checked the candidate digest and exported deleted.txt byte for byte. The input bytes remained unchanged.
- **Release.** [892 regressions](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287116/job/164543761479), [format and preview](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287101), [guest, ZFS and CIFS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287053), [update and method switching](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287116/job/164543761908), [packaged D+](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287116/job/164546268158) and [C and Combined](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53136287116/job/164546268137) passed. The optional independent archive load job was skipped. In the boot lab Combined completed simultaneous copy and imaging in both provider assignments. The local corrective group passed 35 checks, including three [new focused guards](../tests/test_r5_corrective.py). Counts overlap. Later evidence and additional browser tests do not alter the packaged app.

## Corrective measurements

[Comparison script](../tests/lab_r5_compare.py) · [All measured summaries and delay samples](evidence/run23hr5/corrective-perf.txt)

Five alternating 48 MiB trials per revision used the same generated input with digest, length and read-back checks. The original R5 baseline was `d90d372e74e7`. Times are independent medians. The image scheduler was unchanged, so the movement in that control shows why these numbers cannot predict hardware speed.

| Path | Original MiB/s | Corrected MiB/s | Original CPU seconds | Corrected CPU seconds |
| --- | ---: | ---: | ---: | ---: |
| Copy | 68.7 | 115.4 | 0.681 | 0.393 |
| Recovery output | 111.3 | 152.6 | 0.669 | 0.347 |
| Imaging control | 65.7 | 97.5 | 0.950 | 0.843 |

With 64 MiB inputs and injected delays, medians for one and four available lanes were 72.5 and 72.0 MiB/s for copy, 39.2 and 71.6 for recovery output, 34.9 and 55.6 for imaging. Under competing browser and unpacking work the same recovery comparison went the other way, 22.0 and 17.3 MiB/s. Those measurements compare CPU allowances on the corrected version. They are separate from the revision comparison. All output bytes matched. Additional workers are useful for independent work. They cannot shorten every sequential read or eliminate storage contention.

## Earlier R5 measurements retained for comparison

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
- After the original release, the audit found that the D+ private recovery mount omitted sizing required by the native worker and the bundled ext4 tool was not enabled in the managed runtime. The corrected configuration uses the existing 256 MiB and 2,048 inode scratch limits and activates the pinned tool. A missing native dependency now fails the package exercise.
- The deleted-record scan now inspects volume roots before searching records, avoiding a redundant full tree walk. Free-space and ext4 paths retain the inventory they need. The signature reader skips empty windows only when boundary and unfinished file handling allow it. The crossing test preserves the expected file.
- The queue test exposed a brittle test assumption. Pause can be acknowledged after another chunk. The assertion now measures the retained file before resuming, checks its identity and verifies every final byte. Cancelling an active grant left no published output or automatic restart. Removing destination access denied the copy, and restoring access permitted it.
- Rechecked packaging independently because the earlier archive shipped old instructions despite a current version marker. Opened the new HTML in Chromium and compared both files with source. Keep the private server on a trusted network. No production NAS was changed. The audit covers the listed software cases. Physical devices, every possible combination of damaged filesystems and controller resets remain outside the tests.
