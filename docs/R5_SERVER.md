# Xel USB Importer | Run 23H-R5

**Earlier build.** See the [current acceptance audit and download](R5_ACCEPTANCE.md). The links and measurements below describe the preceding package.

**1 January 2027 · TrueNAS 25.10 · C, D+ and Combined**

[Setup ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53157787717/artifacts/18409348000) · [Operator guide](TRUENAS.md) · [Screenshots](screenshots/run23hr5/README.md) · [Controls](RUN_23H_R5_CONTROLS.md) · [Build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53157787717)

The 32 rows below describe the implemented software scope. All three modes use the same installer. The 29 earlier items include the later corrections to navigation, recovery and settings. The last three cover server execution and reconnect. The lab closed the browser process, ran the jobs with no connected browser and checked again from a fresh process. A separate physical PC shutdown and tests on the owner's drives remain unverified.

**To leave a job running**, wait for the job to appear under **Dashboard → Jobs on TrueNAS**. Keep the NAS, Xel, storage and required USB drives available. Closing a tab or preview leaves the worker running. A completed scan waits for a selection. Only a submitted recovery export writes recovered files. Signing back in retrieves the latest state. Do not start a second scan to see an existing one.

## Requirement register

[Workflow log](evidence/run23hr5/server-journeys.txt) · [Measurements](evidence/run23hr5/server-performance.txt) · [Installation](evidence/run23hr5/server-setup.txt) · [Earlier tests and scope](RUN_23H_R5.md)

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
| 19 | Link corroborated findings, prefer recorded names, preserve different known paths and show uncertain origins. | Two-page review, distinct paths with matching bytes, late record and ambiguous entries. |
| 20 | Filter, page, preview, switch to hex, select a folder or matches and keep selections when filtering. | Recovery, additional controls. |
| 21 | Navigate a writable destination, create a child or use the open folder and review the path on the same page. | Recovery, additional controls. |
| 22 | Recover only selected records and show progress, skips and final state in place. | Native and Recovery. Actual output bytes, retry and unchanged source. |
| 23 | Map controls, dialogs and job actions and verify complete workflows. | [Control checks](RUN_23H_R5_CONTROLS.md) and [initial browser log](evidence/run23hr5/corrective-browser.txt), followed by [legacy checks in all three modes](evidence/run23hr5/server-journeys.txt). Includes success, refusal, cancellation, retry and persisted effects. |
| 24 | Named image snapshots preserve records, selection, filter, findings and required detached payloads. | Recovery, audit. Multiple lists preserve different filters. |
| 25 | Reopen a paged result list after restart and check its source again. | Native, Recovery. Blocked re-scan in test. Missing and changed sources refused. |
| 26 | Measure time, CPU, throughput, read and write waits and verification. | [Paired comparisons and delay trials](evidence/run23hr5/server-performance.txt) include process CPU, read, write wait and verification. See measurements below. |
| 27 | Use independent work where available, including catalog hashing, independent previews, verification, transfer and recovery. | Bounded image workers, independent previews, catalog hashing and recovery scheduling. Copy and recovery output overlap writes with reading and hashing. Additional hashing and read-back queues removed on these paths. |
| 28 | Overlap ordered USB reads, hashing and output. Verify independent image chunks in parallel and retain GNU ddrescue ordering and maps. | Parallel, continuation and managed. Damaged-drive behavior was exercised with disposable media. |
| 29 | Share sequential windows between signature detection and PhotoRec where supported. Merge and checkpoint results per method. | Scheduling and audit. Native stages requiring exclusive execution remain serialized. See installation checks below. |
| 30 | Accepted Fast and Advanced scans, recovery exports and images run on the server independently of browser requests. | Closed Chromium, released the worker gates, compared the exported PDF and all images to known bytes. No unrequested file appeared. |
| 31 | Four active drives plus a fifth waiting, or three independent recovery operations and an image. An unavailable source retains progress. | Four slots in C, D+ and Combined. With one source missing, the other three and the queued image finished. Restoring it reused the partial. |
| 32 | Return to live or finished jobs, reopen the exact report and recover the original job after a lost reply. | Dropped an accepted POST response, looked up the job, replayed it and checked the same ID. Fresh browsers showed live stages and finished jobs. No duplicate writes. |

## Open-ended audit

