# Xel USB Importer

Import files, preserve a complete disk image or look for deleted files. Choose a version below. See the [Windows](docs/screenshots/run-ui/windows-dashboard.png), [Linux](docs/screenshots/run-ui/linux-dashboard.png), [C](docs/screenshots/run-ui/1280-24-c-fixture-intent.png) and [D+](docs/screenshots/run-ui/1280-52-dplus-activation-blocked.png) screens. **Use disposable test media only.** Physical USB protection still needs testing on the target machines.

[Current screenshots](docs/screenshots/run-ui/README.md) · [Run UI results](docs/RUN_UI.md) · [Desktop setup](deployment/desktop/README.md) · [Server setup](docs/RUN_23_SETUP.md)

## Install on TrueNAS 25.10 (Option C)

**Already stopped at Checking the private network?** [Resume the original DHCP download](docs/TRUENAS.md#resume-after-the-private-connection-warning). No replacement download or manual network change is needed for this step.

[Installation in plain language](docs/TRUENAS.md) · [Run 23G verification](docs/RUN_23G.md) · [Phone screenshot](docs/screenshots/run23g/ready-390.png)

Install **Xel USB Importer** directly on the test NAS using the single verified installer from [GitHub Actions](https://github.com/ManethonSega/Xel-USB-Importer/actions/workflows/standalone.yml). The installer prepares the Linux guest, connects the dedicated Renesas USB card and registers the browser portal with TrueNAS. You do not install a desktop app or configure a VM yourself. Choose an import destination later. No drive count is required.

**Leave DHCP on.** Xel follows a changed private IPv4 address on the same adapter. Bookmark the name shown by the installer, for example `https://truenas.local:8765/xel/`. If your browser loses the connection, refresh that bookmark. [Installation and network checks](docs/RUN_23G_DHCP.md).

[Guest and portal test through a real Linux bridge](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52858855637/job/163634936200). TrueNAS control and PCI responses are simulated.

**Test build only.** This uses one administrator command in the TrueNAS web shell. It is not a catalog installation. Keep the expansion card empty. The physical controller and a live TrueNAS installation still need testing.

[![Xel ready to open, rendered portal preview with simulated connectivity](docs/screenshots/run23g/ready-1140.png)](docs/TRUENAS.md)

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

## Browser options C and D+

Xel copies files from USB drives to a TrueNAS server, creates whole-disk images and searches for deleted files. You control it in a browser on your local network. The server keeps working when you close the browser. Internet access is unnecessary during use.

[Setup guide](docs/RUN_23_SETUP.md) · [Run 23 historical gallery](docs/screenshots/run23/README.md) · [Recovery guide](docs/RECOVERY.md) · [Run 23 results](docs/evidence/run23/release.md)

> **Use disposable test drives only.** Both installation methods passed the Run 23 software tests. The Lenovo x3650 M5 and its physical USB ports still need [Run 24](docs/RUN_24.md). Keep personal drives, boot disks and storage pool members out of the test.

[![Xel dashboard showing drive status and available tasks with demonstration data](docs/screenshots/run-ui/1280-02-dashboard.png)](docs/screenshots/run-ui/1280-02-dashboard.png)

## Choose what to save

| Your goal | Where to start | What you get |
| --- | --- | --- |
| Browse a connected drive | **Import files** → **Browse approved contents** | A read-only view of the volumes, folders and files. |
| Copy files to the server | **Import files** → **Preview import** | A verified copy of the accessible files or your selection, with the folder structure preserved. |
| Preserve the entire disk for later recovery | **Create disk image** | A raw image that includes free space, plus a map showing which sectors were read. Allow space for the entire drive and any files you extract later. |
| Open a saved image after disconnecting the drive | **Image library** → **Browse image** | A folder view where you can select and extract files to a new location. |
| Look for deleted files | **Scan connected drive** before browsing, or **Search for lost files** on a saved image | Possible matches saved separately. Overwritten data may be unrecoverable. |

## Earlier manual setup for C or D+

For the managed Renesas installation, follow [the new TrueNAS instructions](docs/TRUENAS.md) and skip the manual steps below.

The target is TrueNAS Community Edition 25.10. Choose one method at a time. Both support two simultaneous imports from separate USB ports. **No docking station is required.**

| Method | How it works | Before connecting drives |
| --- | --- | --- |
| **C** | Xel runs inside a Linux virtual machine with a dedicated USB controller. | Assign the controller to the virtual machine. Approve both ports and keep automatic mounting off. |
| **D+** | Xel runs in a container. A separate service on the server controls USB access. | Install the matching helper and port settings. The helper starts disabled. Enable it in administrator settings when ready. |

1. Follow the [offline installation and rollback guide](docs/RUN_23_SETUP.md). Match the package and configuration files to the [tested package record](docs/evidence/run23/receipt-cd90b59.json).
2. Sign in and open the [Setup guide](docs/screenshots/run-ui/1280-45-setup-guide.png). Check the destination, available space, permissions and protection status. Resolve any blocked checks before proceeding.
3. Connect one disposable drive per approved port. Check each drive individually and choose a different destination folder for each. Start each job separately and monitor both in **Transfers**.

## Copy files and check the result

1. Under **Import files**, choose the drive and allow read-only access. Select **Browse approved contents**, then open a volume in **Folder contents**. Choose **All paths** to search across folders.
2. Keep **Import all accessible volumes and files** checked for a full copy. **Clear it before selecting individual files or folders.** Searching or opening a folder alone leaves the full selection in place.
3. Choose **Preview import**, check the drive and destination, then **Start verified import**. To start later, use **Schedule and free space** while the drive permission remains valid, up to 15 minutes. Keep the drive connected.
4. Open the [job report](docs/screenshots/run-ui/1280-09-import-report.png). Check verified, failed, skipped and outstanding items. A file can appear before verification finishes. Download CSV, JSON or text for the full list of paths. Wait for confirmed release before unplugging the drive.

**If a drive disconnects**, leave the other job running. Reconnect the original and check **History and reports**. Xel automatically continues eligible imports after checking the source, selection, destination and permissions. It verifies retained files again and protects existing files from being overwritten. A matching USB port alone is insufficient. A mismatch or uncertain release keeps the job on hold. Deliberate pauses and cancellations stay in effect.

**Large folders.** The native browser no longer stops at 100,000 entries or a 32 MiB listing. It shows 256 entries per page and searches the entire index. On both C and D+, the test listed **1,000,422 entries**, then copied and verified **321 selected files** after interruption, including one over 4 GB. A separate test reached a file 600 folders deep. Available space, permissions and filesystem limits still apply.

## Recover deleted files

Open **Recover files** to choose a source. The available choices depend on your installation and drive approval.

**From a connected drive.** For a healthy test drive, choose **Import files** → **Scan connected drive** before browsing. Browsing uses the same one-time read permission. If you already browsed, wait for a fresh review or use a saved image. Check the separate recovery folder. The direct scan looks for deleted records on FAT16, FAT32, exFAT and NTFS. The report connects numbered output files to the original records. A successful copy cannot prove the deleted content was intact.

**From an image.** If the source is unreliable, image it first. Keep the image and its map together. Check the report for unreadable sectors. For automatic recovery after a complete image, open **Retries, recovery and schedule** and select **After acquisition** → **Recover deleted metadata**. Xel checks coverage and waits for confirmed release of the source. A partial range cannot trigger this step.

To search later, open **Image library**, choose the saved image and use **Search for lost files**. Try **Search by signature** for files that have lost their names. Review the results before saving them in a new folder. See the [recovery guide and limits](docs/RECOVERY.md#limits-of-this-build).

## Screenshots

[See the full gallery](docs/screenshots/run-ui/README.md) for all four options, including dark mode, mobile controls and reports. All views use generated data.

| Windows, selection across pages | Linux, cancelled and verified work |
| --- | --- |
| ![Windows selection](docs/screenshots/run-ui/windows-selection.png) | ![Linux transfer history](docs/screenshots/run-ui/linux-history.png) |
| **Browser, select files** | **Browser, monitor transfers** |
| ![Selection](docs/screenshots/run-ui/1280-07-import-selection.png) | ![Transfers](docs/screenshots/run-ui/1280-39-active-jobs.png) |

## Run UI verification

The [regression suite](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52280063274/job/161677879600) passed all 842 tests without skips. The [full results](docs/RUN_UI.md#software-decision) cover browser navigation, Windows and Linux packages, virtual drive protection, server installation and independent offline retesting. Use the [21 current screenshots](docs/screenshots/run-ui/README.md) to compare the four options. Real USB hardware still requires separate testing.

## Earlier C and D+ qualification

The following results apply to the earlier Run 23 package. See [Run UI](docs/RUN_UI.md) for the current interface checks.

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

