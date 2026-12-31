# Xel USB Importer | Run 23H-R

**Historical record.** [Run 23H-R3](RUN_23H_R3.md) supersedes the deferral of simultaneous C and D+ in repair F01. Choose Combined in the current installer.

31 December 2026 · TrueNAS 25.10 · [Setup instructions](TRUENAS.md) · [Screenshots](screenshots/run23hr/README.md) · [Approved repair scope](RUN_23H_R_PLAN.md)

**Repairing a missing app or guest**. Choose **6 · Clean reinstall and keep my data**. Read the detected locations, then type **REINSTALL**. If the private state disk or database has been deleted, restoration requires a surviving copy. An installer cannot reconstruct data that no longer exists.

## Delivery

- [Offline setup](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/artifacts/18328520454) · [Package source](https://github.com/ManethonSega/Xel-USB-Importer/tree/27bf6c26973d2a1dd2c945384319aece65f4489c) · [Baseline](https://github.com/ManethonSega/Xel-USB-Importer/tree/b85c79a99d7e5835eb63781bb9e0e28254e64da2)
- Setup ZIP SHA-256 `2c13826c071048e0ad35c5de756d4de8babec6e9e962dca1c7d4e47031eb17db`
- Installer SHA-256 `348a21af3b9df8a3e686587900c6642c28a0edcedd3aa7125bad0a426464627a`
- [Packaged journeys and regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484) · [Browser journey](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300461)

The setup provides **one active method**. The C guest owns the dedicated USB card. D+ runs as an app with its helper on the host. Option 7 switches methods. Anyone who can reach the app can browse available data and change Xel settings. The TrueNAS installer handles private Xel datasets, shares and accounts on the selected pools. Settings selects among those destinations and adds folders without giving the web process a general TrueNAS administration credential.

## What failed and how it was checked

The old controller competed with the installer for the same lock during routine polling. Reboot could restart the controller. A retained receipt could then lead to a menu whose repair action required the missing VM. Setup now treats missing software and retained state separately. The [installer checks](../deployment/truenas/test_reinstall.py) use the actual menu, receipt, file-copy logic and a simulated TrueNAS API. [Additional lifecycle checks](../deployment/truenas/test_repair_workflows.py) cover two pools, inactive mounts, a missing primary receipt and larger resource requests. The checks use disposable data.

The USB and saved-image failures have independent tests. The reported layout suggested a possible boot image. A whole-disk ISO directory tree can sit outside the listed partition starts. The [generated hybrid disk](../tests/test_hybrid_iso.py) has a working tree alongside a protective MBR, GPT and four boot entries. The old reader missed it. The new reader can list the tree independently. No one examined the actual contents of the reported stick or image. Their filesystem, condition and recoverability remain unknown.

## Cumulative repair register

The following IDs belong only to this repair. The [original 44 product requirements and 16 tasks](RUN_23H_RESULTS.md#cumulative-register), earlier [scope](RUN_23H.md) and exclusions remain in effect. A pass refers to the test named in that row. **Simulated** means the host API or USB source was supplied by a test. **Packaged** means the installed code ran against virtual hardware or test services. None of these marks a physical server test as passed.

| ID and behavior | C | D+ | Evidence and limits |
| --- | --- | --- | --- |
| F01 Concurrent methods | Deferred | Deferred | Two independent managers would need coordinated device ownership and one catalog. Switching is available. |
| F02 Browse a saved image | Passed, packaged and simulated | Passed, packaged and simulated | After source removal, entered DOCS, previewed HELLO.TXT, extracted it and checked bytes. Registered an older raw file separately. |
| F03 Filesystems | Passed on samples | Passed on samples | FAT16, FAT32, exFAT, NTFS and ext4 were read through both paths. Whole-image ISO 9660 and FAT12 samples also passed through both entry points. These samples do not cover every extension or damaged filesystem. |
| F04 Partition discovery | Passed on samples | Passed on samples | [Partition checks](../tests/test_run7.py), [logical and extended partitions](../deployment/truenas/test_repair_events.py), hybrid boot entries, GPT backup and 512/4096 byte sectors. No source modifications. Conflicting maps are reported. |
| F05 Error messages | Passed, software | Passed, software | An unreadable directory reports an unavailable listing. A failed search does not show a completed bar. Old images with missing verification data have a separate path. |
| F06 Independent drive failures | Passed, simulated | Passed, simulated | [Two-drive test](../tests/lab_23hr_disconnect.py) interrupted a GNU image while the other copy completed and its contents matched. No definitive cause for the original service outage was inferred. |
| F07 Automatic recovery | Passed, simulated | Passed, simulated | Ten guest monitor replacements, standard-port poll failure, new connection IDs, writable source rejected and protected source resumed. Checked the resulting disk image against the source. |
| F08 Setup repair | Passed, simulated | Passed, simulated | Installer checks the USB API separately from HTTPS and reports its result. Host process termination during a physical transfer remains untested. |
| F09 Repair in the app | Passed, simulated | Passed, simulated | Connected drives and Settings trigger the same operation. It checks for active work and polls the supervised service. It cannot reinstall missing host software. Use setup if reconnection fails. |
| F10 Storage | Passed, simulated | Passed, simulated | Two distinct pool datasets, full path, usable space, access and setup-time quota when supplied. Reviewed active-job binding. Browser created Album and copied into it. Additional pools require installer option 2. Live ACL and quota effects remain untested. |
| F11 Progress and reports | Passed for imaging, remaining stages partly tested | Passed for imaging, remaining stages partly tested | Measured progress, current and average speed, remaining time, errors and verified bytes. Monitoring was sampled during imaging, copy and extraction. No exhaustive timing comparison for all scan, pause, recovery and indexing combinations. |
| F12 Host resizing | Passed, simulated. Physical host untested | Passed, simulated. Physical host untested | A request for 12 CPUs and 18 GiB waited for idle, then updated the simulated VM or app. Host memory availability, kernel enforcement at that size and physical restart are unverified. |
| F13 GNU ddrescue | Passed, packaged | Passed, packaged | Both engines remain selectable. [Fault test](../tests/test_managed_rescue.py) ran the actual GNU engine, resumed its map, retried and checked one missing 512-byte range. The damaged-device input was simulated. |
| F14 Functional tests | Passed, software | Passed, software | [Installed browser assertions](../deployment/truenas/installed_ui.py), [independent extraction](../deployment/truenas/workflow.py) and [browser byte checks](../tests/lab_23hr_browser.py) require specific files and visible actions. |
| F15 Browse a connected drive | Passed, software | Passed, software | Opened DOCS directly, searched HELLO, previewed the text, chose the file and compared copied contents before imaging. |
| F16 Reinstall after deletion | Passed, simulated | Passed, simulated | Removed runtime objects in the test API, retained private data and checked existing file identities and bytes after option 6. |
| F17 Installer conflict | Passed, simulated | Passed, simulated | Tested installer entry during idle polling and a legacy lock. Resource changes still serialize with actual setup work. |
| F18 Leftover state | Passed for tested cases | Passed for tested cases | Tested interrupted replacement, stage cleanup, fallback receipt and failed updates. Older installations without any trustworthy receipt cannot be adopted by name. |
| F19 Startup registration | Passed, simulated | Passed, simulated | Reconciled the Xel POSTINIT record and checked removal. Actual TrueNAS reboot untested. |
| F20 Cleanup | Passed, simulated | Passed, simulated | App, startup entry and C VM removal checked. Private files, former versions, import datasets and the private bridge can remain for reuse. Xel-owned share access is disabled where present. Actual port and card release after host shutdown untested. |
| F21 Reinstallation menu | Passed, simulated | Passed, simulated | The first menu lists missing components and offers option 6 with detected folders. |
| F22 Missing runtime | Passed, simulated | Passed, simulated | New VM from retained state or new app from a stopped state copy. Runtime boot and application tests performed separately. |
| F23 Deleted share and unavailable pool | Passed, simulated | Passed, simulated | C restores the proven share and account when ownership matches. D+ keeps direct dataset access without the share. Offline datasets stay out of the mounts until reconnected. Changed ownership or reused IDs do not trigger reassignment. |

## Audit against the development rules

1. No new login, approval, activation or artificial capacity requirement was added.
2. Both methods, both imaging engines, advanced tools, navigation and earlier access controls remain available. No complete comparison of all 44 features on physical hardware was performed.
3. One installer covers setup, repair, reinstall, update, switching and removal. Recovery of an interrupted attempt uses the saved setup record.
4. Unknown geometry, unreadable content, incomplete verification, missing state and offline destinations are different outcomes.
5. The host applies actual allocations. Pending and effective limits are separate. A real server may refuse an allocation.
6. No operator qualification or physical-media trial is required by setup.
7. Source read-only access, boot and pool exclusions, identity checks, independent verification and overwrite protection remain in place.
8. Changes to setup, the startup controller and private storage management were disclosed. The owner authorized access to Xel-only destinations on pools selected in setup.
9. Tests exercise UI, real file bytes, error recovery and separately installed services. Host simulation and packaged testing remain distinct.
10. Unverified physical behavior and partial observations are listed above. H01 through H12 remain unperformed for both methods.
11. The original task register remains linked. The 23 repair IDs are a separate list.
12. F01 remains optional. Scope does not include simultaneous use, forced adoption of an unknown dataset, unlocking encrypted media or new disk-container formats.
13. This report records failed iterations, corrective changes and evidence gaps.
14. [The guide](TRUENAS.md) covers a new server, a working installation and a missing runtime. Menus are illustrated separately. Independent use by the intended end user has not been observed.

## Verification notes

### Scope and evidence

- Compared the interface with the baseline by parsing buttons, links, input fields, selectors, text areas and disclosure controls. The managed page retained its 38 elements and added seven. The archive page retained 211. This checks static markup. The browser checks below exercise actual actions.
- [Browser checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300461) and [the 848-test regression job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/job/163967936648) passed. The Python suite took 157.519 seconds. [The method switch](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/job/163967936172) used disposable private state. No private server or user media were involved.
- The C and D+ browser tests assert a readable nested file under DOCS on the source and in a saved image. Recovery checks require sample content on disk, including deleted content. The separate hybrid browser test compares every byte of the selected file, the image and the extracted result. Its USB transport is simulated. The two-drive interruption test compares the resumed image byte for byte and checks the other drive's copy.
- A focused Chromium check passed the real transfer meter three controlled byte counts at one-second intervals. For copying, imaging, verifying and recovering, the card showed 50%, 1.0 MB/s current, 1.5 MB/s average, two seconds elapsed and three seconds remaining. After pause it omitted current speed and ETA. This measures the calculation and rendering, not real equipment throughput.
- The first generated exFAT sample lacked usable directory timestamps. Correcting the test sample and checking the file bytes again passed on both routes. Support for every malformed exFAT directory was not established.
- The installer tests use a simulated TrueNAS control plane with retained files. The packaged runtime tests use separate disposable environments. They do not prove a continuous install, deletion, reboot, reinstall and recovery cycle on TrueNAS hardware. A recovery test with a surviving private state does not establish recovery if that state was destroyed. Older C records without a stored owner UID may need restoration of a missing file account from backup.
- The focused checks, one consolidated independent review and its corrections covered installers, storage ownership, application controls, device reads and failure paths. Original testing instructions requested a single candidate build. The [first run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52956424035) also launched extra checks because the reduced-run marker was missing. Corrections required [another build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52957531927) and a [subsequent build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52958337214). A separate browser check exposed an outdated assertion and a misleading completion bar on failure. The final package includes the correction. No periodic reruns are scheduled by this repair.

### Final candidate timing

GitHub recorded 12 minutes and 45 seconds from the workflow creation to the final job finishing. Jobs overlap. Wait is the interval from job creation to start. Active includes runner setup. Inside the installer job, the 19 setup, 23 lifecycle and three event tests took 23.705 seconds combined. The Linux guest and installer build step took 150 seconds.

| GitHub job | Wait | Active | Result |
| --- | ---: | ---: | --- |
| [Switch methods](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/job/163967936172) | 2 s | 8 s | Passed |
| [Build and test runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/job/163967936597) | 3 s | 284 s | Passed |
| [Python and browser tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/job/163967936648) | 3 s | 257 s | Passed |
| [Installer checks and build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/job/163970039644) | 3 s | 218 s | Passed |
| [C virtual guest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/job/163971655442) | 3 s | 253 s | Passed |
| [Verify published ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/job/163971655502) | 3 s | 102 s | Passed |
| [D+ container](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484/job/163971655535) | 3 s | 82 s | Passed |

The reduced workflow skipped the separate legacy archive reload job. The [virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300527) passed its own guest, file-backed ZFS and CIFS checks. The [integration workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300487) also passed. Separate disposable environments cannot establish the configuration of a particular NAS.

### Download verification

The delivered ZIP matched the SHA-256 published by GitHub. ZIP integrity, SHA256SUMS, the embedded revision and the installer verification command passed. The installer Python sources and corresponding extracted app files were compared against the checkout. The extracted app and packaged native tools passed the two hybrid browser journeys, FAT12 reads and two-drive interruption checks with simulated sources. The backup was also reconstructed offline from its two parts in reverse selection order and compared against the published hash.

The last repository update adds evidence, a test script and documentation only. The installer revision identifies the exact software build above.
