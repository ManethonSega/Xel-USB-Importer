# R6 evidence and outstanding work

This audit covers [Xel ff51e9b](https://github.com/ManethonSega/Xel-USB-Importer/tree/ff51e9bf4863e2973b29dcc789c2b264c6a3ebc0) with [Unearth 5f15ca2](https://github.com/ManethonSega/Unearth/tree/5f15ca28a38bddac2efa81af4ea7a3b293e5c605). Audit logs and extra test harnesses can postdate the executable. The [40-item register](RUN_23H_R6.md) retains the acceptance conditions and unresolved requirements.

**22 of 40 passed within the reported lab scope.** The other 18 require repairs or additional evidence. The setup package is a candidate. Keep the original media and a separate copy of the private state.

## Package record

[Single setup ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706564/artifacts/18471548249) · [Setup instructions](TRUENAS.md) · [Screenshots](screenshots/run23hr6/README.md) · [Local archive and runtime comparison](evidence/run23hr6/installer.txt)

| Item | Result |
| --- | --- |
| ZIP | 671,577,417 bytes. SHA-256 `0b3a1ec480ded7b94c120e22b99790304413efb65549e78ecd91e4e371bbf238` |
| Xel-USB-Importer.pyz | 671,547,943 bytes. SHA-256 `ba92d68c93fe6964c0a37b96d4acbc3debf8de4970d21c50a578e87562b898c7` |
| [Regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706564/job/165106401418) | 942 tests passed. The [local focused suite](evidence/run23hr6/unit.txt) ran 97 tests with two skips. |
| [Bundled recovery](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706564/job/165106401570) | Native runtime, including supervised processes, verified on disposable media. |
| [Virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706561) | USB lifecycle, ZFS and CIFS passed. The [integration job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706761) also passed. |
| [Client shutdown](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313707089/job/165106403097) | Nine scenarios in three modes. A virtual client went offline while the separate server continued. Generated USB sources. |
| [Packaged D+](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706564/job/165109898818) | Verified app, helper and portal on emulated USB, including parallel copy, restart, image and recovery. |
| [Packaged C](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706564/job/165109898892) | Four UEFI boots, portal access, private SMB, live resource changes and a server IP change passed in the guest lab. |
| Combined | The packaged guest reader ran over its private link with simulated standard ports. Both assignments of parallel copy and blank-folder imaging passed, followed by reload. No physical deployment. |

The [earlier installed D+ check](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53309199764/job/165098076193) assumed a generic success string for uncertain ext4 data. The replacement explicitly checks that default export is withheld and that opt-in inspection retrieves the expected payload. The [next package](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53311857449) passed that check, then failed the new local split-video test. The ZIP linked here contains the later repair.

The reduced workflow skipped its separate latency and full archive reload jobs. For an independent check, the [download job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706564/job/165109898904) fetched the published bytes and produced 15 parts. The local verification recombined them in order, compared the outer hash to GitHub, checked ZIP integrity, installer checksum, R6 guides, image hashes and both pinned revisions. It read the C filesystem without booting it, verified the runtime archive and all layer digests, checked nine D+ source files against the checkout and matched 14 files between C and D+. Unearth, PhotoRec, GNU ddrescue and the rescue adapter matched the binaries used by the local engine tests. The installed C and D+ jobs run separately. No production deployment took place.

## What the recovery tests actually establish

A file can survive copying intact while differing from the file that existed before deletion. Xel checks bytes against the data it could read. An external reference file or digest lets us answer the second question separately.

| Test input | What happened | Evidence |
| --- | --- | --- |
| 27 independently generated file types on a raw image | Unearth found 27 candidates and matched 26 originals. Its PDF had a different extent. PhotoRec produced 24 distinct hashes. Xel indexed every one. 21 matched originals. | [Offsets, sizes, hashes and direct CLI comparison](evidence/run23hr6/format-comparison.txt) |
| The same corpus in C, D+ and Combined | Each individual engine exported all of its listed results. The two scans together reproduced all 27 original files. The six types lacking an exact PhotoRec match were IVF, JPEG 2000, NPY, TAR, TIFF and Y4M. | [Separate methods](evidence/run23hr6/format-export.txt) |
| Advanced on the raw corpus | Initially 42 selected and 40 exported. The GIF and PDF candidates at the same offsets had different lengths. Unearth signature names now include the length. Each mode exported all 42, including exact matches for all 27 originals. TestDisk reported absent or ambiguous FAT16 layout. The other results remained available. | [Before](evidence/run23hr6/failed-exports.txt) and [after](evidence/run23hr6/advanced.txt) |
| Independent FAT and NTFS DFTT images plus NIST exFAT | Eight NTFS targets including one alternate stream, one exFAT target and three of six FAT targets matched known bytes in each mode. Three fragmented FAT files differed. The test log's PASS records equality between the preview and exported file. Check each line marked DIFFERENT against the reference. | [Workspace](evidence/run23hr6/independent.txt), [FAT and NTFS](evidence/run23hr6/metadata-fat.json), [exFAT](evidence/run23hr6/metadata-xfat.json), [ext](evidence/run23hr6/metadata-ext.json) |
| Independent engine comparison | Default supervised Unearth returned four FAT, seven NTFS, two exFAT and no exportable ext results on the tested slices. Counts include other records. A successful command can return no recoverable file. | [Reports](evidence/run23hr6/external.txt) |
| DFTT carving | Three JPEGs and two PDFs matched exactly. A damaged JPEG did not match its original. | [PhotoRec 7.2](evidence/run23hr6/dftt11.json) |
| Nested FAT12, FAT16 and FAT32 | Both Fast and manual Unearth returned the two deleted files including one extensionless file. Both excluded the live control. All 18 searches previewed and exported the expected bytes. Fixed a contradictory “No readable FAT” message on the Fast route. | [Listings and exports](evidence/run23hr6/fat-workspaces.txt) |
| ext2, ext3 and ext4 | Genuine ext2 and ext3 deleted entries had been rejected by ext4-only report validation. Both now export correctly. The ext4 control used explicit inspection to expose uncertain data. Its default run did not silently promote unverified content. | [Engine](evidence/run23hr6/ext.txt) and [workspace](evidence/run23hr6/ext-workspaces.txt) |
| HFS+ and HFSX | Two extents per file, Unicode parent and case-distinct names passed through the real engine and Xel's report validator. TSK also recognized [generated HFS+ and HFSX volumes](evidence/run23hr6/hfs-volume.txt). Resource forks and recovery onto a case-insensitive destination remain unverified. | [Catalog and hashes](evidence/run23hr6/hfs.txt) |
| Missing FAT12 volume | A missing table, empty MBR and damaged GPT signature each yielded the expected volume. Manual search had listed the same deleted file twice. Path and content correlation now yields one file with two methods. All nine exports matched and the source stayed unchanged. | [Discovery and publication](evidence/run23hr6/missing.txt) |
| Free-only scope | Identical pictures were present in allocated and unallocated clusters. The free-space scan returned only the unallocated offset. A blank image without an allocation map failed. | [Ranges and malformed report replay](evidence/run23hr6/space.txt) |

The manual and Advanced corpus tests use installed command binaries with a separate local launcher and a generated image. They check the result list, selection, last byte and publication. They do not check the installed sandbox. The packaged Linux job tests a different fixture inside that sandbox. The 27 types cannot establish coverage of all 155 labels in the [fork registry](evidence/run23hr6/registry.tsv). A smaller or larger payload is counted as a mismatch, even if a decoder opens it.

[Free-space tests](evidence/run23hr6/maps.txt) placed the same PNG at known allocated and unused offsets in copies of FAT12, FAT16, FAT32, exFAT, NTFS, ext2, ext3, ext4, HFS+ and HFSX. Whole scans returned both starts. Free-only scans returned just the unused start on all ten. The broker test enabled nested detection so a whole-volume hit could not mask a smaller embedded match. The [missing-map control](evidence/run23hr6/space.txt) failed explicitly. These checks cover detection offsets. A match in unused space alone cannot prove the original filename or deletion.

## Data size, ownership and recovery after interruption

* [24 boundary observations](evidence/run23hr6/edges.txt) cover generated PDF-like signature data one byte below and above 16, 128, 256 and 1,025 MiB in every mode. They compare the preview endpoint's last byte and a full export hash. [Dense 4 GiB plus 4,097 bytes](evidence/run23hr6/large-and-interrupted.txt) covers SQLite chunks and the verified writer. The [high-size replay](evidence/run23hr6/over-4g.txt) passed the same 4,294,971,393-byte file through the saved search and export API on each mode. In Chromium, the [18 MB JPEG](evidence/run23hr6/large-preview.txt) and [49 MP PNG](evidence/run23hr6/pixels.txt) tests checked decoded pixels. A preview can downsample. No browser was asked to decode a 4 GiB picture.
* [Three PNGs and 2,051 PNGs](evidence/run23hr6/photorec72.txt) passed. The larger run had four 512-item batches and one three-item batch. Unsafe links were rejected. A 132 MiB WAV crossed two previous search boundaries. A complete staged source needs enough private space. Windowed fallback can miss a split candidate. PhotoRec currently drains after the child exits. Continuous draining while that child is active remains unfinished.
* The new trusted-name manifest compares known hashes and sizes against results. It cannot find data that no scanner located. The older direct text reference interface still uses its own option and argument bounds. Report parsing is incremental. Named metadata, decoder memory, the HFS catalog and bitmap parser, file paths and native temporary storage still have practical or implementation limits.
* [Broker transcripts](evidence/run23hr6/broker.txt) cover revoking undelete, scanning, lost-volume discovery and imaging. A persistent bad sector produced exactly one expected filler range at each tested sector width. Xel owns verified range receipts for Unearth imaging. Importing an unrelated stand-alone Unearth resume map is outside that proof.
* [Interrupted writes and sparse continuation](evidence/run23hr6/extended.txt) are separate from installation. [R5 state](evidence/run23hr6/state.txt) used a copied application database, seeded error, sentinel partial and map. Keep both data and private state. Restoring a copied state is a rollback test at application level. A real option 6 reinstall with missing private state cannot be guaranteed to preserve or reconstruct job history.

## Source and job checks

| Scenario | Evidence and scope |
| --- | --- |
| 210 recovery cases | Ten filesystems including HFSX, three search modes and seven paths. [Fast and manual drive tests](evidence/run23hr6/direct.txt), [saved images](evidence/run23hr6/saved.txt), [Advanced drives](evidence/run23hr6/advanced-direct.txt) and [Advanced images](evidence/run23hr6/advanced-saved.txt). 196 cases checked a preview and published data. The other 14 checked that uncertain ext4 records were withheld. The seven manual ext4 exports used explicit inspection. C and D+ are generated device channels. Combined uses each channel separately. |
| Absent ext4 journal | [14 workspace cases and two invalid volume selections](evidence/run23hr6/nojournal.txt). The selected fixture had existing deleted records. No guarantee that missing names can be reconstructed. |
| Search interruption | [Fast to Advanced](evidence/run23hr6/transition.txt) retained the selection. On [mixed FAT12 and ext2](evidence/run23hr6/mixed.txt), only the interrupted free-space method ran again. [Export recovery](evidence/run23hr6/retries.txt) retained the previous receipt when access changed. |
| Split video | [Previous failure](evidence/run23hr6/failed-video.txt) on 7421220. The RIFF header declared a file ending beyond a single scan buffer. ff51e9b hashes the suffix through checked reads. [All three replays](evidence/run23hr6/video.txt) exported a 147,473,762-byte AVI and a PDF with a split trailer once after interrupted scanning. |
| Partition limits | [A GPT with no entries, a false boot record, overlapping headers and a 160 MiB FAT16 volume](evidence/run23hr6/tables.txt). The 1 MiB step catches the aligned overlaps in the test. The additional 1.5 MiB start was missed. Treat discovered volumes as candidates. No partition table was repaired or written. |
| Reader isolation | [Offset and stale grant cases](evidence/run23hr6/slice.txt), [disconnect and CPU change](evidence/run23hr6/detach.txt), [six insertions and removals](evidence/run23hr6/insertion.txt). Fresh drives on the same socket could not append to an existing partial. |
| Imager recovery | [Three readers with injected errors](evidence/run23hr6/damage.txt), [1%, 40%, 99%](evidence/run23hr6/restart.txt) and [worker exit before fsync](evidence/run23hr6/flush.txt). The server stayed on. A power cut and loss of volatile caches are outside this test. |
| R5 to R6 | [12 automatic resumes](evidence/run23hr6/upgrade-image.txt) and [three real GNU ddrescue map resumes](evidence/run23hr6/ddmap.txt). Missing maps, maps with conflicting ranges and changed data were rejected. A separate stand-alone Unearth map cannot replace Xel's state. |
| Populated installer menu | [Options 3 and 6](evidence/run23hr6/menu.txt) used a populated R5 application database in all three modes. Two updates, a reinstall and a failed start preserved the compared private files and output hashes. R6 reopened the selection and preview with rescanning disabled. The fixture used a real ext4 state image for C and directories for D+ and Combined. The NAS API, runtime payload, service health and ownership were simulated. The unprivileged debugfs extraction cannot restore guest ownership. The lab reopened the extracted copy in a private directory. This does not certify the permissions on a live NAS. |

## Timing notes

[Six paired repeats per mode](evidence/run23hr6/paired-app.txt) alternated R5 and R6 with the same registered fixture and file checksums. Times for ready, registration, folder, first result, scan, preview, export and cancel are milliseconds. CPU is process time in seconds, peak resident memory is KiB, storage and reader traffic are bytes. Ready includes local fixture provisioning. It excludes TrueNAS boot. Other qualification work ran concurrently. D+ Fast search had a higher median, 603 ms against 420 ms. Combined was 520 ms against 331 ms. Verified reader traffic stayed equal. The distributions overlap. Keep this regression question open.

[A second set of 36 observations](evidence/run23hr6/paired-app-repeat.txt) started after the large boundary tests finished. Each cell below shows the R5 median followed by the R6 median in milliseconds. The higher D+ and Combined scan times did not repeat. The allocation map tests overlapped part of this batch. Neither set measures full VM startup or establishes a general speed improvement.

| Provider | Open folder | Fast scan | Preview |
| --- | --- | --- | --- |
| C | 1,013 to 1,048 | 339 to 355 | 478 to 435 |
| D+ | 996 to 893 | 403 to 308 | 447 to 477 |
| Combined | 1,345 to 952 | 344 to 339 | 478 to 485 |

[96 sets of four transfers](evidence/run23hr6/devices.txt) used 12 MiB per simulated device. The slow model costs 9 ms per seek and 100 MiB/s. The fast model uses 0.1 ms and 1,000 MiB/s. Ordered reads generated zero seeks. Four simultaneous jobs helped on independent readers. Raising the CPU budget from 2 to 10 did not improve the four-job slow median. [Six paired engine comparisons](evidence/run23hr6/overlap.txt) used the same generated input. One worker took a median 5.9504 s and two took 5.6578 s. The ranges overlapped. Both retained the same hashes. These samples do not predict the speed of a physical USB drive or justify always running every engine simultaneously.

## User controls

The [manual search tests](evidence/run23hr6/methods.txt) cover all nine choices in each mode in Chromium. They also check an incompatible input. [Saved PhotoRec lists](evidence/run23hr6/reopen.txt) were reopened on a fresh instance with rescanning forbidden.

The [event inventory](evidence/run23hr6/buttons.tsv) covers all 50 managed IDs in at least one mode, 49 in all three. The dedicated VM reset has no application to D+ alone. Of 94 IDs on the older page, 66 have click evidence. The 28 without recorded clicks are:

`menu`, `logout`, `theme`, `native-source`, `refresh-sources`, `once`, `remember`, `unblock`, `revoke`, `block`, `release`, `reconnect-a`, `reconnect-b`, `inventory`, `scan-connected`, `source-up`, `save-floor`, `preview`, `start`, `image-next`, `image-back`, `image-preview`, `image-edit`, `image-start`, `image-resume`, `image-compare`, `sample`, `resume`.

These IDs include demo and conditional controls. For example, the old image comparison is demo-only, and the report Resume depends on unreviewed interrupted state. Their absence in [108 route observations](evidence/run23hr6/bookmarks.tsv) does not certify every possible state. Managed controls with similar names have independent tests. See [events](evidence/run23hr6/actions.tsv), [additional workflows](evidence/run23hr6/extra-controls.txt), [Settings](evidence/run23hr6/settings.txt) and [browser checks](evidence/run23hr6/browser.txt). A successful click only proves event delivery. Follow the workflow assertions for actual effects.

## R5 continuity

Keep the original [R5 acceptance evidence](R5_CHECKS.md) at its recorded scope. These grouped entries map every earlier ID to affected R6 checks. A carried test does not certify the new ZIP independently.

| R5 IDs | R6 verification | Scope still to distinguish |
| --- | --- | --- |
| 01, 02, 03, 04 | 03, 04, 26, 37. Explorer, live browsing, image selection and verified copying | Real device latency |
| 05, 06, 07, 08, 09 | 25, 37. Folder state, current destination, Up, optional folder and shortcut actions | Older conditional controls |
| 10, 11, 12, 13, 14 | 31, 34, 37. Retry, keyboard controls, simulated allocation, separate VM editor | Installed resize with active jobs |
| 15, 16, 17, 18, 19 | 06 through 10, 19 through 24. Real metadata, partial evidence, discovery and merging | All filesystems on both live providers |
| 20, 21, 22 | 24, 25. Category controls, page changes, permission errors, disk full and retry | Full failure matrix on installed storage |
| 23 | 04, 37. Current seven Settings sections and event inventory | All dynamic actions and older IDs |
| 24, 25 | 05, 14, 25. Saved selection, filters, changed sources and replay | Populated installer migration |
| 26, 27, 28, 29 | 26 through 30, 33 through 35. Paired timings, writer interruption, three imagers and overlap | End-to-end timing and engine-specific restart cases |
| 30, 31, 32 | 30 through 32. Server progress, competing jobs, client reconnect and provider isolation | Distinguish client VM shutdown from a server shutdown |
