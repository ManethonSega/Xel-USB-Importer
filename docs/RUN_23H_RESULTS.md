# Run 23H revision 2 | TrueNAS delivery record

[Requirements and decisions](RUN_23H.md) · [Setup](TRUENAS.md) · [Screenshots](screenshots/run23h/README.md)

**31 December 2026.** Both managed routes share one build. The observations below concern the software. Real TrueNAS orchestration, hardware and the owner's actual image remain unverified. H01 through H12 were skipped at the owner's request. They do not gate the app. No server was accessed or changed.

## Package and reproducibility

- [Xel-USB-Importer-TrueNAS-25.10-Setup.zip](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507/artifacts/18317807649) · 670,927,184 bytes. The GitHub link expires on 2027-03-31.
- ZIP SHA-256 `6bd84e8d6b576be48087b0b919476c0b12062404f6f9103004bdde0c1f80adb2`
- Source [6d8c8099b1835a46231b7e94df0e75af209f0352](https://github.com/ManethonSega/Xel-USB-Importer/tree/6d8c8099b1835a46231b7e94df0e75af209f0352) · [GitHub run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507)
- [Build and 19 installer checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507/job/163894098213) · [Independent archive verification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507/job/163896262355) · [845 regression checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507/job/163890463662) · [Switching](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507/job/163890464183)
- [Installed C](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507/job/163896262373) · [Installed D+](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507/job/163896262392)
- Additional workflows for the same revision cover [browser journeys](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079546), [integration](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079490), [virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079530), [desktop packages](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079622), [disk protection](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079522) and [filesystems](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079535).

## What changed

The earlier installation used browser pairing and separate simplified screens. The managed entry now opens directly, with the full navigation rail and the existing archive workspace. The former 3 CPU and 5 GiB allowance came from allocating 4 CPU and 8 GiB and then making fixed deductions. The new installer reports host capacity, with editable values and measured running limits. Xel checks the connected source before reading it and compares the output with independently read bytes. Deferred formats stay deferred.

Anyone who can reach the private app address can browse accessible files, start jobs or change Xel settings without a TrueNAS session. The approved startup service runs locally with administrative rights for Xel's resources and the D+ USB helper. The web process has neither the middleware socket nor the host disk namespace. Setup creates a private storage account for the selected import dataset. It never grants access to existing private shares by default.

## Findings by task

A pass covers the named observation. Untested means the evidence does not establish that behavior. A blocked item remains open. See the [exact checklist](RUN_23H.md#ordered-work-and-acceptance-checklist) for the full criteria.

| Task | C | D+ | Evidence and scope |
| --- | --- | --- | --- |
| 01 · Preserve the product | Passed | Passed | [Rules](../AGENTS.md), [register](REQUIREMENTS.md) and current review. Superseded defaults remain documented in Git history. |
| 02 · Reproduce symptoms | Passed on samples | Passed on samples | Previous database, interrupted image and misidentified FAT boot area. No assumption about the actual partition table. |
| 03 · Direct access | Passed | Passed | No login or pairing prompt. The managed dashboard links to the archive tools. Not every legacy action was exercised. |
| 04 · Install and switch | Passed, virtual guest | Passed, Docker | Method changes used disposable filesystem images and simulated TrueNAS calls. Actual host provisioning, reboot and rollback remain untested. |
| 05 · Destinations | Passed for folders | Passed for folders | Folder creation, navigation and saved shortcuts inside the installer-granted location. Settings can switch between permitted folders. Adding the first storage pool requires option 2 in setup. Adding another pool from the app is unavailable. |
| 06 · USB access | Passed, virtual USB | Passed, emulated disks | Separate sources on each path. The local service excludes boot, pool and busy disks. |
| 07 · Browse | Passed, virtual USB | Passed, emulated disks | A FAT volume whose boot bytes resemble a protective partition and a partitioned FAT disk. The full filesystem matrix was not repeated. |
| 08 · File transfers | Passed, virtual USB | Passed, emulated disks | Selected file, complete folders, simultaneous jobs and verified content. A full multi-terabyte workload was not run. |
| 09 · Disk images | Passed, virtual USB | Passed, emulated disks | Compared raw image bytes to the input. The managed reader produces a GNU-compatible map. The separate GNU ddrescue engine is not an interchangeable backend here. |
| 10 · Previous images | Passed | Passed | Previous application state, settings, history, interrupted indexing, SHA-256 and read-only inspection after restart. |
| 11 · Recovery | Passed, virtual USB | Passed, emulated disks | Known deleted content from USB and saved images. Signature tools remain in the archive workspace. All deep-scan combinations were not exercised. |
| 12 · Continuation | Passed on simulated loss | Passed on simulated loss | File and image reconnection exercised separately from the installed runs. |
| 13 · Progress and reports | Passed, image | Passed, image | The browser test checks for live stage, rate, progress and remaining time. Reports tested separately. Some scan stages do not supply a byte total or estimate. |
| 14 · Resource changes | Passed inside guest | Passed with simulated host | The 12 CPU, 20 GiB and six-job request persisted against a simulated host. Automatic growth of a real TrueNAS VM and changes to real host limits are untested. |
| 15 · Review | See checks below | See checks below | Updated guide, README and screenshots. Setup uses simulated TrueNAS. No real administrator screen or host-resize screenshot. |
| 16 · Setup | Passed, ZIP | Passed, ZIP | One ZIP for setup, update, repair and changing method. |

## Checks and boundaries

- [C](../deployment/truenas/boot-test.sh) booted the packaged guest, transferred through encrypted SMB, handled a change of address and reopened without pairing. The test used a virtual four-port controller. The previous database upgrade ran separately from this boot test.
- [D+](../deployment/truenas/dplus_lab.py) ran the packaged app and local helper with emulated USB reads and temporary storage. The helper setting persisted through restart. There was no prior managed D+ production installer in the upgrade test. The D+ migration case used the previous shared database.
- [Shared sequence](../deployment/truenas/workflow.py) and [installed screens](screenshots/run23h/README.md). Both runs browsed folders, copied a selection, ran a copy alongside imaging, recovered deleted data and read the saved image after source release. Browser checks opened the image and observed live transfer progress. API checks compared the recovered files. Reconnection and the larger resource change ran separately.
- [Timing](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507) for the final packaging workflow, including waiting for runners, was **18 min 33 s**. Jobs overlap. Times below exclude development and earlier repairs.

| Job | Queue | Execution |
| --- | ---: | ---: |
| Runtime build and checks | 2m 41s | 5m 02s |
| Regression | 1m 43s | 5m 56s |
| Switch | 3m 00s | 11s |
| Installer build and checks | 1m 19s | 3m 15s |
| Download preservation | 55s | 43s |
| C boot and workflows | 2m 00s | 4m 16s |
| D+ workflows | 1m 41s | 1m 15s |

### Additional checks

- [Previous state and interruption reproductions](run23h/README.md). A FAT copy was interrupted after a known file and 1 MiB of a second file. Both managed routes validated and reused 1,048,595 bytes after the connection changed. The resulting data and exported digest matched. This uses the native filesystem reader with emulated input.
- [Image interruption and bad sector](../deployment/truenas/upgrade_check.py). With a simulated input failure, 512 bytes were missing and the subsequent data remained. GNU ddrescuelog independently read the damage map. A separate disconnect reused a verified 1 MiB prefix on reconnection. These are isolated software checks.
- [Switching](../deployment/truenas/switch_lab.py) exercised D+ to C, back to D+ and back to C using real ext4 state images with simulated API calls. The app retained storage, state and the original VM identifier.
- The reduced run omitted the duplicate offline reload and repeated long benchmarks. Tests of API calls, synthetic data and guest boots do not prove physical write protection or access on a particular NAS. The installer uses a single administrator Shell command.

## Cumulative register

The following index keeps each original requirement tied to the relevant implementation and test outcome in the table above. The managed instructions supersede mandatory pairing, certification, fixed resource ceilings, repeated device approvals and default-off USB on a fresh D+ install. A deliberately disabled D+ helper stays disabled across restart.

| ID | Behavior | Tasks | Implementation and evidence |
| --- | --- | --- | --- |
| F01 | Offline interface | 03, 04 | [usb.js](../xel_importer/static/usb.js) |
| F02 | Setup wizard | 04, 05 | [manager.py](../deployment/truenas/manager.py) |
| F03 | Authorization | 03, 05 | [usb.js](../xel_importer/static/usb.js) |
| F04 | Actual destination tree | 05 | [storage.py](../xel_importer/storage.py) |
| F05 | Device discovery | 06 | [usb_service.py](../deployment/truenas/usb_service.py) |
| F06 | Protect originals | 06 | [usb_service.py](../deployment/truenas/usb_service.py) |
| F07 | Prevent wrong-disk access | 06 | [usb_service.py](../deployment/truenas/usb_service.py) |
| F08 | Filesystems and partitions | 07 | [native_reader.py](../xel_importer/native_reader.py) |
| F09 | Preflight | 05, 08 | [storage.py](../xel_importer/storage.py) |
| F10 | Complete file import | 08 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F11 | Deep directory trees | 08 | [native_reader.py](../xel_importer/native_reader.py) |
| F12 | Safe output | 08 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F13 | Integrity | 08, 09 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F14 | Disk imaging | 09 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F15 | Damaged drives | 09, 12 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F16 | Image integrity | 09 | [imaging.py](../xel_importer/imaging.py) |
| F17 | Image library | 09, 10 | [imaging.py](../xel_importer/imaging.py) |
| F18 | Browse and extract | 07, 10 | [imaging.py](../xel_importer/imaging.py) |
| F19 | Deleted-file recovery | 11 | [imaging.py](../xel_importer/imaging.py) |
| F20 | Metadata recovery | 11 | [imaging.py](../xel_importer/imaging.py) |
| F21 | Deep recovery | 11 | [imaging.py](../xel_importer/imaging.py) |
| F22 | Parallel work | 12 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F23 | Job controls | 12 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F24 | Progress | 13 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F25 | Interruption | 12 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F26 | Safe removal | 06, 12 | [usb_service.py](../deployment/truenas/usb_service.py) |
| F27 | Reports and history | 13 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F28 | Alerts | 13 | [usb.js](../xel_importer/static/usb.js) |
| F29 | Resource settings | 14 | [performance.py](../xel_importer/performance.py) |
| F30 | Data retention | 04, 12 | [imaging.py](../xel_importer/imaging.py) |
| F31 | Installation and switching | 04, 16 | [manager.py](../deployment/truenas/manager.py) |
| F32 | Option C | 03, 04, 06, 08 to 16 | [manager.py](../deployment/truenas/manager.py) |
| F33 | Option D+ | 03, 04, 06, 08 to 16 | [usb_service.py](../deployment/truenas/usb_service.py) |
| F34 | Device registry | 06 | [usb.js](../xel_importer/static/usb.js) |
| F35 | Approval and revocation | 03, 06 | [usb.js](../xel_importer/static/usb.js) |
| F36 | Separate permissions | 05, 06 | [storage.py](../xel_importer/storage.py) |
| F37 | Selective imports | 08 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F38 | Duplicate awareness | 08 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F39 | Scheduling | 12 | [usb.js](../xel_importer/static/usb.js) |
| F40 | Chained jobs | 11, 12 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F41 | Resource profiles | 14 | [performance.py](../xel_importer/performance.py) |
| F42 | Diagnostics | 03, 13 | [app.py](../xel_importer/app.py) |
| F43 | Safe degradation | 06, 07, 13 | [managed_usb.py](../xel_importer/managed_usb.py) |
| F44 | Upgrade and portability | 04, 10, 16 | [manager.py](../deployment/truenas/manager.py) |
