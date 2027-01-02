# Run 23H-R5 | Acceptance audit

[Current recovery behavior and test evidence](R5_RECOVERY_FIXES.md) · [Current installer](../README.md#truenas-2510)

The original evidence below applies to the builds named in each section.

**2 January 2027** · [Current R5 checks, fixes and exceptions](R5_CHECKS.md) · [Earlier setup ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214758064/artifacts/18431358326)

The original review missed two timing failures. The new record supersedes the earlier decision for destination selection, result filtering and the standard USB status control. The older evidence remains available below.

**Previous startup and transfer update** · [Earlier setup ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53203354062/artifacts/18427437522) · [Startup, performance and verification](R5_STARTUP_AND_TRANSFERS.md) · [Updated application](https://github.com/ManethonSega/Xel-USB-Importer/tree/eb49672dd4757872adb754315049858a842cf4e6)

The original acceptance record below remains the baseline. The update repeats affected checks, exercises worker and portal readiness separately, and measures the verified copy and recovery export paths. See the corrective audit for the current results.

**Earlier build, 1 January 2027** · [Application 1b063ae](https://github.com/ManethonSega/Xel-USB-Importer/tree/1b063aeedf707d9f22305fe10927a7ea6a0841c0) · [Setup guide](TRUENAS.md) · [Screenshots](screenshots/run23hr5/README.md)

**All 32 rows pass their stated software checks, including the requested client VM scenarios.** The five reopened rows are 23, 27 and 30 to 32. The audit combines earlier checks of preserved workflows with targeted repeats for the changed behavior. The [original record](R5_SERVER.md) identifies the earlier build. Physical performance, physical hotplug and an interactive login on a customer NAS are outside this result. The measurements below describe the variation in throughput.

[Corrective tests](evidence/run23hr5/corrective-outcomes.txt) · [Earlier browser and fault tests](evidence/run23hr5/acceptance.txt) · [Installer checks](evidence/run23hr5/acceptance-setup.txt) · [Measurements](evidence/run23hr5/acceptance-performance.txt) · [Button guide](RUN_23H_R5_CONTROLS.md)

## What failed and what changed

| Finding | Correction and proof |
| --- | --- |
| A failed method could leave Advanced marked complete. An interrupted export could inherit a completed scan. | Preserve scan and export outcomes separately. Inject a failed record lookup, export one finding, resume and inspect the method state. Simulate an interrupted export and reopen its receipt. |
| A stop during a database batch could advance the scan without recording two PDFs. | Save the checkpoint and candidates in the same transaction. Stop just before commit and require both unique files after resumption. |
| An active reader could cause a second job on that drive to fail outright. | Return the occupied processing slot, wait and recheck the same drive. Exercise cancel while waiting, then release the reader, stop the scan, resume and recover the exact PDF. |
| The FAT16 free-space pass assumed one conventional partition. | Independently validate each readable volume and both FAT copies, then pass only free ranges for detached windows. Test two listed partitions and an unlisted partition alongside a visible one. Verify recovered content and the source. |
| A failed handoff after imaging left no direct way to restart recovery. | Give the saved image a retry action. Fail the handoff, retry and require a single follow-up, unchanged image time, matching bytes and the expected recovered text. Ignore late stop and pause requests on completed transfers. |
| Some former recovery controls were absent from the unified page. | Restore saved filters, selected paths, source sector navigation, optional reference files and inspection for manual ext4 searches. Verify commands, data and current view. |
| Advanced recovery used the CPU and memory decision from the start of the pass. | Recheck application settings, live CPU quota, affinity and memory at each shared window. Eight controlled windows changed execution order without losing either finding or checkpoint. Reuse the validated header instead of requesting the same 512 bytes twice. |
| A late preview retry could replace the cancellation message with a new wait prompt. | Discard obsolete responses before updating the wait controls. Hold the retry in Chromium, cancel, release the response and verify cancellation remains in effect. Then request a fresh preview. |
| A hash worker could keep using the initial limits and stay parallel when throughput dropped. | Recheck CPU availability and memory during indexing and verification. Sample serial work after a slowdown and compare the resulting digests. |
| Clicking Selected on a pool could silently replace a chosen subfolder with the root. | Show Selected as a status. Offer Use pool root as a separate action. Reopen the default, switch both ways and check the original file in every mode. |
| The first inventory refresh could move focus after opening or closing the menu. | Keep keyboard focus during the initial response. Continue to focus headings during normal page changes. |
| A historical archive could submit an empty source and a lower retry count. | Resolve the original source and retry count for this job only. Revalidate permission, media identity, geometry and the saved map before resuming. |
| Saved image browsing repeatedly opened SQLite connections during access checks. | Reuse worker connections during one request while checking the current grant and file identity on each access. |
| Large listings could block the reader while saving metadata. Verification of ordinary output also waited for each digest. | Overlap ordered writes of the returned metadata with the next batch when resources permit. Overlap the next verification read with the ordered digest. |

## Requirements and decision criteria

Each row names the observed acceptance check. **Pass** covers the stated software scenario. **N/A** identifies a control that does not apply to that mode. Coexistence tests use both providers in Combined. Saved images use the shared catalog and have no USB provider. TrueNAS administration in local tests uses simulated controller responses.

| ID | Acceptance check | C | D+ | Combined |
| --- | --- | --- | --- | --- |
| 01 | Open an image folder, enter DOCS and preview exact HELLO.TXT bytes. No whole-tree traversal on ordinary browse. | Pass | Pass | Pass |
| 02 | Request only the current USB directory. Check unrelated descendants stay unread in the instrumented reader. | Pass | Pass | Pass |
| 03 | Open saved images from Explorer or the library. Remain in Explorer for navigation. | Pass | Pass | Pass |
| 04 | Choose files and destination, toggle folder structure, cancel or copy, then compare bytes. | Pass | Pass | Pass |
| 05 | Inspect authorized storage files and folders in place. Refuse paths outside the granted root. | Pass | Pass | Pass |
| 06 | Browse without changing defaults. Create and explicitly select a destination, bookmark, forget and recheck disk state. | Pass | Pass | Pass |
| 07 | Show the effect of scan methods, automatic export, storage selection and destructive actions. See the control guide. | Pass | Pass | Pass |
| 08 | Optional fields accept empty values. Blank imaging folder uses the selected directory. | Pass | Pass | Pass |
| 09 | Display one destination root while retaining legitimate repeated components and nested paths. | Pass | Pass | Pass |
| 10 | Admit independent previews, wait for an occupied reader, cancel and retry without leaving the page. | Pass | Pass | Pass |
| 11 | Queue a VM change until work drains, simulate readiness failure then success and recover the original URL. | Pass | N/A | Pass |
| 12 | Preserve 1 × 8 × 16 for a memory edit and preview explicit topology changes before submission. | Pass | N/A | Pass |
| 13 | Grow and shrink VM resources, reset inputs and check rollback on refusal. Standalone D+ has no card VM. | Pass | N/A | Pass |
| 14 | Show hardware, VM where applicable, app limits and current use. Check desktop, narrow view and submitted values. | Pass | Pass | Pass |
| 15 | Open Fast and Advanced from drives and images. Preview, select and export on the same recovery page. | Pass | Pass | Pass |
| 16 | Match deleted FAT records, surviving path components and exact content. A lost first character appears as an underscore. | Pass | Pass | Pass |
| 17 | Exercise automatic volume selection with FAT16, gaps and ext4. Check method decisions and incomplete outcomes. | Pass | Pass | Pass |
| 18 | Inspect reasons, use manual methods, references, saved filters, source sectors and previews. | Pass | Pass | Pass |
| 19 | Preserve distinct paths with matching bytes, prefer late named evidence and retain corroborating methods. | Pass | Pass | Pass |
| 20 | Filter and select across pages, inspect selected paths and cancel a preview without losing selection. | Pass | Pass | Pass |
| 21 | Navigate output folders, create one inline or accept a blank name and check the resulting path. | Pass | Pass | Pass |
| 22 | Stop an export after one output. Retry the remainder. Compare both files and the first inode. Verify collision reports. | Pass | Pass | Pass |
| 23 | Use both menus during startup, after Escape and after loading. Exercise transfer controls, recovery dialogs, retries and denial states. See the mode-specific historical sample check below. | Pass | Pass | Pass |
| 24 | Save distinct image-linked snapshots. Check named lists, methods, detached content, filters and selections across restart. | Pass | Pass | Pass |
| 25 | Block a new signature scan, time reopening, export exact bytes and reject changed or missing source data. | Pass | Pass | Pass |
| 26 | Compare elapsed time, process CPU, throughput, reads, write waits and verification for folder browsing, copying, imaging, scanning and recovery export. See case-specific limits below. | Pass | Pass | Pass |
| 27 | Adjust overlap as memory, CPU and observed throughput change. Cover native directory streams, ordered copy and image readback, catalog work and recovery windows. | Pass | Pass | Pass |
| 28 | Overlap ordered reads, writes and hashing. Stop and resume, compare partial and output bytes, reject corrupt readback. | Pass | Pass | Pass |
| 29 | Share sequential input when compatible, overlap signature and carving work, keep method checkpoints and compare results. | Pass | Pass | Pass |
| 30 | Turn off the browser VM. Verify Fast and Advanced findings, exported bytes, USB images and automatic recovery from the queued image while offline. | Pass | Pass | Pass |
| 31 | Run four images with a fifth queued. Disconnect a source. Verify the other images, retained partial and automatic resume. Also run four mixed jobs. | Pass | Pass | Pass |
| 32 | Start fresh client VMs during work and after completion. Check server IDs, progress values, lost submission replies and the transfer view. | Pass | Pass | Pass |

## What the tests established

* **01 to 10 and 14.** [Explorer](../tests/lab_r5_explorer.py), [drive actions](../tests/lab_r5_drive_actions.py), [profiles and sorting](../tests/lab_r5_sort_profiles.py) and [instrumented reads](../tests/test_r5_explorer.py) used generated drives, images and two storage locations. Updates to a shortcut and the default destination were checked separately. For VM changes (11 to 14), the [controller harness](../deployment/truenas/capture.py) records requests without changing a real host.
* **15 to 25.** [Recovery](../tests/lab_r5_recovery.py), [multiple pages](../tests/lab_r5_pages.py), [partition gaps](../tests/lab_r5_mixed_layout.py), [retry](../tests/lab_r5_export_retry.py) and [failure injection](../tests/test_r5_fulfillment.py) cover matched content, two-page selection, the six category totals and preserved receipts. If a surviving directory entry lacks its first letter, the fixture displays `_OST.TXT`. Names generated from offsets are signature matches. They cannot establish an original path or prove deletion. The installed worker also extracted deleted ext4 content in all three modes.
* **23.** The [105 named controls](evidence/run23hr5/button-ids.tsv) include both runtime menu buttons. D+ has no VM reset. The [117 further label and context groups](evidence/run23hr5/button-labels.tsv) include generated items and repeated labels. Click totals count interactions. The linked assertions check outcomes. The controls without a click in a particular mode were reviewed individually. The All, Card and Standard USB source filters and the two provider reconnect buttons are unique to Combined. Standalone D+ has no VM reset or resize button. The two legacy sample image actions are absent in C. The [recorded browser actions](evidence/run23hr5/control-events.tsv) and [outcome checks](evidence/run23hr5/control-results.txt) identify the exercised suites and modes. The [button guide](RUN_23H_R5_CONTROLS.md) groups controls by effect. The [disposable deletion test](../tests/lab_r5_listing.py) checked removal, refresh, restore, Cancel, Escape, a same-size change to the original inode, a refused delete, retry and unchanged sibling bytes. The manual recovery controls, Stop at checkpoint, chain retry, sort order and four resource presets were exercised. Tests cover representative failure states. They do not give independent evidence for every dynamic menu, keyboard action, disabled state and service failure. For example, a fresh loss of access during each individual dialog and a browser reconnect during every menu action were not tested. No untested control was classified as successful from a source search.
  * The [dashboard test](../tests/lab_r5_dashboard.py) followed the tiles, destination link and both links to a running archive report. The job completed. A 1,025-entry retained report displayed row 1,025 and returned to row 1. Each of the six recovery category filters toggled correctly. Switching between active recovery sessions preserved the original job IDs.
  * The [mobile test](../tests/lab_r5_mobile.py) holds the initial inventory response. Pressing Tab moves focus to the next link in either menu. The response leaves focus there. Closing the menu before the response leaves focus on the trigger. Escape, a second click, File explorer and the top transfer link also passed in all three modes.
  * [Prior image](../tests/lab_r5_prior_image.py) uses a synthetic adapter for historical sample jobs. The sample picker is absent in the managed archive. D+ and Combined used the recorded source and retry budget after reload. The first resumed read began at 65,536 bytes. The image and map retained their original inodes and the image matched the reference. Both a changed source and withdrawn access were rejected. A cancelled retry left no new folder. An accepted retry produced a separate exact image. C omits these sample actions. For current USB images, **Transfers → Resume** remains the supported path in all three modes.
* **24 and 25.** Reopening a saved result after restarting the service blocks the signature scanner in the test. The expected selection returned and exported exactly the known text. [Option 6](../tests/lab_r5_reinstall.py) preserved fixture data, the SQLite state and the ability to reopen and export. This does not guarantee the health of a particular user's disks or backup.
* **28 to 32.** [Shutdown evidence](evidence/run23hr5/client-vm.txt) · [Hosted job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53186600289/job/164702180601) · [Test](../tests/lab_r5_offline.py) · [Client VM](../tests/lab_r5_client.py). All nine combinations passed. The server ran the application over HTTPS on a hosted Linux VM. Chromium ran in separate disposable QEMU guests. The harness removed power from each guest and checked its exit status. It recorded 30 distinct boots. The server used generated sources and drive adapters. A gate held workers at a known point for the shutdown and active reconnection checks. After the second shutdown, the server completed work before the next browser started.
  * **Mixed jobs.** One Fast scan, one Advanced scan, one export and one image were active together. The test read the deleted text from both result lists and matched the exported PDF. It required complete scan receipts. The number of exported files cannot establish a search result count.
  * **Queue and handoff.** Four image jobs wrote data while a fifth waited. The queued job then created an image and launched one recovery job. The deleted text matched the expected bytes before a client reopened.
  * **Removal and return.** The simulated removal of one drive retained at least 1 MiB of its image. The other four finished, including the queued job. Reconnecting the original source reused retained data. Combined exercised both providers. Each new browser checked the displayed job identities and byte counts. A deliberately lost submission reply was reconciled without a duplicate job.
  * **Boundary.** The powered-off machine was the client. The server and app remained on. This lab exercised a fresh Xel visit over HTTPS. It did not interact with the customer's TrueNAS login or use physical media. The [installed package checks](evidence/run23hr5/acceptance-setup.txt) exercise the portal separately.

## Measurements of the earlier R5 build

The [repeat measurements](evidence/run23hr5/performance-repeat.txt) compare the preceding setup application, `6249d62`, with `1b063ae`. Each build ran the same generated FAT16 journey four times in each mode. We reversed the starting order in the second group. These are medians across 12 observations per build. They include time spent waiting on the shared machine.

| Operation | Previous | Updated |
| --- | ---: | ---: |
| Open image and enter DOCS | 3.263 s | 1.551 s |
| Fast search | 1.309 s | 0.824 s |
| Advanced search | 2.745 s | 2.522 s |
| Export a small deleted file | 0.742 s | 0.606 s |

Across six measured browse requests per build, SQLite opens within the saved-image permission check fell from 2,600 to zero. The enclosing request still opens connections. Each build requested 18,889,800 image bytes. We observed 1,300 permission checks before and 1,313 afterward. The number varies with polling. File identity and access checks still run during reads.

[Directory and verification tests](../tests/test_r5_browse_load.py) use a pipe producing 3,700 generated records through the managed Explorer endpoint in each mode. Withdrawing the storage grant blocks publication. The metadata writer uses rate feedback and resource availability for large native listings. The test for declining throughput controls the clock. Small directories and destination listings do not start an extra metadata writer. One drive still has one source reader. The concurrent work uses data the reader has already supplied. A separate test checks that verification reads the second block while hashing the first, and compares the resulting digest for both ordinary copy and recovery.

### Verified transfer comparison

The [hosted comparison](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53189112696) measured [48 MiB transfers](../tests/lab_r5_paired.py) with 24 trials per operation per variant. All 216 verified outputs passed. The control loads the earlier transfer code a second time. We rotated the order of the three variants. Each paired change uses the median of ratios calculated from the two baseline times and the updated time in the same round.

| Operation | Previous MiB/s | Control MiB/s | Updated MiB/s | Paired change |
| --- | ---: | ---: | ---: | ---: |
| Image | 216.02 | 216.85 | 216.24 | -0.35% |
| Copy | 215.64 | 215.96 | 219.87 | +1.94% |
| Recovery output | 214.15 | 214.40 | 220.85 | +2.80% |

The earlier large throughput losses did not repeat on that runner. Imaging stayed close to baseline. The [full record](evidence/run23hr5/performance-repeat.txt) retains contrary results on the shared local machine. In one local run recovery measured 90.61 MiB/s against 119.97 and 145.73 MiB/s for two copies of the old code. Timing on that machine varied too much to attribute the difference to one change.

The [separate delay test](../tests/lab_r5_throughput.py) compared one and four reported CPUs on the updated code. With a 10 ms read delay and 8 ms write delay, imaging rose from 84.4 to 88.7 MiB/s. Copy fell from 88.5 to 83.4 and recovery from 88.4 to 82.8. Extra workers can add overhead when waiting on I/O. These synthetic timings do not predict a physical drive's speed.

## Prior measurements

The table and earlier comparisons here document why row 27 was reopened. The current measurements appear above.

The [raw results](evidence/run23hr5/acceptance-performance.txt) include slower runs. Timings use generated files and a shared test machine. All CPU counts below are allowances for one workload. The four concurrent transfer slots are a separate setting.

| 64 MiB job with delayed I/O | One CPU, MiB/s | Four CPUs, MiB/s | Four CPUs, median write wait | Four CPUs, median verification |
| --- | ---: | ---: | ---: | ---: |
| Image | 56.56 | 62.34 | 0.036 s | 0.249 s |
| Copy | 51.97 | 52.28 | 0.021 s | 0.257 s |
| Recovery output | 48.12 | 51.55 | 0.104 s | 0.152 s |

These are medians of the repeat after package extraction and the unit suite ended. The first run overlapped other checks. The copy gained little from extra CPU time. In the 48 MiB comparison against the preceding R5, the copy median fell from 160.73 to 132.88 MiB/s and the recovery writer fell from 125.18 to 114.64 MiB/s in the repeat. The image median rose from 86.07 to 97.79 MiB/s. The transfer, width selection and readback functions matched between builds, and the same workload also varied substantially between trials. These results cannot establish an overall speed improvement or rule out a regression.

The older and interim native FAT16 runs were repeated in both orders. Median open times across six observations went from 3.31 to 5.37 seconds, and Advanced went from 2.38 to 3.68 seconds. These sample times do not isolate the impact of the code. CPU and I/O scheduling on the shared machine varied. The final change removed one redundant 512-byte header request from the single-volume path. The timing record includes the final backend measurements. No claim is made that this small reduction fixes an entire minute-long delay on another system.

The previous paired run used the same generated FAT image in all modes with two repeats per build, in original, updated, updated, original order. These are elapsed medians across the modes in seconds. Opening a folder rose from 5.662 to 5.877, Fast recovery from 1.532 to 2.766, Advanced from 3.362 to 3.659 and saving recovered output from 0.971 to 1.288. All returned the expected data. The slower results remain a performance concern. See the final section of the measurement log for individual observations.

The [folder test](../tests/lab_r5_folder_metrics.py) records server time for each requested directory. It counts requested bytes, including repeated reads. The image reader checks data during reads. Folder listing and scanning have no output file to verify. [Recovery measurements](../tests/lab_r5_reopen_metrics.py) include the Fast and Advanced stages, the saved result, and writing and verifying the recovered file. Worker process CPU excludes child executables. The separate 8 MiB exercise substitutes a hashing task for PhotoRec to isolate scheduling. Only the native tests establish what PhotoRec found.

[Changing resources](../tests/test_r5_load_changes.py) during a single image retired the parallel hash worker when a CPU or memory limit fell, resumed its use as capacity returned and kept the tail ordered after a reported read error. The output and digest matched. This controlled case used a simulated clock and error counter. The [ordered pipeline tests](../tests/test_r5_parallel.py) also injected failed writes, a disconnected reader and corrupted readback. The code reevaluates transfer backlog. Advanced recovery checks whether to overlap PhotoRec with the signature search between windows. The resource test used eight simulated windows and verified both offsets and both findings in each mode. [Index and readback tests](../tests/test_r5_index_load.py) changed available resources during six blocks. The catalog worker processed the first and last blocks in parallel and the middle four serially. Every digest matched. An induced decline in verification throughput drained the pipeline before it reopened. [Browsing](../tests/test_r5_explorer.py) deferred competing reads of one image and a second image under memory pressure. The independent image opened when pressure cleared.

## Build and verification

[Package workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53186600360) · [910 regression tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53186600360/job/164702181066) · [Packaged C and Combined](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53186600360/job/164707643035) · [Packaged D+ and recovery](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53186600360/job/164709183150)

The reduced run exercised the affected workflows and their failure cases. The earlier records document unchanged workflows. The latest local repeat passed all 48 focused tests. The hosted suite passed 910 tests. The [automated virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53186600273) also passed the CIFS, ZFS and guest USB scenarios. Five separate checkpoint and rescue tests passed using the bundled GNU ddrescue. The delayed preview, pool selection, shortcut and two-pool default tests cover the final interface fixes. Counts overlap across test suites. One independent review covered recovery and retention, permissions, server state, and the boundary between virtual and physical evidence. The separate offline archive lab was skipped by the reduced workflow. The delivered ZIP was independently reconstructed from all 15 verification artifacts. The SHA-256, CRCs, installer modules, bundled changed application files, R5 guides and launcher matched. Subsequent commits contain documentation, test harnesses and evidence only. The independent review found gaps in focus after Escape, the saved retry count, fragmented directory output, scan receipts and automatic follow-up. The corrections and reruns are in the linked records.

The [first D+ package run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53186600360/job/164707643046) passed recovery in all modes. A readiness check then timed out even though Uvicorn logged startup. The probe did not identify which condition failed. Repeating only that job on the identical ZIP passed. The original log lacks the adapter state. The [startup follow-up](R5_STARTUP_AND_TRANSFERS.md) isolates the portal symptom and records the reproduction and fix.

The first focused reproduction recorded six assertion failures and three errors. The affected cases passed after the corrections. A separate storage fixture initially omitted a filesystem flag. A manual partition test initially expected the wrong message for a disk without an extra lost volume. The browser test now waits for the destination response and resulting UI state. The native partition test permits a longer lab wait. The export browser test drains pending routes during cleanup. The local installation test needed the installer test module on the Python path. The changing-resource fixture needed to supply both wall time and monotonic time. An initial reader run used the extracted executable without its matching shared-library path. The corrected harness supplies those libraries. A theme assertion had read the initial hidden HTML before the managed application loaded. It now waits for the navigation to be visible before checking the persisted theme. Additional lab corrections included tracing the active volume by filesystem, keeping the open image when changing a report hash, and checking a root-only file when testing a shortcut. A historical fixture was initially prepared without submitting it to the queue. The scheduler correctly refused that unsubmitted ID. The repeat submitted it before pausing. The D+ history journey timed out on a second window. Its four remaining checks passed on a new run with a longer browser wait. These harness changes affected the lab only.

No installation, server configuration, credential, privilege or production resource policy was changed on the user's system. Physical throughput was outside the requested scope.
