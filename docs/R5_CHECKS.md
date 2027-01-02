# Run 23H-R5 | 2 January 2027

[Current recovery behavior and test evidence](R5_RECOVERY_FIXES.md) · [Current installer](../README.md#truenas-2510)

The original evidence below applies to the builds named in each section.

[Install or update](TRUENAS.md) · [Screenshots](screenshots/run23hr5/README.md) · [Application 0ff7b97](https://github.com/ManethonSega/Xel-USB-Importer/tree/0ff7b97f8c9cd99390e0ce90505ccfbe4ac87616) · [Original register](R5_ACCEPTANCE.md)

## Two failures the original button audit missed

| What happened | Cause | Correction and check |
| --- | --- | --- |
| The destination selector said Archive. The folder list still showed Wrong from the second pool. | A command lock dropped the next change while the first read was pending. The same lock affected rapid changes to result filters. | [Recovery test](../tests/lab_r5_recovery_races.py) holds the second pool's response, switches back, then releases the old response. The final path stays Archive/Right. Only one export is submitted. The exported PDF matches the known bytes. No file appears in the second pool. A rapid size filter change displays the last result. |
| After standard USB was turned off, an earlier inventory could still show it on. The next click could send the wrong command. | The poll started before the change. It completed after the helper had acknowledged it. | [USB test](../tests/lab_r5_helper_race.py) delays a real inventory response past each acknowledgement. D+ and Combined send one off and one on command. The inventory is read again. C has no standard-port toggle. |

The initial failures are reproducible against the preceding versions. The first was seen with the second pool response arriving during the switch. The second was seen during the ordinary drive test, then isolated with deliberately delayed responses. Returning an obsolete error also leaves the correct recovery folder in place. A refused USB change restores the prior checkbox and displays the reason. The changes do not adjust VM settings, source permissions, speed limits or data formats.

## How to read the results

A pass covers the stated software scenario. The columns count only applicable checks. Standalone D+ uses no dedicated-card VM. The three VM-only items are inapplicable there. Combined exercises the dedicated and standard USB paths. Saved images use the shared catalog. Tests use disposable sources, real output files and controlled failure cases. A simulated TrueNAS control service exercises the settings interface and rollback logic. The separate installed guest and powered-off client tests exercise real virtual machines.

[Local outcomes](evidence/run23hr5/january-local.txt) · [Control checklist](evidence/run23hr5/january-buttons.tsv) · [Browser events](evidence/run23hr5/january-clicks.tsv) · [Package and VM checks](evidence/run23hr5/january-package.txt)

| R5 | What was verified | C | D+ | Combined |
| --- | --- | --- | --- | --- |
| 01 | Open an image folder and preview known bytes without reading the whole tree. | Pass | Pass | Pass |
| 02 | Request a USB directory and exclude unrelated descendants from the measured reads. | Pass | Pass | Pass |
| 03 | Open saved content in Explorer and retain library management separately. | Pass | Pass | Pass |
| 04 | Select, cancel, choose a folder and copy existing files. Compare source and output. | Pass | Pass | Pass |
| 05 | Inspect files and folders inside granted destinations. Reject invalid access. | Pass | Pass | Pass |
| 06 | Change folders without resetting a default. Explicitly save or forget a shortcut and inspect the folder afterward. | Pass | Pass | Pass |
| 07 | Check action labels and outcomes against the [button guide](RUN_23H_R5_CONTROLS.md), including automatic recovery and destructive choices. | Pass | Pass | Pass |
| 08 | Leave optional names empty. Check the folder used and the absence of a literal null value. | Pass | Pass | Pass |
| 09 | Check the destination root and repeated legitimate child names. | Pass | Pass | Pass |
| 10 | Exercise competing previews, a delayed retry, cancellation and a fresh preview. | Pass | Pass | Pass |
| 11 | Wait for active work before resize. Recover the exact URL after a simulated portal outage. | Pass | N/A | Pass |
| 12 | Keep manual CPU topology on a memory edit and preview explicit changes. | Pass | N/A | Pass |
| 13 | Exercise explicit resizing, reset, inadequate resources and rollback separately from app limits. | Pass | N/A | Pass |
| 14 | Check resource values and profiles on desktop and phone. Confirm D+ has no VM editor. | Pass | Pass | Pass |
| 15 | Use Fast and Advanced from an image and a connected source without leaving Recovery. | Pass | Pass | Pass |
| 16 | Match deleted-record content and retained name characters. Missing names stay marked as unknown. | Pass | Pass | Pass |
| 17 | Check automatic methods, two FAT16 volumes, an unlisted partition and ext4 recovery. | Pass | Pass | Pass |
| 18 | Inspect method outcomes, manual searches, PhotoRec, Unearth references, failed methods and sector controls. | Pass | Pass | Pass |
| 19 | Retain late name evidence, keep distinct paths with matching bytes and count each confirmed group once. | Pass | Pass | Pass |
| 20 | Filter the six categories, switch pages, select a folder and preserve selection through preview and filter changes. | Pass | Pass | Pass |
| 21 | Change pools during a pending read, create a child or use the selected folder, and check the actual output location. | Pass | Pass | Pass |
| 22 | Stop an export and retry only unfinished items. Keep the first inode and verify both outputs and conflicts. | Pass | Pass | Pass |
| 23 | Check named buttons, dynamic actions, eight Settings sections, history, reports, both menus and denied operations. See the coverage notes below. | Pass | Pass | Pass |
| 24 | Preserve named results, detached content, method evidence, filters and selection across restart. | Pass | Pass | Pass |
| 25 | Block a new scan during reopening. Compare bytes after export. Refuse changed sources without losing the list. | Pass | Pass | Pass |
| 26 | Compare elapsed time, CPU, throughput and waits. Reuse unchanged worker comparisons and retest multi-block integrity. | Pass | Pass | Pass |
| 27 | Change CPU and memory budgets during processing. Exercise slowdown, read errors and ordered completion. | Pass | Pass | Pass |
| 28 | Overlap imaging work, retain a contiguous partial, resume and reject corrupt readback. | Pass | Pass | Pass |
| 29 | Change overlap across recovery windows. Verify both findings and offsets and recover from a saved scan. | Pass | Pass | Pass |
| 30 | Check server-owned jobs with the client powered off. Reconnect after losing the submission response. | Pass | Pass | Pass |
| 31 | Run four images and a queued fifth, four mixed jobs and a disconnected source. Compare independent outcomes. | Pass | Pass | Pass |
| 32 | Open fresh client sessions during and after work. Check live job IDs, progress, saved results and reports. | Pass | Pass | Pass |

## Coverage and limits

The [checklist](evidence/run23hr5/january-buttons.tsv) covers all 105 named controls and 117 previously recorded action and context groups in every applicable mode. Two additional rows show an example recovery folder and a dashboard shortcut. Counts describe button activations. Multiple clicks can belong to a single test case. The [event log](evidence/run23hr5/january-clicks.tsv) includes other controls. The outcome checks compare the visible workspace, status, stored jobs, exact bytes and unchanged siblings as appropriate. These checks cover known workflows. They cannot prove that every possible input or timing will succeed.

The standard USB control applies to D+ and Combined. Provider filters and their reconnect buttons require Combined. Historical archive actions Resume and Retry in new folder apply to the D+ and Combined fixtures. The C check verifies that these actions are absent for its fixture. Managed C image resume was exercised separately. The [control guide](RUN_23H_R5_CONTROLS.md) explains the actions.

The review used the 32-item design, including the follow-up pages on progress, folders, recovery methods, server ownership and client shutdown. It compared visible state with requests, server receipts and independent expected files. Tests include negative results for changed media, permission withdrawal, insufficient capacity, delayed responses, damaged verification data and collisions. A generated signature match alone gives no reliable original name or proof of deletion. Physical USB performance, the customer's network and interactive TrueNAS login remain outside this software audit.

The reduced plan reuses the [worker comparison](R5_STARTUP_AND_TRANSFERS.md) and [earlier measurements](R5_ACCEPTANCE.md) because these changes affect browser JavaScript only. The worker code is unchanged. The earlier 64 MiB delayed-I/O test measured 66.33 and 66.88 MiB/s for copying, and 68.03 and 68.29 MiB/s for recovery export with one and four CPUs respectively. Those small differences do not establish that adding CPUs always improves speed. Reading, writing and verifying storage can dominate the job.

## Package

[Xel-USB-Importer-TrueNAS-25.10-Setup.zip](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214758064/artifacts/18431358326) · [Package tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214758064) · [Client VM](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214758159) · [Client log](evidence/run23hr5/january-client.txt) · [Virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214758117) · [Browser suite](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214758084) · [Integration](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214758005)

All five workflows passed. The hosted regression job ran 914 tests. The 52 focused tests overlap those checks. Under the reduced plan, the extra transfer timing job and the separate offline archive load job were skipped. An independent download check assembled the 15 published verification pieces and matched all 671,672,273 bytes by length and SHA-256. It checked the ZIP CRCs, R5 instructions, launch command, installer hash, nine installer modules, embedded application files and the installer's own verification. Both new browser tests and the multi-block output checks passed again against code extracted from the archive.

SHA-256 `d29d009693fed995a812d0ef276c7fd21deed3568ad93c0e6f13d43f9dec1a95`

An [earlier client VM run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214269729/job/164789972408) stopped at Chromium's ERR_NETWORK_CHANGED on the first page request after a guest boot. The server had already finished its mixed batch. The log does not establish which network event caused it. No data job was restarted to work around that message. The final candidate passed all nine scenarios, with 30 fresh client boots and forced shutdowns. Each mode finished one mixed batch, a queued image and recovery handoff, and a disconnected source scenario. The pass criterion included the same IDs and expected contents after returning.

The browser test of a new D+ default folder exceeded its five-second wait once during concurrent labs. Repeating the journey with a 40-second assertion window retained the original content and navigation assertions. The separate Explorer test recorded 1.058 s for C, 1.524 s for D+ and 3.150 s for Combined. These are isolated observations. No production timeout changed. Other lab corrections supplied the installer fixture import path and the second authorized pool to the test environment. One in-flight test still expected the old wording “1 files recovered” while the build changed. The final test requires “1 file recovered” and also checks the bytes.

For an existing installation, finish active work, keep the current USB method, and choose **3 · Update**. The option 6 preservation test used real files and SQLite with simulated NAS operations. No change was made to the user's server.
