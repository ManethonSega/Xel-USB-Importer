## Run 23H-R6 | Working with the recovery page

1. Choose the correct drive or saved image. Use **Fast recovery** to look for names and folders first. Once it finishes, Advanced can extend that search if the source binding is unchanged.
2. **Advanced recovery** also searches by content. **Methods and scan details** lets you run an individual method. Lost FAT16 searches for a missing volume using that older filesystem. It never writes a partition table. Use whole-source search for broader coverage. Free space requires a readable allocation map.
3. For an Unearth signature search, leave types blank for all or enter comma-separated types. Embedded matches can duplicate content. PhotoRec scans its catalog and can filter incoming results by extension. The Dovecot pass runs separately because padding can obscure real image headers.
4. Check method warnings and the six file categories. A name starting with found- can be generated. **Compare with known filenames** checks a trusted text file with one relative path, byte length and SHA-256 per line, separated by colons. Multiple matches are alternative names. A checksum match confirms byte identity only.
5. Inspect a picture using Preview. Hex view deliberately shows byte values. A preview failure does not prove that the file is absent. Keep saved results and verified exports separate.
6. On the same page choose the destination and an optional new folder. Select **Recover selected**. Wait for the export report. Existing names are skipped. A completed search by itself writes no recovered files to that destination.
7. Save a named list for the image. To start over, confirm **Clear search results**. Named lists and exports remain. Keep the original image, private state and any partial image files.

[Current coverage and open items](RUN_23H_R6.md) · [Pictures of the controls](screenshots/run23hr6/README.md)

## Earlier recovery workflows

# Find and recover files

