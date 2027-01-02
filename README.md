# Xel USB Importer

Use a connected USB drive to copy files, save a whole disk image or look for deleted files. A normal copy keeps the accessible files. Choose a disk image to preserve the partition layout and readable unallocated space for later recovery.

## TrueNAS 25.10

### Run 23H-R6 candidate

**[Xel-USB-Importer-TrueNAS-25.10-Setup.zip](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53313706564/artifacts/18471548249)** · C, D+ and Combined · [Installation guide](docs/TRUENAS.md) · [Test evidence and limitations](docs/R6_AUDIT.md)

ZIP SHA-256 `0b3a1ec480ded7b94c120e22b99790304413efb65549e78ecd91e4e371bbf238`

Keep the ZIP locally. GitHub lists 2 April 2027 as its expiry date and may require sign-in. Extract **Open me first.html** and follow the instructions for this build. For an existing installation, finish active work, preserve the private state and your data, then choose **3 Update**. Option 6 rebuilds the installation. It needs the retained state to bring back saved jobs.

**Qualification remains open.** The audit found mismatches on three fragmented FAT examples. A successful export verifies what Xel copied. Compare important recovered files against a known original when possible. Keep the source or image until you have checked the results.


[What has been verified](docs/RUN_23H_R6.md) · [Screenshots](docs/screenshots/run23hr6/README.md) · [How to use recovery](docs/RECOVERY.md) · [Unearth integration](docs/REPAIRED_UNEARTH_INTEGRATION.md)

Choose **File explorer** to copy existing files. For missing files, open **Deleted-file recovery** and choose a drive or a saved image. **Fast** looks for surviving directory records. **Advanced** adds compatible content and partition searches. Use **Methods and scan details** for an individual engine. A content match can belong to a live file. An unknown original name or missing parent folder cannot be reconstructed reliably from file contents alone.

Keep your current job and destination when resuming an image. Choose a new engine only for a new job. Xel reader, GNU ddrescue and Unearth each handle read errors differently. Before starting a large continuous PhotoRec scan, check private storage for a temporary source copy and working output. Read each method's coverage message, especially if storage runs low.

![Search by engine and file type in C](docs/screenshots/run23hr6/C-methods.png)

### Prior R5 release

[Recovery update](docs/R5_RECOVERY_FIXES.md) fixes the PhotoRec batch error, removes Xel's file size cutoffs for recovery and preview, and adds **Clear search results**. The shared resource controls are under **Settings → Performance**.

