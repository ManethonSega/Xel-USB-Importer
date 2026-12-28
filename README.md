# Xel USB Importer

> **Run W/L · Windows and Linux desktops**
>
> [Desktop plan](docs/RUN_W.md) · [Development installation](deployment/desktop/README.md) · [Current evidence and remaining work](docs/evidence/run-w/STATUS.md)
>
> [Desktop build and fresh installation results](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52193239633) · [Large filesystem results](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52191649266) · [Integrated protected virtual-device results](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52192958832)
>
> One shared desktop application with separate offline Windows and Linux packages. The desktop now supports protected connected sources through a separate administrator-installed, opt-in device helper, alongside saved raw images. On Windows, normal mounting can occur before verified read-only protection; Linux requires protection before mounting. Both hosted systems passed the integrated virtual-device import, direct deleted-file recovery, whole-disk imaging and saved-image reopening workflows. Both hosted systems also passed overlapping imports from two independent protected native virtual disks, and the fresh ordinary installer matrix passed all four jobs. The final package matrix passed both builds and both fresh installations, including the packaged protection helper installed disabled, explicit enable, authenticated empty-source connection and disable on both hosted systems. Automatic source-return continuation, scheduled scans and healthy imaging checkpoints passed the grouped fixture test. **Run W/L is not release-qualified:** actual USB connections, automatic protection at connection, administrator service installation on the target PCs, damaged-media coverage and remaining parity requirements still need qualification or implementation. Use disposable test drives only. The C and D+ instructions below remain the qualified software baseline.

## Existing C and D+ software

Xel copies files from USB drives to a TrueNAS server, creates whole-disk images and searches for deleted files. You control it in a browser on your local network. The server keeps working when you close the browser. Internet access is unnecessary during use.

[Setup guide](docs/RUN_23_SETUP.md) · [28 screenshots](docs/screenshots/run23/README.md) · [Recovery guide](docs/RECOVERY.md) · [Run 23 results](docs/evidence/run23/release.md)

> **Use disposable test drives only.** Both installation methods passed the Run 23 software tests. The Lenovo x3650 M5 and its physical USB ports still need [Run 24](docs/RUN_24.md). Keep personal drives, boot disks and storage pool members out of the test.

[![Xel dashboard showing drive status and available tasks with demonstration data](docs/screenshots/run23/1280-02-dashboard.png)](docs/screenshots/run23/1280-02-dashboard.png)

## Choose what to save

| Your goal | Where to start | What you get |
| --- | --- | --- |
| Browse a connected drive | **Import files** → **Browse approved contents** | A read-only view of the volumes, folders and files. |
| Copy files to the server | **Import files** → **Preview import** | A verified copy of the accessible files or your selection, with the folder structure preserved. |
| Preserve the entire disk for later recovery | **Create disk image** | A raw image that includes free space, plus a map showing which sectors were read. Allow space for the entire drive and any files you extract later. |
| Open a saved image after disconnecting the drive | **Images & recovery** → **Browse image** | A folder view where you can select and extract files to a new location. |
| Look for deleted files | **Scan connected drive** before browsing, or **Search for lost files** on a saved image | Possible matches saved separately. Overwritten data may be unrecoverable. |

## Set up C or D+

The target is TrueNAS Community Edition 25.10. Choose one method at a time. Both support two simultaneous imports from separate USB ports. **No docking station is required.**

| Method | How it works | Before connecting drives |
| --- | --- | --- |
| **C** | Xel runs inside a Linux virtual machine with a dedicated USB controller. | Assign the controller to the virtual machine. Approve both ports and keep automatic mounting off. |
| **D+** | Xel runs in a container. A separate service on the server controls USB access. | Install the matching helper and port settings. The helper starts disabled. Enable it in administrator settings when ready. |

