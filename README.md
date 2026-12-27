# Xel USB Importer

Xel imports files, creates disk images and recovers data offline on **TrueNAS Community Edition 25.10**. The browser controls work on the server. You can close it while an import runs.

> **Run 23 software tests passed for C and D+.** The [tested package](docs/evidence/run23/release.md) is ready for controlled trials with disposable drives. The Lenovo server and real USB ports still need Run 24. Keep original drives disconnected.

## Choose what to save

Browse a connected drive read-only, much like a file explorer. Open a volume and navigate its folders before choosing how to save it.

* **Copy files to the NAS** to keep the accessible files and folder structure. You can also select individual files or folders.
* **Create a complete disk image** if you want to look for lost or deleted files later. A full image includes unallocated space that a file copy leaves behind. Check the coverage report for unreadable sectors.

After releasing the drive, open the saved image in the image library. Browse its folders and copy files out, or scan the image for lost or deleted files. Save recovered files separately. Recovery depends on which data survived.

**Deferred for this release.** BitLocker unlocking, VHD, VHDX and DMG files, and advanced recovery on APFS, HFS+ and ReFS. The decision retains connected-drive browsing, verified NAS copies, whole-disk imaging, Xel raw-image browsing and deleted-file recovery. All data protection checks still apply.

[Core workflow and acceptance criteria](docs/REQUIREMENTS.md#core-workflow) · [Current recovery limits](docs/RECOVERY.md#limits-of-this-build)

## Run 23 | Two drives, large folders and deleted files

[Software results](docs/evidence/run23/release.md) · [All 44 requirements](docs/evidence/run23/software.md) · [Setup and rollback](docs/RUN_23_SETUP.md) · [Package identifiers](docs/evidence/run23/receipt-cd90b59.json)

**C** runs the app in a virtual machine. **D+** runs it in a container with a separate service that controls drive access. Both support two independent drives on separate USB ports. Each job has its own progress and output folder.

Use disposable drives only. For each drive, choose **Scan connected drive** first if you need deleted files. Browsing uses the same one-time read permission. If you have already browsed, wait for a fresh review or scan a saved image.

* **Two drives.** Use separate USB ports. No dock is needed. In C, give the virtual machine access to both ports. In D+, enable the installed access helper. Each source needs its own independent review and destination. C accepts a second trusted profile named `profile-2.json` beside `profile.json`. D+ uses separate reviewed slots. Browse each drive, select what to copy and start each import. Check each job separately.
* **If a drive disconnects**, leave the other job running. Return the original drive. Automatic continuation requires a matching source, selection, destination and current permissions. Xel checks more than the port. A mismatch keeps the job waiting. Leave a job on hold if the drive cannot be identified confidently. A deliberate pause or cancellation stays in effect.
* **To recover deleted files without imaging**, use a healthy test drive. Under **Import files**, choose the drive and select **Scan connected drive** before browsing. Confirm the drive and output folder. This consumes a fresh review with a separate approved `recovery_folder`. If unavailable, renew the review or use a saved image. For a failing source, image first.
* The direct scan looks for deleted records on readable FAT16, FAT32, exFAT and NTFS volumes. It saves possible matches under numbered names in a new server folder. The report links these names to the recovered metadata. Verification checks the saved bytes. The original deleted file may already have been damaged or overwritten. If an interrupted scan saved its drive checks and confirmed release, a fresh matching review can restart it in a separate folder. Stop automatic continuation in History to cancel the restart. Earlier results stay in place.
* **Check the report** before disconnecting a source. Review failed, skipped and outstanding items. A file can appear in the destination just before its final check. Treat it as unfinished until verified. Preserve existing files when a name conflicts. Correct missing permissions or disk space before continuing.

### Large folders and reports

The 100,000-entry cutoff and the 32 MiB total listing cutoff have been removed from the native file browser. Xel indexes large lists in private temporary storage. It shows 256 entries at a time. Search covers the full list, including files beyond the first page. Keep **Import all accessible volumes and files** checked to copy the whole accessible tree. Clear it to select specific folders or files.

The reader found all 1,000,000 entries on a generated test drive. A separate read reached a file 600 folders deep. On both installations, a second test browsed 1,000,422 entries and copied a selected folder containing 321 files, including one over 4 GB. Every file matched after an interruption. The [test record](docs/evidence/run23/release.md) distinguishes what was listed, queued, copied and verified. Disk space, time, permissions, name lengths and filesystem rules still matter. If a listing fails, keep the original and check the reported cause.

For large jobs, open the report for the totals and download the complete CSV, JSON or text record for individual paths. A retained file has a saved record from an interrupted job. Xel checks it again before crediting it to a completed transfer.

[Selecting a folder on the million-entry drive](docs/evidence/run23/cd90b59-large-selection.png) · [Checking recovery before imaging](docs/evidence/run23/cd90b59-after-imaging.png) · [Browsing the saved image](docs/evidence/run23/cd90b59-saved-image.png)

### Start later or recover after imaging

* To delay a file import or a connected scan, open **Schedule and free space** and choose a local start time while the current drive approval is valid (up to 15 minutes). Leave the drive connected. A change to the source, permissions or available space can prevent the job from starting. Check **Jobs** after a missed start. Leave the time blank to start immediately.
* For a complete image, open **Retries, recovery and schedule** and choose **Recover deleted metadata** under **After acquisition**. Review the destination, then start imaging. Xel checks the saved image and waits for confirmed release of the original before running linked recovery. If coverage is incomplete or there is too little space, review the report before continuing. A selected range cannot start this automatic recovery.
* To move an interrupted Xel signature search, stop the service and follow the [backup and restore instructions](docs/RUN_23_SETUP.md). Keep the original saved image available. Restore the private application state, review the archive location, then reopen the search. Some external scanners require a fresh attempt.

[Earlier Run 23F measurements](docs/evidence/run23/run23f.md) document the first two-drive tests and the limits that prompted these changes.

## Earlier Run 23 package (addf317) | File Explorer, large images and offline setup

C and D+ each browsed and copied both volumes of a test drive, imaged the same drive, released it and recovered files from the saved image. [Qualification results](docs/evidence/run23/README.md) separate those browser tests from the [clean installations and handovers](docs/evidence/run23/installation.md). C now distinguishes the mount broker's unrelated virtual disks from a changed USB drive. When an import pauses during mount setup, the broker requires the supervisor to close any directory handle in transit before unmounting.

[Candidate source](https://github.com/ManethonSega/Xel-USB-Importer/tree/addf3178a92f2617f6131840b8cb452362ede82e) · [Qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52132418938) · [Package receipt](docs/evidence/run23/receipt-addf317.json) · [Advisory review](docs/evidence/run23/applicability.md)

[Connected drive](docs/evidence/run23/run23-connected.png) · [Saved image](docs/evidence/run23/run23-saved.png) · [Offline setup and rollback](docs/RUN_23_SETUP.md)

1. **Browse a connected drive.** In **Import files**, choose the drive and authorize read-only access. Select **Browse approved contents**. Choose **Folder contents** and open a volume. Use the folder path or **Up** to go back. Switch to **All paths** to search across the inventory. Sort by path, name or largest first.
2. **Save to the NAS.** Leave all volumes selected for a complete file import or choose files and folders. Preview and start the verified import. To preserve deleted data too, start a separate whole-disk imaging job. Keep its map and check that all sectors were read before relying on the image.
3. **Work without the drive.** After release, open **Images & recovery**, choose the saved image and select **Browse image**. Use **Folder contents** or **Folder tiles**, select what you want and extract it to a new folder. For a partial export, clear **All entries for this method** before selecting items. Opening a folder or filtering the list alone leaves the broader selection intact. Use **Search for lost files** for deleted names, then **Search by signature** for unnamed content. Review candidates before saving them separately.

The verified reader can address offsets above 4 TiB. PhotoRec now reads large saved images in overlapping sections. TestDisk can confirm a lost FAT16 partition beyond the old 128 MiB input boundary. Signature searches can retain more than 4,096 matches and follow contiguous files beyond 64 MiB. Use **Next matches** to review another group without losing your selection.

**What the tests cover.** The [Run 23 record](docs/evidence/run23/README.md) includes actual saved-image scans of 1 GiB and 8 GiB plus one sector, a verified 81 MiB export and a separate sparse high-offset read. The two-volume browser workflow uses 136 MiB of disposable data. None of these trials used your server.

**Scale and recovery limits.** A sparse high-offset test does not measure a full multi-terabyte scan. Native output, memory, integrity and free-space checks still apply. Some fragmented or overwritten files cannot be recovered. See the [recovery guide](docs/RECOVERY.md#limits-of-this-build) and [C and D+ test record](docs/evidence/run23/README.md) before using a development package.

**Clean installation.** All [eight clean installation trials](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52136881593) and the [independent offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52132418938/job/161216342118) passed. C and D+ each passed trusted LAN setup, a verified four-volume copy and a stopped switch to the other method and back. Full and selected imports continued without a second approval. The tests used generated drives, Linux VMs and a private SMB export. See the [remaining software requirements](docs/evidence/run23/README.md#software-reassessment).

**Package updates.** TestDisk and PhotoRec 7.2 use the NTFS 2026.12.17 library. Preview tools use FFmpeg 9.1 and a pinned LibRaw build. The archive carries source hashes, notices and build instructions. The Linux VM, Docker, scoped NAS mount, certificate and policy for the selected method are external prerequisites. D+ starts disabled. Switching methods requires stopped workers, a backup and fresh port and destination checks.

## Run 22.5 for C and D+

**Automatic continuation is on by default for mounted file imports.** One approval covers the selected files across one or more volumes of the same drive. After an unexpected interruption, reconnect it to the same port or dock slot. Xel checks the drive, selection, destination and saved files, then continues in the original folder. You do not need to sign in again, repeat **Allow once** or rebuild the selection.

### Start and continue an import

1. Use the configured C guest or enable D+ in Settings. D+ starts disabled and remembers your choice. Automatic continuation never switches D+ on.
2. Open **Import files**, select the drive and choose **Allow once**. Use an authorized destination. Xel fills in the assigned import folder.
3. Keep **Import all accessible volumes and files** checked, or browse and select files and folders across partitions. Choose **Preview import**, review free space and exclusions, then choose **Start verified import**.
4. Open **Jobs** to follow progress and view reports. If the drive disconnects after the initial content checks, return it to the same slot. Xel verifies completed files, copies missing files and continues to volumes it had not reached. A partially copied file can be copied again. Verified files keep their original destination identities.

**To stop**, use **Stop and keep files** or **Cancel** while the job runs. While disconnected, use **Jobs → Stop automatic continuation**. A deliberate stop stays in effect. Revoking access or disabling D+ also prevents unattended restart.

**When Xel waits**, check the job report. It needs a fresh read-only connection, proof that the old worker released the device, the original selection and an unchanged authorized folder. It holds the transfer if the initial checks never finished, the contents changed or release cannot be confirmed. Existing output stays in place. This behavior applies to new mounted file imports. Disk imaging and saved-image recovery keep their own controls.

### What changed in Run 22.5

| Area | Behavior |
| --- | --- |
| Source detection | The port of the TrueNAS SCALE 22.12 import workflow uses offline `blkid` and partition checks for FAT16, FAT32, exFAT, NTFS and ext4. Unsafe or ambiguous mounts are refused. |
| C and D+ | C uses a guest with a dedicated USB controller. D+ tracks each attachment separately and can run two independent imports while a third waits. A separate service mounts only authorized partitions read-only. |
| Selection and names | A paged inventory supports whole drives and selections across volumes. Xel preserves folder structure and records original names, timestamp precision, exclusions and collisions. |
| Copy and verification | The bundled `rsync` copies into staging. Xel checks SHA-256 against the source before publishing without replacement. The native TSK path remains available for separately eligible imports. |
| Progress and recovery | The Jobs page shows published files, progress, stops and linked attempts. Xel checks every selected volume before writing and rechecks saved output before reuse. This adds source reads, especially on large drives. |
| Offline distribution | The package includes locked tools, checksums, license notices and the service modules. Independent reload checks the archive on a clean runner. |

[Automatic continuation tests and limits](docs/evidence/run22-5/automatic-continuation.md) · [Jobs screenshot](docs/evidence/run22-5/browser/automatic-jobs.png) · [Run 22.5 plan](docs/RUN_22_5.md) · [Original 16 tasks](docs/evidence/run22-5/private-server.md) · [Earlier performance measurements](docs/evidence/run22-5/private-server.md#t14-performance-decision)

[Tested implementation](https://github.com/ManethonSega/Xel-USB-Importer/tree/f7f6034109c93a7ede3f17ac97b2b59a72db71e5) · [Development bundle](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52083750922/artifacts/17965973983) · [Build and independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52083750922) · [Package receipt](docs/evidence/run22-5/offline-automatic.json)

<details>
<summary>Earlier Run 22.5 development checkpoints</summary>

These results apply only to the listed revisions. The [26 December package](docs/evidence/run22-5/offline-candidate.json) at `6345d24` predates automatic multi-volume continuation.

[Browser evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51978130919) on `6067b00` includes a 98-file fresh import with 11 prior files preserved and a separate crash with seven verifiable receipts. [Four matched comparisons per method](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51978130967) on the 33-file tree measured median mounted rsync times of 26.33 seconds for C and 25.35 seconds for D+. Native TSK medians were 74.36 and 71.48 seconds respectively. These measurements do not establish large-workload performance.

**Earlier 26 December work branch results.** Full and selected mounted rsync imports passed the [ordinary app browser test for both methods](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51951083404) against a generated ext4 volume and CIFS. [Two-device teardown and restart](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51951458589) passed with real loop workers and modeled USB observations. The installed host path, full import resume, scored performance and final package remain open. See the [evidence and review findings](docs/evidence/run22-5/README.md#mounted-queue-and-generation-restart-26-december-2026). Earlier checkpoint notes below describe their individual revisions.

[Direct TrueNAS SCALE 22.12 disk import port and verified rsync](docs/RUN_22_5.md) covers automatic detection, private read-only mounts, filenames and timestamps, multiple drives, progress and recovery from interruption. The design includes the later [main benchmark failure](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51587565634/job/159444653293) at 30 of 33 verified files. Independent reload was skipped on that main run. The full new port remains unfinished. The work branch can execute verified mounted rsync in disposable reviews. The active runtime still uses the earlier route.

**T02:** corrected cumulative native broker budgets and parser rotation in `9da8f02`; independent Copilot Fusion re-review passed. All 31 focused tests and the local full regression (459 tests, 15 skips) passed. The first corrected hosted benchmark completed all four Xel trials (42.110 to 42.879 s, unchanged source), but both hosted regression and package jobs subsequently failed at an outdated concurrency test wrapper. Test-only correction `20eed52` preserves the reserve callback and received a further independent PASS. All four repeated hosted trials (59.930 to 60.487 s), the exact candidate regression, package build and all three [virtual laboratories](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51766641209) passed. The [independent archive reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51766641157/job/160042393954) passed all offline, installed and D+ browser/acquisition cases. **T02 complete: 6/6 exact candidate jobs passed.** The active branch points to exact qualified `20eed52`; later port work is separate and unqualified.

**Earlier development checkpoints**

Counts below refer to their respective revisions.

- **T04-T05:** scoped C/D+ fixture transports, partition validation, exact dirty/ambiguous checks and real private read-only mount feasibility. FAT16/32 clean markers verify both allocation tables, exFAT verifies both boot regions and checksums; NTFS now has a non-root hibernation check and an exact sealed laboratory scope binding (128 MiB maximum), not a live-media grant. Real deployment grants remain open.
- **T06-T07:** approved independent-generation control and durable journal, exact partition event controls, two-slot kernel DAC/exclusivity, journal-driven exact acknowledgement, same-port distinct LUN identity, selective uncertain release and fresh Disable/Enable lifecycle passed. Sega approved the separate lab-only root CAP_SYS_ADMIN broker; actual limited brokers mounted and released independent scoped sources, with capability-free consumers and unchanged source bytes. Ordinary D+ host/manager/worker and C guest integration is still open.
- **T08:** v15 backup/rollback, bounded SQLite inventory paging, unselected sibling collision checks and reversible raw names. Actual 600-file/80-level inventory and multi-page import tests passed. Native timestamp interpretation and paged API remain open.
- **T09-T10:** fixed rsync batches, sealed NUL input, independent SHA-256 verification, no-replace publication and file/directory mtime readback. The [actual isolated broker lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51781261588) passed 20 whole/selected import scenarios across ext4 (512/4096 sectors), FAT16, FAT32, exFAT and NTFS (512 sectors). Capability-free readers stayed outside the broker namespace with exact read-only mount descriptor evidence. Labels C/D+ are inherited-lease lab cases, not the ordinary deployed routes. Pinned offline blkid/rsync stage passed; full offline artifact, real reservations and normal browser routes remain open. [Twenty actual SMB whole/selected cases](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51782810368) passed across all five filesystems on an independent isolated Samba server, including server-side hash and directory verification and no-replace conflict preservation. Full SMB/ACL fault qualification remains open.
- **T11:** real rsync cancellation reaped the process group, preserved the interrupted stage/manifest and allowed a fresh reviewed disposable plan to complete. Local fresh-review interrupted publication acknowledgement controls also passed; partial published-job recovery, packaged resume and orphan quarantine remain open.

**Continuation, 26 December:** ordinary C now has a candidate root-owned independent profile consumed through the standard HTTP app and authority service, without a test-only composition callback. Both preview and import receipts bind the same authority epoch, observation, operator and exact CIFS destination. A withdrawn or changed review cannot revive its companion receipt. Direct D+ import requests refresh the deployment review without needing a preceding setup request. The private D+ journal now refuses lost/corrupt state and durably retires acknowledged generations across controller restarts; its admission bound reserves room for teardown. Independent same-model adversarial reviews of the C profile and D+ journal corrections passed in their narrow scope. This is not live C guest or ordinary multi-device D+ qualification. A hosted real CIFS writer-identity check and unscored mounted fixture timing collection are added, and the offline runtime gate now includes the new local contract tests. Exact work `7eb88d6` passed [185/185 focused hosted tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51924710959), [real slot isolation](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51924710882) and [locked offline tools](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51924710802). Broader local regression: 572 cases, 546 passes, 26 environment skips. The [new actual CIFS writer check failed](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51924710846) before mounted copies; the generated ancestor was search-only (0711) instead of readable by the authority peer. The corrected lab separates the private Samba configuration from its readable `/mnt` destination ancestor, without changing production permission checks. The corrected exact work `fe8663b` passed [186/186 focused tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51925054971) and the [real independent C CIFS writer plus all 40 mounted local/SMB fixture cases](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51925054960). A standard-app HTTPS browser fixture using actual root-owned profile, native peer transport, real CIFS and controlled read-only loop discovery is added for full, selected and revoked operations. Its exact hosted result is recorded below. This does not yet qualify a genuine C guest or either ordinary mounted-rsync deployment.

**Later 26 December checkpoint:** exact `c7377f0` passed [199/199 focused hosted tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51927723530), [the ordinary C app HTTPS fixture](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51927723540) (desktop full, mobile selected, operator-revoked, actual peer native reader and independent SMB bytes), and the [40-case mounted matrix](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51927723557). The independent C checker retains a fixed unprivileged process but reopens the exact CIFS path per request, avoiding the earlier native inventory timeout; both companion receipts remain sticky. D+ stale-review admission, initial/resume digest and failed/pending renewal replay defects were corrected and independently reviewed in scope. Exact `508811e` passed [all four actual CIFS publication-loss cases and eight original 33-file mounted trials](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51928765757). A fresh process rehashed and acknowledged the same retained file or denied altered bytes without rewriting it, on the same held generated mount. Original workload: 33 files, 33,579,034 verified bytes per trial, local 1.091–1.173 s and CIFS 2.095–2.154 s from mount start through confirmed release/source oracle. This is diagnostic, not scored ordinary TSK-versus-rsync performance. [Exact hosted scale lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51929688930) passed 100,001 entries (391 pages) and a separate 40,044-entry, 41,880,000-byte raw-path workload (157 pages), with independent path/ordinal checks. The reported initial high-water RSS inherited the pre-execution fixture launcher allocation; a separate local actual scanner test measured roughly 20–24 MiB current-image peak, and the [corrected hosted run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51930470454) measured 25,892 and 29,904 KiB, respectively, in the actual reader. The long-path manifest still requires separate disk-capacity planning. The first [standalone package checkpoint](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51927289945) failed because the Docker build context excluded the required inputs; the corrected [build and independent reload checkpoint](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51927826950) passed the full regression and bundled runtime build, including all six normal packaged D+ HTTPS fixture cases (full/selected import and imaging, imaging pause/resume and cancel). [Independent clean-runner offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51927826950/job/160557618043) passed, including repeated all-six packaged D+ cases, verified offline guest installation/uninstall retention, stopped mode handoff, backups/restore and revalidation. The completed checkpoint is exact `2f38a64`, not the complete mounted-port package. An additional ordinary D+ paused-review withdrawal correction keeps only the exact stopped released context for a new independent receipt and operator intent, rejects old and superseded receipts, and refuses retained context on uncertainty. Local 69/70 passes (one local socket skip); independent narrow review passed. Exact `74dc416` passed [200/200 hosted focused tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51931843673) and [all three ordinary C browser fixtures again](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51931843915). [New exact D+ packaged browser and offline reload checkpoint](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51931843909) in progress; no process restart or replug qualification. Separate generated 10,000 small-file, mixed 1 GiB and dense 4 GiB + 1 MiB mounted-payload diagnostics now have an explicit hosted matrix; no results or scored comparison before execution. Full ordinary mounted C/D+, real generation routing, T11 restart/remount, large and mixed performance qualification, release acceptance and external second-model critical review remain open. No active/main promotion.

The [exact hosted focused regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51782810379) passed 154/154 tests without skips (107 Run 22.5, 20 C authority, 15 D+ authority and 12 Run 14). A busy C rejection no longer consumes the next one-use receipt. Mounted publication refuses replaced destination ancestors using the exact acknowledged directory identities. Broader local regression: 554 executed test cases, 528 passes and 26 environment-related skips; not a substitute for the full hosted release gates. The active T02 candidate remains unchanged. See the [living evidence](docs/evidence/run22-5/README.md) and [task checklist](tasks/todo.md#run-225-implementation-checklist).

**Further hosted diagnostics:** exact `6c50f74` [mixed 1 GiB and dense >4 GiB](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51932895083) fixtures verified independent local/CIFS hashes and unchanged source. The 10,000-file job subsequently passed as recorded below. Repeated mounted copies passed, but deferred release bookkeeping failed on an already confirmed and reusable loop name; fixed with independent review and two regression tests, full repeat required. No scored integrated performance claim.

**Corrected repeat:** exact `c3da66a` [202/202 focused hosted tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51933477263) and [complete mounted/scale repeat](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51933477260) passed with confirmed release. The exact `74dc416` [runtime build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51931843909/job/160562408306) passed all six normal packaged D+ cases, including enhanced review-withdrawal/same-CID renewal and pause/resume. Full regression subsequently passed; independent offline reload was still pending at the next checkpoint. No ordinary mounted-route acceptance.

**Further review and qualification:** [all three generated payload diagnostics](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51932895083) passed, including 10,000 files in 191.962 s local and 330.395 s CIFS. This measures disposable mounted fixture throughput, not the ordinary deployment comparison. Separate-model reviews identified additional C checker exit/ownership and direct D+ renewal intent defects. Reproduced and corrected; combined local 93 passes/2 environment skips, final narrow independent reviews passed. The next actual package includes those corrections and direct supersession browser coverage. [Detailed evidence](docs/evidence/run22-5/README.md#critical-second-model-review-and-further-runtime-correction). Still 3/16 accepted. The [exact corrected `fdb1614` focused hosted suite](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51934468733) passed 206/206 without skips. The [fourth package checkpoint](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51934468736), [C browser](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51934468922) and [mount repeat](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51934468682) were initiated. C browser and mount repeat passed on the exact candidate (3/3 desktop/mobile/withdrawal cases, 40 mounted copies, 4 publication recovery cases, 8 original corpus trials, 2 scale inventories and confirmed release); broader local regression 562/588 pass (26 environment/tool skips, zero failures); fourth package build/reload remains separate.

</details>

## Run 22 qualified D+ software and disposable-lab scope

The standard offline configuration bundle includes the D+ host helper, rule, service and default policy. Fresh installations leave D+ disabled; upgrades and helper restarts retain the administrator's enable/disable preference. An enabled helper automatically resumes its current validated attachment without a second click. An explicit Disable survives restart. The web process remains non-root and receives no block node, Docker socket or host `/dev` mount.

The exact predecessor [`05bee983`](https://github.com/ManethonSega/Xel-USB-Importer/commit/05bee9832700329065162efc830d751bf39dfcee) passed all 13 hosted jobs, including actual dynamic full/selected TSK import and GNU ddrescue imaging, detached saved-image recovery, automatic enabled restart, explicit Disable persistence, and independent archive reload. Its browser path was still a private composition, not the normal deployment.

The qualified implementation connects the normal D+ HTTPS service to a root-owned, read-only disposable review profile, with exact epoch, operator, destination parent, job, acquisition protocol and image scope. The helper issues the matching receipts without per-operation ticket rotation; an independent supervisor pins the allocated image/map before native reads. Fresh installations without such a profile remain control-only. A new hosted browser gate exercises both original and independently reloaded packages on a real disposable loop and isolated CIFS, including full/selected imports and images, pause/resume, cancel and saved-image recovery after Disable. Both [push](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581145681/job/159423224674) and [PR](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152506/job/159423248979) package builds for exact `0935c21` passed the six normal HTTPS browser scenarios, independent byte checks, stopped C/D+ handoff and source release. All seven virtual-lab/Run 21 jobs and both shared regressions passed. Both independent reloads ([push](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581145681/job/159434487850), [PR](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152506/job/159434467545)) also passed all offline, native, HTTPS browser, restart, source release and stopped-handoff gates. **13/13 hosted jobs passed.** PR merge-test revision has the same source tree as exact implementation `0935c21`. The package-embedded deployment README retains its pre-result status to preserve the verified archive hashes; this external record supersedes that status. Physical TrueNAS/Lenovo acceptance, general original-media authorization and strict F/H completion are not implied. The proposed Run 22.5 would precede the Run 23 package freeze.

The historical TrueNAS SCALE 22.12 disk import code informs detection, read-only access, progress, copy and cleanup design; Xel retains TSK/Unearth and GNU ddrescue rather than restoring removed middleware. See the [source assessment](docs/RUN_22.md#historical-truenas-import-source-assessment).

[Run 22 design, exact qualification and current boundary](docs/RUN_22.md) · [D+ installation and control](deployment/dplus/README.md)

The [Run 21 record](docs/RUN_21.md) covers persistent catalog search, saved sessions, durable notifications, bounded FFmpeg and LibRaw previews, and explicit decisions for every planned advanced-format/reference application. Run 20's Pause/Resume correction, TSK and repaired Unearth integration remain intact.

**Pausing a disk image** stops new reads. Xel waits for the imaging process to stop and the source to be released. Resume requires fresh permission and an independent check of the saved image and its progress map. If release cannot be confirmed, keep the partial files and investigate the source status. Repeated clicks cannot clear quarantine.

## What Run 20 delivered

| Stage | What you can do | Tested limits |
| --- | --- | --- |
| 20.1 | Register a saved image, inspect volumes and check whether it is still usable. | Changed, incomplete or missing images are blocked. |
| 20.2 | Search deleted FAT, NTFS and exFAT records with TSK and the supported metadata readers. | Eleven FAT/NTFS outputs matched exactly. Three fragmented FAT files differed. The exFAT reference matched all 4,396 bytes. |
| 20.3 | Find a lost FAT16 partition with TestDisk and browse its files. | Discovery is read-only. Xel does not rewrite the partition table. |
| 20.4 | Search by file signature with PhotoRec and export selected results. | Free-space scanning is limited to supported FAT16 layouts. Interrupted native scans restart from the beginning. |
| 20.5 | Pause and resume imaging, then recover from the saved copy after source release. | A partial image or uncertain source release blocks verified recovery. |

[Full test record](docs/RUN_20.md) · [Saved-image recovery guide](docs/RECOVERY.md) · [Branch history](docs/REPOSITORY_STATUS.md#run-20-branch-consolidation)

## Current capabilities and evidence

| Area | Verified development scope |
| --- | --- |
| USB discovery and file import | C and D+ support verified mounted imports, automatic continuation and separately authorized native TSK imports in disposable labs. SMART may be unknown. |
| Disk imaging | Run 19: GNU ddrescue, exact full/selected images beyond 4 GiB, validated map coverage, retained partial output, durable checkpoints and bounded lifetime retries. |
| Jobs and resource controls | Independent source leases, shared queue and concurrency, tested CPU/RAM envelopes and measured guest block-device I/O cap; no global USB/SMB bandwidth claim. |
| Recovery | Run 20: actual sealed/chunk-verified multi-volume browse and extraction; bounded FAT, NTFS (ADS), exFAT deleted metadata; confined PhotoRec whole and FAT16 free-space and non-writing TestDisk FAT16 discovery on bounded saved images; selected verified output and explicit provenance. |
| Offline package | Bundled native tools, Python server and local assets, independent clean-runner load and offline retest. No runtime network downloads. |
| Run 21 explorer | Authorization-scoped FTS5 catalog and history, saved searches, durable notifications, bounded media/RAW derivatives and explicit unsupported-format decisions. |

### Verification

Run 21 implementation `da15b02` passed the [actual application and format qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51183333994), [virtual USB, ZFS/SMB and CIFS laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51183346788), and [full regression/browser, offline build and independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51183346793). The local corrected suite ran 397 tests: 391 passed and six environment-specific tests skipped. Merge commit [`378e3bc`](https://github.com/ManethonSega/Xel-USB-Importer/commit/378e3bcb56d2ca24e511ced9d682026d715ee732) then passed the [post-merge application gate](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51196756493), [all virtual laboratories](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51196756366), and [standalone regression, offline build and independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51196756512).

**7/7 hosted jobs passed**, including 384 Python tests and 576 Rust tests. The [correction `c9fc252`](https://github.com/ManethonSega/Xel-USB-Importer/commit/c9fc2520f6d950cad3997efdfcb6e7009aa80e0b) is covered by the [standalone regression, build and offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445446), [virtual USB, ZFS and CIFS lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445467) and [independent and combined recovery checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445481). See the [earlier Run 20 baseline](docs/RUN_20.md#run-20-disposable-software-and-laboratory-closure) for previous results.

## TSK and the repaired Unearth fork

The [original upstream evaluation](docs/UNEARTH_EVALUATION.md) is preserved for comparison. Its patch and test harness stay outside the runtime. The offline package pins [Unearth main, `eaf4ab7`](https://github.com/ManethonSega/Unearth/commit/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210), including the PR #16 qualified implementation and PR #17 documentation. The Sleuth Kit remains the primary filesystem and volume parser; Unearth adds narrowly scoped ext4 named candidates, not a replacement for TSK or PhotoRec.

- The fork includes V3 crash-resume, guarded Linux/Windows imaging, Windows carving checkpoint and Unicode fixes. Xel only invokes the confined saved-image undelete interface; Xel imaging stays on GNU ddrescue. The fork's [post-merge qualification](https://github.com/ManethonSega/Unearth/blob/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210/FORK_STATUS.md#verification-on-main) is distinct from Xel integration evidence.
- Build-time acquisition, locked Rust dependencies, license inventory, executable hash and exact revision checks are retained. The former revision is no longer accepted by the new runtime. Explicit experimental enablement and the existing saved-image, TSK geometry, read-only broker and verified export safeguards remain unchanged.
- Use TSK to browse allocated files. For an eligible ext4 saved image, the optional Unearth search lists named candidates. Metadata alone yields a report. An independently supplied path, byte count and SHA-256 can verify a match. Inspection may expose overwritten bytes and labels them unverified.
- The 712-byte NIST `Botein.txt` matched the independent reference. Metadata alone still cannot recover it reliably. [How to run the search](docs/RECOVERY.md#experimental-repaired-unearth-extension-run-20).
- Run 23 removes the shared 4 TiB input check. The 512 MiB selected-volume content-correlation scope and worker limits remain. Large cached exports require complete current-image revalidation; large cached preview remains refused. Physical and actual multi-TiB qualification remain open.

[Recovery guide](docs/RECOVERY.md#experimental-repaired-unearth-extension-run-20) · [Latest integration qualification](docs/RUN_20_ACCEPTANCE.md). Use only disposable test images.

## Screenshots

Historical development build 0.15.0 gallery, using generated media only. See the [integration evidence](docs/RUN_20_ACCEPTANCE.md#verification) for the current browser tests.

| Imaging review | Recovery results |
| --- | --- |
| [![Image review](docs/screenshots/run15/1280-13-image-preflight.png)](docs/screenshots/run15/1280-13-image-preflight.png) | [![Recovery results](docs/screenshots/run15/1280-44-recovery-file-types.png)](docs/screenshots/run15/1280-44-recovery-file-types.png) |

[Complete historical desktop/mobile gallery](docs/screenshots/run15/README.md) · [Interface review](docs/INTERFACE_REVIEW.md) · [Recovery guide and limits](docs/RECOVERY.md)

## Implementation roadmap

| Run | Status and scope |
| --- | --- |
| 1-16 | Historical foundation, native integration, security and component consolidation; [prior documentation and evidence](docs/REPOSITORY_STATUS.md#historical-documentation) |
| 17 | [17D common-safety laboratory exit](docs/RUN_17D.md#final-decision-pass-shared-disposable-lab-gate-run-18-next) |
| 18 | [Option C import laboratory exit](docs/RUN_18.md#run-18-disposable-lab-closure) |
| 19 | [Imaging and parallel acquisition laboratory exit](docs/RUN_19.md#run-19-disposable-lab-exit-and-remaining-safety-constraints) |
| 20 | Complete for the [documented lab scope](docs/RUN_20_ACCEPTANCE.md), including the optional Unearth extension and Pause/Resume fix |
| 21 | Complete for the [documented software and disposable-lab scope](docs/RUN_21.md) |
| 22 | C and D+ software and disposable lab qualification completed through 22.4 |
| 22.5 | [TrueNAS import port and automatic multi-volume continuation](docs/evidence/run22-5/automatic-continuation.md) for both methods |
| 23 | [Offline installation, dependency checks and migration](docs/RUN_23.md). Eight tasks and one release qualification. Planned. |
| 24 | [Physical Lenovo and TrueNAS qualification](docs/RUN_24.md). Twelve checks per method using the verified package. Planned. |

[Complete roadmap and gates](docs/REMAINING_RUNS.md) · [Current handoff](docs/NEXT_ACTION.md) · [Living checklist](tasks/todo.md) · [Verification policy](docs/RUN_EXECUTION_PROTOCOL.md#private-server-acceptance-after-run-225)

## Safety and strict acceptance

| Register | Current |
| --- | ---: |
| Software requirements fully accepted | 4 / 44 |
| Partial or unresolved | 40 / 44 |
| Central implementation missing | 0 / 44 |
| Physical hardware checks performed | 0 / 12 per method |

The Run 19 lab used isolated generated read-only sources. Actual managed raw USB disconnect/replug and whole-OS reboot during active raw acquisition are unqualified. A complete selected region is not a complete disk image; incomplete, replaced, uncommitted and uncertain-release input cannot become a verified recovery source. Neither C nor D+ is approved for original media. Physical qualification remains scheduled for Run 24.

- [Original F01-F44 functional specification](docs/Xel_USB_Importer_Functional_Specification.md)
- [Strict requirements register](docs/REQUIREMENTS.md) and [hardware H01-H12 acceptance](docs/ACCEPTANCE.md)
- [16 open-source components and decisions](docs/OPEN_SOURCE_INTEGRATION.md)
- [Independent all-44 audit baseline](docs/POST_RUN_15_OPEN_ENDED_AUDIT.md)

## Architecture and development

Option C (dedicated USB controller in an isolated Linux VM) is the primary target. D+ (restricted USB service) is independently required and remains disabled where protection cannot be verified. Only approved destination folders can receive output. The browser does not need the TrueNAS administrator password.

Target: Lenovo x3650 M5, 64 GB ECC, TrueNAS 25.10, RAIDZ2 storage; the planned file migration is approximately 12 TB. A full disk image requires capacity for the source, potentially in addition to extracted files.

- [Developer deployment overview](deployment/README.md)
- [Standalone build and independent offline verification](deployment/standalone/README.md)
- [Virtual lab architecture](docs/VIRTUAL_LAB.md)
- [Development instructions](AGENTS.md)

Keep actual media, personal files, generated recovery output, real USB identifiers, credentials, private keys and server-specific configuration outside Git. Use only disposable generated fixtures until the applicable safety gates pass. Run 21 is complete for its documented software and disposable-lab scope. Run 22 development is authorized; promotion requires the remaining acceptance gates. See the [handoff](docs/NEXT_ACTION.md).