[Setup guide](docs/TRUENAS.md) · [R5 screenshots](docs/screenshots/run23hr5/README.md) · [32 requirements and audit](docs/R5_CHECKS.md) · [Resume screenshots](docs/screenshots/run23hr4/README.md) · [Other screenshots](docs/screenshots/run23hr3/README.md) · [R4 resume tests](docs/RUN_23H_R4.md) · [Windows and Linux](#desktop-options-w-and-l)

**[Xel-USB-Importer-TrueNAS-25.10-Setup.zip](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53287933409/artifacts/18461932985)** · Run 23H-R5 · Sign into GitHub if prompted. Keep a local copy of the complete ZIP. The GitHub artifact is scheduled to expire on 2 April 2027 at 11:00 UTC. Open **Open me first.html** from this ZIP. For an existing installation, finish active jobs, keep the same USB method and choose **3 · Update**. [R5 setup guide](https://github.com/ManethonSega/Xel-USB-Importer/blob/1b01115948f25aedf85db0b5ca9cbdd3c372a0de/docs/TRUENAS.md) · [Check the included guide](docs/screenshots/run23hr5/R5-guide.png)

ZIP SHA-256 `1ef08b6ea321ac043740baf8020be88bf8da37ae7353f34893a1f707fb022393`

**2 January 2027** · Recovery now keeps the last pool and filter you select, even if an earlier read finishes later. The standard USB checkbox in D+ and Combined keeps the acknowledged setting during a refresh. These changes do not require a reinstall or a new image.

[Button guide](docs/RUN_23H_R5_CONTROLS.md) · [R5 recovery checks](docs/R5_RECOVERY_FIXES.md) · [Earlier checks](docs/evidence/run23hr5/january-local.txt) · [Earlier setup and VM verification](docs/evidence/run23hr5/january-package.txt)

![Review one recovery destination before exporting](docs/screenshots/run23hr5/Combined-review.png)

**[R5 audit and 32 software checks](docs/R5_CHECKS.md)** · [Client shutdown tests](docs/evidence/run23hr5/january-client.txt) · [Startup and transfer fixes](docs/R5_STARTUP_AND_TRANSFERS.md) · [Measured timings](docs/evidence/run23hr5/latency-timings.txt)

After Xel accepts a job, you can close your browser or shut down your PC. Keep TrueNAS and Xel running, leave the original drives connected and keep the destination available. Reopen Xel to see the current progress or the finished job. Check **Transfers** before submitting again if the connection dropped. With four transfer slots available, four independent images can run together. An additional job waits for a slot. The tests used powered-off client VMs and generated media.

### Choose the right workspace

| I want to | Start here |
| --- | --- |
| Copy existing files from USB or a saved image | **File explorer**. Choose the source, open a folder, select items and confirm the destination. |
| See what is already in a pool | **File explorer → Destinations**. Open the pool and folder. **New folder** creates one here. **Use for new transfers** explicitly changes your default. |
| Reset a destination to its pool root | In **Settings → Storage pools**, choose **Use pool root**. **Selected** only identifies the current pool. Existing jobs keep their destinations. |
| Find missing files | **Deleted-file recovery**. Choose a drive or image, run a search, preview matches and recover selected files on this page. |
| Revisit an earlier search | Select the same image in **Deleted-file recovery**, then **Open saved results → Open results**. |
| Keep a sector copy for later | **Connected drives → Create disk image**. Keep the original connected until the image is verified and the drive is released. |

[![One saved image open in File explorer](docs/screenshots/run23hr5/C-explorer.png)](docs/screenshots/run23hr5/README.md)

### Leave jobs running while your PC is off

1. Open **Settings → Performance**. For four independent images, allow at least four concurrent transfers. Choose **Apply settings**. More slots remain available. A faster CPU cannot make a single drive read faster than its hardware allows.
2. Connect four drives to the server. In **Connected drives**, choose **Create disk image** for each drive. Give each image a different destination folder. You can also mix imaging with Fast recovery, Advanced recovery and an export on independent sources.
3. Check **Dashboard → Jobs on TrueNAS**. Once Xel lists your jobs, you can close the browser or turn off your PC. Keep TrueNAS, Xel, storage and all active sources available. Queued work starts when a slot opens.
4. Sign in to TrueNAS again and open Xel. **View transfer** opens an image job. **View results** opens the selected scan or recovery report. Check the stage, processed amount, errors and skipped names. If a start reply was lost, check here before submitting another job.

A scan finds candidates. Choose **Recover selected** to save files. A running export continues after you leave. A server shutdown, a removed source or a full pool can interrupt work.

[![Four active images and one queued on TrueNAS](docs/screenshots/run23hr5/Combined-live.png)](docs/R5_ACCEPTANCE.md)

### Resume an interrupted image

1. Keep the original USB drive in the same port. Leave the app, its saved job, hidden partial and destination folder in place.
2. Follow **Set up Xel** below with **3 · Update**. Keep the current USB method.
3. Open **Transfers → All**. Match the destination path and let the job reconnect. Click **Resume** on the original entry if it is paused or stopped. A hidden job can also be found in **Reports**.
4. Watch the image progress bar. Xel checks previously saved bytes before appending new data. The same bar switches to verification progress during read-back.

A new image job cannot continue another job's partial. If the original drive, saved job, partial or required GNU ddrescue map is unavailable, keep the files intact. See the [recovery details](docs/RUN_23H_R4.md).

[![Checking saved data before continuing](docs/screenshots/run23hr5/Combined-checking-saved.png)](docs/screenshots/run23hr4/README.md)

### Using both sets of ports

After updating, run the same setup command again. Select **7**, type **Combined** and then **SWITCH**. Open **Connected drives** and choose **All**, **Card** or **Standard USB**. The drive and transfer cards identify each source. One app handles both. To copy and image at the same time, allow at least two transfers in **Settings → Performance** and use separate drives.

[![Combined drive list](docs/screenshots/run23hr5/Combined-drives.png)](docs/screenshots/run23hr5/README.md)

### Set up Xel

1. Finish active transfers. Extract the ZIP and open **Open me first.html** on your computer.
2. Copy **Xel-USB-Importer.pyz** to your private TrueNAS share. Click **Copy setup command** in the guide from the same ZIP.
3. In TrueNAS open **System → Shell**, paste the command and press Enter. Use your TrueNAS administrator password if prompted. Choose the option that matches your installation.

| Your situation | What to choose |
| --- | --- |
| Xel is installed | **3 · Update**, then type **UPDATE**. Leave the app, virtual machine and storage in place. |
| You removed the app or VM, or setup stopped during an update | **6 · Clean reinstall and keep my data**. Check the detected folders before typing **REINSTALL**. Keep the remaining private state, shares and folders. Setup can recover only what survived. |
| First installation with the dedicated Renesas USB card | Choose **C**, select the storage pool and follow the **INSTALL** prompt. Xel uses a managed Linux VM and a private share. |
| First installation with standard USB ports | Choose **D+**. The app uses a local USB service and mounts its storage directly. Select a pool and follow the **INSTALL** prompt. |

Choose **Combined** during first installation to use both. The host app writes directly to your selected storage and a private VM reads the dedicated card. C alone uses SMB 3.1.1 on the private bridge. Server policy now determines encryption. Traffic on that bridge can be unencrypted if the server allows it. Browser HTTPS and TrueNAS settings stay in place.

Choose **0** at first-time storage selection to browse first. Setup option **7** changes methods. Option **4** rolls back to a retained previous version when available.

Open **Apps → Xel USB Importer → Web UI** in TrueNAS. Xel opens directly. **Anyone who can reach Xel can read files, start jobs, change resources, see storage pools, create Xel storage and permanently delete saved images.** Keep it on your private network. The setup command still uses TrueNAS administrator access.

[![Explorer showing a folder on a connected drive](docs/screenshots/run23hr5/Combined-browser.png)](docs/screenshots/run23hr5/README.md)

### Choose a pool or folder

Choose **File explorer → Manage storage pools** or **Settings → Storage pools**. Xel refreshes the pool list automatically. **Scan pools** refreshes the display without creating storage.

- If you already added **Trial** in setup and it is missing from the destination list, choose **Reconnect Trial**. Leave the existing dataset in place.
- For a new pool choose **Set up** beside its name. Xel creates a private import area on that pool. Setup option **2** also remains available.
- Connecting storage can restart Xel after active work finishes. When the destination shows read and write access, choose **Use for new transfers**. That browser remembers your choice. To use the pool just once, choose it in the copy window instead.

### Copy and follow the transfer

1. In **File explorer**, choose a drive and open a folder. Search, preview or select one or more files. For the entire drive use **Connected drives → Copy all files**.
2. Choose **Copy selected** for USB files or **Copy to…** for image files. Choose a pool and folder. Enter a new folder name if needed. Review the final path, then choose **Start copying**. Cancel creates nothing. Changing the default leaves jobs already submitted at their original destinations.
3. In **Transfers**, check the filename, source, destination, file progress and overall progress. Use the job controls to pause or stop. Check **Reports** for incomplete results, skipped files and checksums. **Settings → Performance** shows which resource changes have taken effect.
4. Choose **Release drive** when finished. If USB is unavailable, choose **Repair USB service** in Settings. If the web service is restarting, the reconnect page retries your original address.

[![Destination review before a copy](docs/screenshots/run23hr5/Combined-copy.png)](docs/screenshots/run23hr5/Combined-copying.png)

### Clear transfer history

In **Transfers**, choose **Remove from history**, select several rows and choose **Remove selected**, or choose **Clear all history**. Clearing all covers every filter for everyone using Xel. **Undo** brings the rows back. Active, queued, scheduled and paused work stays visible. Reports, images, partial output, recovered files and device history stay in place. If release is still pending, check **Connected drives** before disconnecting the drive.

### Create, browse and remove images

Open **Connected drives → Create disk image**. Choose a destination first. Leave **New image folder (optional)** empty to save directly in the folder shown. A name creates a subfolder. If an image or partial already uses that location, choose a different folder to keep both.

[![Creating an image directly in a selected folder](docs/screenshots/run23hr5/Combined-blank-image-folder.png)](docs/screenshots/run23hr3/README.md)

**Create disk image** offers two engines. **Xel reader** reads in order and retries failed sectors. **GNU ddrescue** prioritizes readable regions and revisits difficult areas using a progress map. Both make raw images. A verified image can still contain gaps. Check coverage and read errors separately.

Choose **File explorer → Saved images** or **Browse and copy in File Explorer** from the Image library. You can disconnect the original after successful imaging and release. Normal folder browsing reads the requested directory. A search across the source can take longer.

**Remove from library** hides the listing. **Restore listing** brings it back. **Delete image only** permanently deletes the selected image file after checking its identity and checksum. Check the name, path and size before confirming. Recovered files, reports, maps and sibling files remain. Snapshots can retain space.

[Storage](docs/screenshots/run23hr3/C-reconnect.png) · [Saved image](docs/screenshots/run23hr3/D-library-1280.png) · [Delete image only](docs/screenshots/run23hr3/C-delete-image-only.png) · [Phone](docs/screenshots/run23hr3/D-browser-390.png) · [All screenshots](docs/screenshots/run23hr3/README.md)

The [test record](docs/R5_ACCEPTANCE.md) distinguishes installed software, generated drives, simulated host operations and untested behavior on physical TrueNAS systems.

### Recover deleted files

Fast and Advanced share one page. A percentage measures the current scan or export when its total is known. A moving indicator means the total is still unknown. Use the six file types to narrow all result pages. **Select matches** includes every matching page. **Select folder** includes matching descendants.

Original names and folders depend on surviving filesystem records. A generated name means Xel recognized bytes without a reliable name. These matches can also be intact files. A missing first character in a deleted FAT name can appear as an underscore. Check the preview and method details before exporting.

1. Open **Deleted-file recovery**. Choose the connected drive or saved image. **Fast recovery** looks for deleted directory records. Start here if original filenames matter. **Advanced recovery** also checks for file contents and runs compatible tools. This can take hours. Open **Methods and scan details** to see the reasons for any skipped methods.
2. Select **Start scan**. Use **Stop** to interrupt and **Resume scan** to continue. **Recent scans** lists unsaved searches for this source. Filter and preview matches before selecting files or folders. Some names or contents may be missing, duplicated or overwritten.
3. For an image, choose **Save results**, enter a name and select **Save**. Keep the original image, its registration and the Xel state. The saved list includes the filter, selections, method findings and required recovery data. Reopen it from the same image without a new search. Reading or verifying the image during export can still take time.
4. Choose a destination on this page. Open a folder, type an optional new folder name or choose **Create folder**. Leave the field blank for the current folder. Check the output path. **Recover selected** writes only the selected items. Check skipped files and errors here.

[![Saved scan with results, filter and recovery folder](docs/screenshots/run23hr5/Combined-recovery.png)](docs/screenshots/run23hr5/README.md)

**Saved filters** stores a view within the current result list. **Save results** preserves findings for the image. Use **Review selected paths** to check files across all pages before recovering. Open **Methods and scan details → Inspect source sectors** to examine the bytes around an offset.

**Preview** opens a supported picture. If the file cannot be decoded, Xel explains why a picture is unavailable. **Hex view** shows the file bytes. **Previous part** and **Next part** page through long text or hexadecimal previews. Large pictures can take longer and need more browser memory. Keep free space on the server for temporary data, saved results and recovered files.

**Clear selection** unticks the files. **Clear search results** asks for confirmation before emptying the page for a new search. Cancel keeps the current view. Clearing the page preserves recent scans, named results, the source, partial images and recovered files. It does not reclaim storage.

**After updating** open the same image, choose **Recent scans → Open results** and use **Resume scan** for an interrupted search. If an earlier scan finished while skipping large files, start another scan to look for them. You can reuse the original disk image.

If a method fails, **Resume scan** retries incomplete work. You can recover the files already found while keeping the unfinished scan available. If an export stops, use **Retry unfinished files** to continue with the remaining items. If **Image first, then recover** saved your image but could not start the follow-up, use **Transfers → Retry recovery from saved image**. Keep the saved image in place.

**Find lost FAT16 partition** checks for a missing volume formatted with an older filesystem. It also examines gaps beside readable partitions on supported saved images. Use it when that volume is absent. It leaves the partition table untouched. **PhotoRec** looks for file contents. A whole-source search may find existing files too. Free-space search requires a supported FAT16 layout. **Unearth** reads deleted records on supported FAT12, FAT16, FAT32, exFAT, NTFS and ext4 volumes in saved images. The optional known text references and unverified inspection apply to ext4. The bundled PhotoRec search covers JPEG, PNG and PDF. Unearth uses filesystem metadata and also accepts files without extensions. **Hex view** shows raw bytes. The [control guide](docs/RUN_23H_R5_CONTROLS.md) covers the individual tools.

### Settings and performance

**App limits** affect CPU allowance, memory, jobs, priority and shared speed. **Live resources** shows server capacity, VM resources where applicable, applied limits and current use. Spare cores are normal when a disk or network is the slowest step. Xel overlaps reads, hashing and writing when possible. A blank speed allows full speed.

C and Combined have **VM allocation**. Check sockets × cores × threads before selecting **Resize VM and restart when idle**. For example, 1 × 8 × 16 gives 128 virtual CPUs. Changing memory alone preserves this topology. Check the restart plan before applying higher app limits. Let active work finish and wait for the page to reconnect. Standalone D+ uses no VM.

## Windows PC, no installation required

1. Download [Xel-USB-Importer-Windows-x64.zip](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52266447505/artifacts/18038500919) from the [Windows build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52266447505). GitHub may require sign-in. These are temporary unsigned development artifacts.
2. Use **Extract All** and double-click **Xel.exe** as a normal user. The app includes the runtime and disk reader. No Python, separate server, installation or internet connection is needed to work with saved images.
3. Choose **Try sample**. Open **volume-2**, then **DOCS**. Select **HELLO.TXT**, choose **Import selected**, and select a private destination. Check **History and reports** for the verified result.
4. To use your own test image, choose **Open disk image**, then **Read folders**. Choose **Recover files** to review deleted entries. A successful export cannot prove the original content survived.

The portable app keeps its queue and settings under `%LOCALAPPDATA%\XelDesktop\portable-state`. Keep the executable in place during transfers. After reboot, open it again to resume the queue. The regular installer uses a separate workspace and configures startup at sign-in.

[![Windows showing two distinct queued imports](docs/screenshots/run-ui/windows-dashboard.png)](docs/screenshots/run-ui/windows-dashboard.png)

## Desktop options W and L

| Option | How to start |
| --- | --- |
| W, Windows x64 | Use the portable download above or the Windows installer package. |
| L, Linux x64 | Extract the Linux package and open XelSetup in a graphical session. |
| Either installed version | Choose **Install for me** as a regular user. The [installer packages](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52266447505) include separate USB setup tools. |

**Physical USB access is optional and requires administrator setup.** For the portable download, find XelSetup inside **USB tools**. Follow the [exact-device setup](deployment/desktop/README.md#graphical-setup-for-windows-and-linux) using an administrator-controlled copy. Keep Xel itself unprivileged. Windows may write to a device before Xel establishes read-only protection. The protection time is shown under Connected drives. An entry in Image library alone cannot establish current protection.

To select across folders or pages, hold Ctrl to select multiple rows. Check the total beside **Clear selection**. For an entire source choose **Import all files**. Confirm the source and destination before queuing. For two drives, submit each separately. Choose a row in **Transfers** before pausing, resuming or cancelling. Cancellation is final for that job. **View report** explains the outcome, and **Save report** exports JSON or CSV. Use **Settings** for dark mode, larger text and keyboard shortcuts.

[Desktop scope](docs/RUN_W.md) · [Hardware and remaining desktop limitations](docs/evidence/run-w/STATUS.md) · [Previous desktop evidence](https://github.com/ManethonSega/Xel-USB-Importer/tree/59b4e445946b5e7f3692a56b1c015d640dcd1cde)

## Previous releases and development notes

[Earlier C and D+ manual guides, workflows and evidence](https://github.com/ManethonSega/Xel-USB-Importer/blob/a78af704f78c3cb18a535ee0408ff5c33bb19d96/README.md#earlier-browser-options-c-and-d). These guides use the previous interface. Use the TrueNAS guide above for the managed installer.

## Earlier screenshots

[See the full gallery](docs/screenshots/run-ui/README.md) for all four options, including dark mode, mobile controls and reports. All views use generated data.

| Windows, selection across pages | Linux, cancelled and verified work |
| --- | --- |
| ![Windows selection](docs/screenshots/run-ui/windows-selection.png) | ![Linux transfer history](docs/screenshots/run-ui/linux-history.png) |
| **Browser, select files** | **Browser, monitor transfers** |
| ![Selection](docs/screenshots/run-ui/1280-07-import-selection.png) | ![Transfers](docs/screenshots/run-ui/1280-39-active-jobs.png) |

## Run UI verification

The [regression suite](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52280063274/job/161677879600) passed all 842 tests without skips. The [full results](docs/RUN_UI.md#software-decision) cover browser navigation, Windows and Linux packages, virtual drive protection, server installation and independent offline retesting. Use the [21 current screenshots](docs/screenshots/run-ui/README.md) to compare the four options. Real USB hardware still requires separate testing.

## Earlier C and D+ qualification

The following results apply to the earlier Run 23 package. See [Run UI](docs/RUN_UI.md) for the earlier interface checks.

| Check | C | D+ |
| --- | --- | --- |
| [Run 23 software tasks T01 through T08](docs/evidence/run23/release.md) | Passed | Passed |
| [Clean installation and end-to-end trials](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52164793324) | Passed | Passed |
| [Physical checks on the Lenovo server](docs/RUN_24.md#physical-checks) | 0 of 12 | 0 of 12 |

The [44 software criteria](docs/evidence/run23/software.md) were assessed against the [agreed scope](docs/REQUIREMENTS.md#core-workflow). BitLocker unlocking, VHD, VHDX and DMG images, and advanced APFS, HFS+ and ReFS recovery remain deferred.

The [tested source](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c) identifies the exact software behind the results. The [repository history](docs/REPOSITORY_STATUS.md) shows how the Run 23 branches were combined into `main`.

## Development and earlier work

- [Deployment overview](deployment/README.md), [standalone builds](deployment/standalone/README.md) and [virtual lab](docs/VIRTUAL_LAB.md)
- [Open-source integrations](docs/OPEN_SOURCE_INTEGRATION.md), including GNU ddrescue, rsync, TestDisk, PhotoRec, The Sleuth Kit and the [experimental Unearth fork](https://github.com/ManethonSega/Unearth/commit/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210)
- [Development instructions](AGENTS.md), [acceptance records](docs/ACCEPTANCE.md) and [next steps](docs/NEXT_ACTION.md)
- [Previous README and development notes](https://github.com/ManethonSega/Xel-USB-Importer/blob/772884b2b94eeb53d8859cfca89b0bfb5313eca9/README.md) and [Run 15 gallery](docs/screenshots/run15/README.md)

Keep personal files, recovery output, hardware identifiers, credentials, private keys and server-specific configuration outside Git.