[Current recovery behavior and test evidence](R5_RECOVERY_FIXES.md) · [Current installer](../README.md#truenas-2510)

The following Run 20 notes describe earlier tools and preview limits. Use the linked update for current TrueNAS recovery.

## Scan a connected test drive

In **Import files**, select a healthy disposable drive by port and size, grant read access once and choose **Scan connected drive** before browsing. Check the drive and new server folder in the confirmation. The scan reads deleted records directly and writes possible matches under numbered names. Open the report to see the associated paths. A successful export proves that the saved bytes match the scan. A deleted file may already have lost some contents.

If the button is unavailable, check for a fresh drive review and destination access. After a confirmed interruption, a matching review can restart a scan in a new folder. Keep earlier results. An unresolved drive release stays on hold. For damaged media, prefer whole-disk imaging first. The [Run 23F record](evidence/run23/run23f.md) distinguishes connected scans from the separate saved-image checks.

## Work from a saved image

[Current Run 20 acceptance](RUN_20_ACCEPTANCE.md) · [Optional ext4 search](#experimental-repaired-unearth-extension-run-20)

Use an independently released, complete saved image. Verify its current identity, coverage, map and content before recovery. A historical report alone cannot establish that the saved file is still usable.

Xel USB Importer includes a recovery workspace in the offline browser app. Keep the original device disconnected. The current build works on saved ordinary raw images and cannot acquire a physical USB drive on the target server.

## Choose a source

Open **Images & recovery**. Choose a completed saved image, or expand **Register an existing raw image**. Choose an authorized folder, enter the exact filename and choose the correct logical sector size (512 or 4096 bytes). Supported extensions are `.img`, `.raw` and `.dd`. Registration reads the file and records its SHA-256. Wait for indexing to finish in **Jobs**, then return to the library.

If a source has incomplete coverage, review its image report before proceeding. This build blocks recovery from incomplete images. A registered file may have been incomplete before registration. A matching checksum only confirms agreement with the bytes originally registered.

## Search

**PhotoRec: whole image**, **PhotoRec: FAT16 free space** and **Find lost FAT16 partition** require a saved raw image, 512-byte sectors and confined Linux amd64 staging. For large images PhotoRec processes verified 128 MiB windows with 16 MiB overlap. Identical output bytes are deduplicated. Free-space mode supplies only mapped free bytes with zero padding and checks the result against a contiguous free extent. Native searches restart after a stop. A search can fail on the 512-file or 16 MiB native output budget. Use the streaming signature search for large contiguous candidates.

TestDisk can confirm one recognizable lost FAT16 partition anywhere in a larger image if the partition and lead-in fit its 128 MiB window. Xel separately checks the geometry and opens the original slice read-only. Ambiguous layouts are refused. No partition table is repaired. Use the authorized writer to export selected results.

**Next matches** and **Previous matches** move between groups of 500 signature matches. Sorting and filters apply within the current group. Selected IDs persist between groups. Check scan progress and any error before drawing conclusions from an empty group.

| Action | When to use it | What you get |
| --- | --- | --- |
| **Search for lost files** | You remember names or folders | Searches supported filesystem records. Deleted FAT16/FAT32 entries appear first when available. If there are no deleted names, Xel shows the existing entries and suggests a signature search. |
| **Browse image** | You need existing files or the original tree | Opens the existing file list. The recovery method menu switches between available lists. |
| **Search by signature** | A directory is missing, a volume is unreadable or filenames are gone | Scans the whole saved image, including allocated areas, for contiguous JPEG, PNG, GIF, PDF, WAV, AVI and WebP candidates. This path can work without a readable filesystem. |
| **Hex viewer** | You want to inspect a known offset | Read-only hexadecimal and ASCII view by byte offset. Each page contains up to 512 bytes, regardless of logical sector size. |

The file list can contain **existing** files, **deleted** directory records or **reconstructed** candidates depending on the selected method. A reconstructed candidate may be an existing file, a duplicate, a fragment or a false match. Xel uses an offset-based name because the original folder and name are unknown. It never assigns a speculative recovery percentage.

The signature search runs on the server. Progress shows sectors searched, active search time, result count and bytes. Remaining time is estimated after the first checkpoint. Pause at a checkpoint and choose **Resume search** to continue. Closing the page leaves the server working. After a server restart, reopen **Saved searches only**, select the image and choose **Review saved search**. Resume explicitly. The same account can return from another browser on the server. The server stores search progress and results in its private database. Individual checkboxes, filters and your preview are local to the current view.

## Review and recover

1. Filter by picture, video, audio, document, archive or other type. Search a path, choose a size range or set a modification date. A date filter excludes undated files, including signature matches. Type groups use filename extensions. A file appearing under Pictures does not imply it can be previewed.
2. Choose file list, file tiles, folder contents or folder tiles. Choose **Load thumbnails** in a tile view to preview up to eight eligible pictures on that page. Use the **Path** panel to step into folders. Selecting a folder includes its descendants. Select a filename for details, then **Preview contents** for plain text or supported small images. Use **Hex & ASCII** to inspect file bytes.
3. **Select listed files only** replaces the selection with the files on the current page (up to 100). Checkboxes allow a selection across pages. **All entries for this method** includes hidden matches. For an active signature search, all means the current snapshot at submission. Newly discovered files require a separate selection.
4. Use **Choose destination** to jump to the output controls. Choose **Change folder**, browse an authorized destination, and enter a fresh recovery folder name. Check the selection summary and start recovery. The writer reserves capacity and refuses existing output names. It keeps existing paths where available. Reconstructed files have generated names. Avoid the original device and preserve a separate backup.
5. Check **Jobs** for progress. The server queues recovery of the same image until its signature search pauses or finishes. Pause the search to recover an early selection. For a large image, pause first if a preview slot is busy. **View report** shows output files and digests. A completed recovery offers **Open recovery folder** to navigate to the destination in Xel.

A verified output means Xel read back the bytes it wrote. A corrupt file can still match the bytes in the image. Keep the original and the image until the recovered files have been checked.

## Limits of this build

| Area | Current scope |
| --- | --- |
| Source integrity | Ordinary files with authorized root and identity checks. Small images use a sealed snapshot. Larger images require a registered chunk digest catalog. The reader uses signed 64-bit offsets. Disk space, digest metadata, database size and verification time constrain usable size. The high-offset test uses a sparse file. |
| Search bounds | One background signature stream. SQLite persists up to 4,096 new results per transaction and resumes within a 16 MiB interval when necessary. Contiguous matches may span many checkpoints. A visible limit leaves the search incomplete. Excessive signature density stops scanning. Running time and memory have no commercial benchmark. |
| Recognition | Header and end-marker matching or RIFF length checks. Nested markers, fragmentation, corruption and missing terminators can produce incomplete results. No general free-space-only mode. The sample free-space option only covers the bundled synthetic demonstration. |
| Structure | Native saved-image extraction on supported FAT16, FAT32, exFAT, NTFS and ext4 fixtures, including generated multi-volume examples. The connected reader supports limited FAT, exFAT and NTFS deleted-record searches. Read the status of each volume separately. No general lost-partition rebuild, APFS, HFS+, ReFS or post-format tree reconstruction. |
| Previews | First 4 KiB of plain UTF-8 text, bounded JPEG and PNG up to 512 KiB, 12 million pixels and 8,192 pixels per dimension. Other files use metadata or hex. Tile view loads up to eight eligible thumbnails on request. There is no full thumbnail library, media playback, camera reconstruction, video repair, professional RAW decoding or comprehensive signature database. |
| Other storage | No RAID or Storage Spaces reconstruction, SSH discovery, mobile device acquisition, virtual filesystem mounting, Time Machine integration, DMG/VHD/VHDX conversion or BitLocker unlocking. Never enter a password or recovery key into a search or filename field. |
| Hardware and utility features | Hardware acceptance on the Lenovo server remains open, including direct scans, device health and bad-sector controls. No macOS utilities or desktop licensing are included. |
| Sessions | Search results persist for each image digest on this server. They do not use another application's session format. Queued recovery and signature scanning have separate controls. Interrupted recovery writes need a fresh output folder. |

## Development evidence

The [scan integration tests](../tests/test_recovery_scan.py) exercise a non-demo raw image, split signatures, saved checkpoints, a recovered byte comparison, malformed selections, changes to the saved source, authorization loss, hex boundaries and checkpoint boundaries. [Run 23 tests](../tests/test_run23.py) cover 5,001 matches, late-page export after restart, low space, high offsets and rollback. The [browser test](../tests/browser_smoke.py) exercises desktop and mobile flows. The [standalone package test](../deployment/standalone/test_image.sh) repeats the scan integration tests inside the offline container. Back up application metadata before upgrading. Schema 16 adds the paged scan_matches table and retains earlier search records. Use a matching pre-upgrade backup if rolling back the database.

[Recovery gallery](screenshots/recovery-0.11.1/README.md) · [Test evidence](evidence/recovery-0.11.1/README.md) · [Hardware checklist](ACCEPTANCE.md)


## Experimental repaired Unearth extension (Run 20)

The [accepted saved-image integration](RUN_20_ACCEPTANCE.md) uses TSK to validate the volume. Unearth can then search eligible ext4 volumes. A matching copy and read-back hash verifies the transfer. Only an independent reference can establish that the exported bytes match the original.

The experimental Unearth path now streams catalog-verified ranges for saved images using the shared verified reader. Actual confined qualification covers a complete 1.074 GB image; per-worker read/time/output quotas still apply and may stop searches. A narrow opt-in ext4 text-content correlation fallback yields explicit unverified candidates (original name, size and integrity inferred/unknown; deletion unknown). Botein.txt matched the independent original exactly in the benchmark, but the strict metadata-only benchmark remains negative. See the current native window limits above. [Exact tests and limitations](REPAIRED_UNEARTH_INTEGRATION.md#exact-hosted-qualification-21-december-2026).

For fork revision `eaf4ab7`, set independent PATH:SIZE:SHA256 references and optional unverified inspection before starting a search. Metadata-only candidates are report-only by default; the UI counts them separately from selectable bytes. Explicit inspection may export overwritten bytes, never original proof. Reference-backed exports require exact matching path/length/digest. Completed search settings and history are retained (including empty results); changed settings cannot replace the scan. [Current contract](REPAIRED_UNEARTH_INTEGRATION.md#latest-qualified-main-contract-update-21-december-2026).


### Standalone experimental adoption procedure (22 December 2026)

The exact repaired fork is bundled in the development package. Each search requires explicit selection. Enable only in a disposable private guest with `XEL_EXPERIMENTAL_UNEARTH=1`, the verified root-owned manifest and private staged tmpfs. Register and checksum the complete saved image; use TSK for allocated files and select the ext4 candidate search to start Unearth. Default metadata reports are not exportable as original data. Optional independent reference syntax is `relative/path.txt:byte-length:sha256`; supply only a genuinely independent reference. Reference arguments may be visible to privileged guest-host observers. Explicit inspection may export overwritten bytes, clearly labeled unverified. For large cached candidates, preview is refused; selected export verifies all current source chunks and the whole digest before creating the destination, retains final verification, and never overwrites an existing folder. [Exact procedure and open gates](REPAIRED_UNEARTH_INTEGRATION.md#standalone-adoption-candidate-22-december-2026).

## Historical development checkpoints

These earlier results describe past revisions. The current operating instructions above supersede the earlier status messages.

**Run 20 disposable software/lab gate: PASS, 21 December 2026.** [Exact closure and limitations](RUN_20.md#run-20-disposable-software-and-laboratory-closure). Exact implementation `d02cef363b14b6aa04c634908b1ba74904db4bc6` passed 370 tests and all six hosted jobs after one unchanged benchmark failed-job rerun; active qualified implementation promoted by lease. Strict F/H register unchanged. At this checkpoint main still contained Run 19. Run 20 has since been consolidated. Earlier staged statuses below are historical.

**Historical checkpoint:** Exact 0104c4f actual installed native recovery, independent DFTT writer, C/SMB saved-image browser recovery, NIST exFAT, large/multi-volume and full virtual lab passed. Later mobile browser failed stale availability on large 4Kn registration; independent reload skipped. Corrected click-time authorization refresh with focused deterministic test; exact next candidate pending. [Evidence](RUN_20.md#actual-integrated-native-recovery-and-library-race).

**Historical checkpoint:** Exact 800a977 failed regression/build because the locally tested native helper update was omitted from its commit. Direct descendant restores the exact helper blob, all materialized source hashes audited. [Exact evidence and correction](RUN_20.md#corrected-commit-assembly). No qualification/promotion yet.

**Current (21 December 2026):** Exact 9d4dbb1 confined worker and actual independent DFTT #11 diagnostics passed, all three virtual jobs and standalone build passed. Standalone browser regression failed at disabled saved-image Browse button; independent reload skipped. The new isolated descendant integrates bounded TestDisk/PhotoRec into saved-image admission, selected verified writing and installed HTTPS tests. Exact hosted qualification pending; no active promotion. [Evidence and next action](RUN_20.md#confined-worker-actual-results-and-final-integration-candidate).

**Current (21 December 2026):** Exact d24beae packaged/three virtual jobs passed; regression genuine browser recovery passed before test manifest path defect; offline reload skipped. Corrected native clone server harness and actual NIST exFAT exact 4396 bytes, 11 earlier DFTT exact and three diagnostic mismatches rechecked. Actual hosted TestDisk/PhotoRec fixed diagnostics successful and Landlock ABI8 probe; new bounded confined helper staged for qualification, generic operator integration still open. [Evidence and next action](RUN_20.md#21-december-2026-hosted-second-milestone-exfat-and-confined-engine-candidate).

**Current (21 December 2026):** First exact staged candidate failed two standalone jobs on independent FAT metadata; three virtual jobs passed. Corrected descendant actually recovers 11 independent FAT/NTFS cases (including ADS), three known fragmented mismatches, source hashes unchanged, 94 focused tests passed. Exact hosted native/browser/reload and generic TestDisk/PhotoRec sandbox and integration remain open; no qualification or promotion yet. See [current evidence and handoff](RUN_20.md#21-december-2026-corrected-native-metadata-milestone-actual-local-evidence).

**Historical Run 20 partial candidate:** [status and limitations](RUN_20.md). Library historical completion is distinct from current eligibility; identity/map checks are not a current full hash. Deleted and reconstructed output bytes can match the copied candidate without proving its original integrity. Bounded FAT and NTFS deleted metadata (including separately exported ADS) have actual independent measured local evidence. Generic PhotoRec and TestDisk and reviewed acquisition automatic chaining remain gated.

**Run 19 disposable-lab gate:** [actual saved-image and map proof](RUN_19.md#run-19-disposable-lab-exit-and-remaining-safety-constraints). Completed acquisition of a selected region is not a complete disk image. Genuine complete coverage, independently released source, immutable saved-image identity and verified map/content digests are the input contract; incomplete/changed/uncommitted or uncertain-release images cannot be promoted to verified recovery inputs. A report is historical, not proof of present integrity. No physical raw USB activation or Run 20 implementation.
## Run 21 catalog, saved search and bounded preview

Open **Images & recovery**, choose a current eligible saved image, then browse or search. Xel stores a scoped FTS5 catalog for that user and image. A saved search stores filter state, not recovered file contents and not a proprietary recovery session. Revoking the destination/image grant makes the catalog and its sessions unavailable.

The preview button handles bounded text, PNG/JPEG and hex locally. Complete media or RAW candidates up to 512 KiB may use the installed FFmpeg/ffprobe or LibRaw worker. The worker receives a private copy of already authorized saved-file bytes under Landlock and seccomp restrictions. It has fixed arguments, no HTTP protocol, no arbitrary codec option and does not repair or modify the image. If confinement is unavailable, the preview is refused. A preview failure means unsupported or unsafe-to-preview, not that recovery failed.

VHD/VHDX/DMG, EWF, APFS and BitLocker are not ordinary Xel recovery formats in this build. Run 21 tested their candidate metadata tools but did not adopt them as readers. Do not rename a file or bypass the allowlist to force a parser.

[Run 21 evidence and engine decisions](RUN_21.md)