- **Disconnects and isolation.** [HTTPS browser scenarios](../tests/lab_r5_offline.py) gate workers independently to prove overlap. The mixed batch consists of a Fast scan, Advanced scan, export from an earlier result and image. A fifth row in that view is the seed scan. [Server tests](../tests/test_r5_server.py) also exercise duplicate requests and stale controls. A second export could replace an earlier receipt. Reports now follow the job ID. A late stop cannot cancel a different export. Saving a scan waits for a consistent result. A dropped status check shows stale information until the next successful read.
- **Recovery evidence.** The previous results could collapse distinct paths and let a generated name obscure better evidence. [Two pages of candidates](../tests/lab_r5_pages.py) cover the six category totals, filtered folders, late names and two identical files from different folders. A full record can supply the original path. A signature can identify contents without any reliable name, deletion state or folder. Uncertain matches retain that distinction. [Mixed images](../tests/lab_r5_mixed_layout.py) exercise missing FAT16 partitions alongside readable volumes. Advanced evaluates each volume and shares full-source work when possible.
- **Navigation and review.** Retired duplicate Import files, Disk imaging and Storage destinations sidebar entries. Old links land on the related controls without starting a job. Explorer owns standard copying and destination browsing. All eight Settings sections stay inside Settings, including archive settings and setup guidance. [Recovery journeys](../tests/lab_r5_recovery.py) cover section changes, history, focus, previews, filters, saved results, inline folders and mobile layout. Corrections include a blank date becoming a filter on reopen, a preview losing keyboard focus, a footer obscuring controls and thumbnails blocked by the page policy.
- **Progress and retry.** One image bar counts reused bytes, then displays verification progress. Recovery uses measured percentages when totals exist. Unknown work stays indeterminate. Six type filters count across pages. Queued work has a reason and interrupted jobs remain distinct from success. [Stopping after one file](../tests/lab_r5_export_retry.py) and retrying completed the other file without replacing the first. The original source and both outputs matched.
- **Maintenance.** [Option 6](../tests/lab_r5_reinstall.py) retained a complete image, partial, recovery map, recovered file, SQLite results and selection. Reopening the saved result returned the expected preview. These tests use disposable storage and simulated TrueNAS control calls. They do not prove the condition of an existing installation. Use option 3 for a normal update. Option 6 cannot reconstruct missing files or a deleted database.

## Performance findings

| Software fixture | Baseline MiB/s | Comparison MiB/s |
| --- | ---: | ---: |
| 64 MiB image, one vs four CPU allowance | 39.3 | 74.9 |
| 64 MiB copy, one vs four | 54.6 | 67.0 |
| 64 MiB recovery export, one vs four | 44.2 | 73.9 |
| 48 MiB image, previous R5 vs this R5 | 248.0 | 278.8 |
| 48 MiB copy, previous R5 vs this R5 | 239.2 | 283.4 |
| 48 MiB recovery export, previous R5 vs this R5 | 333.4 | 339.5 |
| 128 MiB memory input image, R4 vs this R5 | 245.3 | 147.2 |

The [delayed I/O check](../tests/lab_r5_throughput.py) adds 10 ms per read and 8 ms per write. The [paired file check](../tests/lab_r5_compare.py) alternates revisions. Their medians cannot predict physical throughput. The 128 MiB case consumed more CPU on R5. Ordered hashing, writes and verification can cost more than they save on a fast memory source. The 8 MiB scheduling trial also took longer with four CPUs in each mode. That trial substitutes a hashing worker for PhotoRec timing and checks the merged result. Native recovery was verified separately. Parallel execution does not guarantee a speedup or full CPU use.

## Installation and review scope

The [application revision](https://github.com/ManethonSega/Xel-USB-Importer/tree/b38bde44025b9b69abcb0b36032007e25661cce6) passed [894 tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53157787717/job/164611238101). [Virtual USB, CIFS and ZFS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53157787807) passed. Local browser journeys use generated drives and simulated service controls. Local native tools ran outside the VM sandbox. Test gates force overlap and specific failures. They measure correctness independently of drive speed. An earlier build encountered a refused portal connection in the D+ lab. The final [D+ check](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53157787717/job/164614432583) passed. The first Combined lab launch failed because a temporary directory ending in an underscore produced an invalid Docker image name. [The retry using the same ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53157787717/job/164616077802) passed the C boots, Combined transfers in both directions and reload. The lab now supplies an explicit project name and checks the portal listener. See the [exact archive record](evidence/run23hr5/server-setup.txt) for the final installed checks.

The reduced plan reuses earlier evidence for unchanged operators and data paths. The current record adds affected workflows, failures and neighboring controls. The final application edit restored preview focus. The later gallery, audit and test harness edits do not change installed bytes. These results cover the named scenarios. They cannot establish every UI state, actual media recoverability or behavior during a server power loss. No host permissions, dependencies, database schema, login or product limits were added. No live server was modified.

### Review record

- using-agent-skills, constraint-driven-development, spec-driven-development and planning-and-task-breakdown mapped the design, approved rules and acceptance checks to this register.
- source-driven-development, api-and-interface-design, security-and-hardening and test-driven-development traced request handling through saved receipts, selection and authorized output. The new server cases cover stale commands and replay.
- frontend-ui-engineering, browser-testing-with-devtools, debugging-and-error-recovery and observability-and-instrumentation drove the focused browser fixes, disconnect tests and stage records.
- doubt-driven-development and code-review-and-quality informed one independent review of report races, late commands, matching paths and the job display. The corrections and retests are listed above.
- performance-optimization, ci-cd-and-automation, git-workflow-and-versioning, shipping-and-launch and documentation-and-adrs informed the comparisons, exact build checks, control map, screenshots and guide.
- context-engineering and incremental-implementation kept the previous 29 items and data protections in scope while adding the three server cases. code-simplification and deprecation-and-migration informed the shared navigation and compatibility routes. The control checks exercise legacy links without creating a job.
