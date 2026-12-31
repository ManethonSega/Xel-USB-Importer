# Xel USB Importer

Use a connected USB drive to copy files, save a whole disk image or look for deleted files. A normal copy keeps the accessible files. Choose a disk image to preserve the partition layout and readable unallocated space for later recovery.

## TrueNAS 25.10

[Setup guide](docs/TRUENAS.md) · [Screenshots](docs/screenshots/run23hr/README.md) · [Results and remaining work](docs/RUN_23H_R.md) · [Windows and Linux](#desktop-options-w-and-l)

**[Xel-USB-Importer-TrueNAS-25.10-Setup.zip](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/artifacts/18328520454)** · Run 23H-R · GitHub may require sign-in. Keep the ZIP for later. The download expires on 31 March 2027.

**If you already deleted the app or virtual machine**, leave the remaining Xel folders, shares and startup entries in place. Extract the ZIP, open **Open me first.html**, copy **Xel-USB-Importer.pyz** to your private share and paste the matching command into **System → Shell**. Choose **6 · Clean reinstall and keep my data**, review the detected folders, then type **REINSTALL**. You need the retained private state to recover history. Reinstall cannot bring back files that were already deleted. [See the setup menu](docs/screenshots/run23hr/setup-C.png).

| Which method? | What you connect | What the installer manages |
| --- | --- | --- |
| **C** | Drives on the separate Renesas USB card | One Linux virtual machine, a private network link and the TrueNAS app |
| **D+** | Drives on standard USB ports | A TrueNAS custom app and a local USB service |

Choose one method at a time. Setup option 7 changes methods.

**Updating a working installation** · Keep the existing app, VM and storage. Extract the ZIP and open **Open me first.html**. Copy **Xel-USB-Importer.pyz** to the private share, paste the supplied command in **System → Shell**, then choose **3 · Update**. The update keeps the existing method. **7 · Change method** is a separate operation.

**Installing on a new server** · Follow the same guide and select **C** or **D+** when prompted. Select an existing storage pool or choose **0** to browse first. Leave DHCP enabled if you use it. You do not need Windows or a separate docking station.

**Opening Xel** · In TrueNAS, go to **Apps → Xel USB Importer → Web UI**. The app opens directly on your local network. Anyone who can reach the address can view files, run jobs and change resources. A TrueNAS login controls setup only. Keep the app on a trusted network.

[![Disk imaging in the installed C guest with virtual USB drives](docs/screenshots/run23hr/C-transfer-1280.png)](docs/screenshots/run23hr/README.md)

### Using the app

Open **Settings → Storage destinations** to select a pool or create a folder. To authorize another pool, run setup and choose **2**. Existing jobs keep their original destination. If **Connected drives** shows a service problem, choose **Repair USB service**. An empty list with a connected service just means there are no detected drives.

Use **Browse** for the connected drive and **Browse image** for the saved copy. Try the Xel reader or GNU ddrescue under **Transfers → Imaging engine**. Drive errors stay visible in the report. An older image may need a one-time integrity check.

1. Open **Connected drives** and check the drive name, size and port. Use **Browse** to open a volume, search for a file and copy selected items. **Copy all files** reads all supported volumes.
2. Choose a folder under **Save to TrueNAS** before starting work. Choose **Create disk image** if you want to explore the disk after you unplug it.
3. Check **Transfers**. Copy and verification are separate stages. A partial result needs attention. Use **Reports** to download details.
4. Choose **Release drive** and wait until Xel confirms release. For a saved image, open **Image library → Browse image**. Use **Search for lost files** for deleted names and **Search by signature** for file contents.
5. Under **Performance**, choose a profile or enter custom values. Blank speed means unlimited. Check **Active now** to see whether the server has applied a change.

[Option D+ desktop](docs/screenshots/run23hr/D-transfer-1280.png) · [C phone](docs/screenshots/run23hr/C-browser-390.png) · [D+ phone](docs/screenshots/run23hr/D-browser-390.png)

These screenshots come from the packaged C and D+ apps using emulated drives and disposable files. The [delivery record](docs/RUN_23H_R.md) distinguishes packaged software tests from behavior on physical hardware.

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