1. Follow the [offline installation and rollback guide](docs/RUN_23_SETUP.md). Match the package and configuration files to the [tested package record](docs/evidence/run23/receipt-cd90b59.json).
2. Sign in and open the [Setup guide](docs/screenshots/run23/1280-45-setup-guide.png). Check the destination, available space, permissions and protection status. Resolve any blocked checks before proceeding.
3. Connect one disposable drive per approved port. Check each drive individually and choose a different destination folder for each. Start each job separately and monitor both in **Jobs**.

## Copy files and check the result

1. Under **Import files**, choose the drive and allow read-only access. Select **Browse approved contents**, then open a volume in **Folder contents**. Choose **All paths** to search across folders.
2. Keep **Import all accessible volumes and files** checked for a full copy. **Clear it before selecting individual files or folders.** Searching or opening a folder alone leaves the full selection in place.
3. Choose **Preview import**, check the drive and destination, then **Start verified import**. To start later, use **Schedule and free space** while the drive permission remains valid, up to 15 minutes. Keep the drive connected.
4. Open the [job report](docs/screenshots/run23/1280-09-import-report.png). Check verified, failed, skipped and outstanding items. A file can appear before verification finishes. Download CSV, JSON or text for the full list of paths. Wait for confirmed release before unplugging the drive.

**If a drive disconnects**, leave the other job running. Reconnect the original and check **History**. Xel automatically continues eligible imports after checking the source, selection, destination and permissions. It verifies retained files again and protects existing files from being overwritten. A matching USB port alone is insufficient. A mismatch or uncertain release keeps the job on hold. Deliberate pauses and cancellations stay in effect.

**Large folders.** The native browser no longer stops at 100,000 entries or a 32 MiB listing. It shows 256 entries per page and searches the entire index. On both C and D+, the test listed **1,000,422 entries**, then copied and verified **321 selected files** after interruption, including one over 4 GB. A separate test reached a file 600 folders deep. Available space, permissions and filesystem limits still apply.

## Recover deleted files

**From a connected drive.** For a healthy test drive, choose **Import files** → **Scan connected drive** before browsing. Browsing uses the same one-time read permission. If you already browsed, wait for a fresh review or use a saved image. Check the separate recovery folder. The direct scan looks for deleted records on FAT16, FAT32, exFAT and NTFS. The report connects numbered output files to the original records. A successful copy cannot prove the deleted content was intact.

**From an image.** If the source is unreliable, image it first. Keep the image and its map together. Check the report for unreadable sectors. For automatic recovery after a complete image, open **Retries, recovery and schedule** and select **After acquisition** → **Recover deleted metadata**. Xel checks coverage and waits for confirmed release of the source. A partial range cannot trigger this step.

To search later, open **Images & recovery**, choose the saved image and use **Search for lost files**. Try **Search by signature** for files that have lost their names. Review the results before saving them in a new folder. See the [recovery guide and limits](docs/RECOVERY.md#limits-of-this-build).

## Screenshots

Select a screenshot to enlarge it. The [full gallery](docs/screenshots/run23/README.md) includes desktop and mobile views, setup, connected drives, reports and saved searches. All captures use test data from the Run 23 software.

| Selecting a folder on a large drive | Monitoring active jobs |
| --- | --- |
| [![Folder selection from a source with more than a million entries](docs/evidence/run23/cd90b59-large-selection.png)](docs/evidence/run23/cd90b59-large-selection.png) | [![Jobs in progress and controls](docs/screenshots/run23/1280-39-active-jobs.png)](docs/screenshots/run23/1280-39-active-jobs.png) |
| **Choosing recovery after imaging** | **Browsing an image with the drive disconnected** |
| [![Whole-disk image settings and follow-up recovery](docs/evidence/run23/cd90b59-after-imaging.png)](docs/evidence/run23/cd90b59-after-imaging.png) | [![Second volume of a saved disk image](docs/evidence/run23/cd90b59-saved-image.png)](docs/evidence/run23/cd90b59-saved-image.png) |

## What has been tested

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
