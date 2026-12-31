# Run 23H-R4 | Continue interrupted images

Baseline [R3](RUN_23H_R3.md), commit 77091ae83dbfaa2ea2c09cdfaf701f04b110c8b7. Keep all existing methods and controls.

1. Unplugging a sibling, including delayed partition events, must leave the unchanged protected source running. A replacement must revoke the old reader.
2. Recover closed readers without taking a live reservation. Distinguish a refused open from unconfirmed release.
3. Reopen an existing image in place. Retain the job, selected location, original fingerprint, partial bytes and recovery map. Check the original before appending. Permit manual resume of stopped images. Never restart a stopped or revoked job automatically.
4. Keep overall progress visible alongside the verification phase and preserve it on a failed retry.
5. Check interruption, restart, mismatch, retry, verified bytes and the packaged release on C, D+ and Combined. No new credentials, permissions or production test requirements.

## TrueNAS 25.10 package

[Download the setup ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53020026831/artifacts/18352988653) · [Packaged source](https://github.com/ManethonSega/Xel-USB-Importer/tree/ac89940710c0625a020f2bbd1142db7a2e38ec2b) · [Hosted results](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53020026831) · [Resume screenshots](screenshots/run23hr4/README.md)

- ZIP SHA-256 `509249ab1fa3c15efdbf3a9ec23ec75a7243424324ba3b9c7ca61930bcffa847`
- Installer SHA-256 `28ee9ad4cb0cc231d167a8b06fce6a8aafa4343436fff2009990feaf0a298103`
- The GitHub download requires sign-in and expires on 31 March 2027. Keep a copy of the complete ZIP.

## Why a second drive could interrupt the first

The managed card reader could receive a delayed disk or partition removal after the device had already left inventory. The unknown event invalidated the remaining connections. This was reproduced with synthetic inventory events. A host controller reset or power interruption on a specific machine cannot be ruled out without its logs.

R3 cleared the saved and total counts before the reader reopened. A refused open could then look like an unconfirmed release, with zero bytes displayed. The old partial could still be present. R4 associates delayed events with the affected port, checks worker exit before releasing a reservation, distinguishes a refused open from a lost reply and recovers the byte count from the original job. A reader that has lost contact must reacquire the original source.

## How to continue

1. Leave the hidden partial and job state where they are. Keep the original drive in its original port. Allow unrelated transfers to finish or pause them.
2. Follow [Update](TRUENAS.md) with option **3** and **UPDATE**. Keep the same method and destination.
3. In **Transfers → All**, identify the original image by destination. An interrupted job can retry automatically. Choose **Resume** for a paused or stopped job with saved data. If a row is hidden, open **Reports** and expand the matching job.
4. **Saved image data** shows overall progress. **Checking saved image bytes** measures the comparison of previously written data. The check can take time on a large image. Let it finish. The remaining bytes are then written to the same partial and the result is verified before registration.

The Xel reader needs the same source, job record and matching partial. GNU ddrescue also needs its original map, since a sparse file's length alone does not establish recovered coverage. If a previously saved range has become unreadable or is different, Xel can leave the partial in place without completing the job. A missing original job, deleted bytes, arbitrary orphan files and unrestricted migration between methods are outside the demonstrated recovery path.

## Reduced verification and audit

| Scenario | Evidence |
| --- | --- |
| Delayed disk and partition events, replacement, dead and busy workers | [Reader isolation tests](../tests/test_r4_isolation.py) exercised independent ports, a changed source, exclusive access, verified exit and a disappearing standard USB device. |
| Interrupted write, failed reopen and restart | [Continuation test](../tests/r4_resume.py) retained a 2 MiB prefix in a 5 MiB file and checked the same file identity, contents, SHA-256, map and registered image on C, D+ and each Combined reader. An additional run used the actual R3 managed transfer module to create the zero-counter failure, then R4 reopened its job. All four combinations finished. |
| Browser | [Chromium workflow](../tests/lab_23hr_browser.py) on C and D+ used actual forms and generated media. Both showed 40% saved while checking the prefix, continued stopped images in place and opened saved data after source removal. Clearing history and undo preserved output. |
| GNU ddrescue | [Real GNU engine and adapter](../tests/test_managed_rescue.py) used generated input with an injected bad sector and disconnect. [Two-drive checks](../tests/lab_23hr_disconnect.py) covered an independent copy, outage, rejection of a writable source, service recovery and reconnect on both methods. |
| Publication and file preservation | [Checkpoint tests](../tests/test_r4_checkpoints.py) exercised a crash after final rename, a changed prefix, a missing partial, an unrelated final image and a missing or inconsistent GNU map. |

The focused local suite ran 37 cases with one local socket skip. The four checkpoint tests and two additional worker cleanup cases passed separately. The independent review led to the pre-rename record, GNU map checks and a corrected transfer filter. The software tests used disposable files and emulated devices. Physical controllers, the owner's installation and the contents of any real partial were not inspected. No additional user permissions, login, hardware checks or changes to storage policy were introduced.

## Hosted runs and delivery checks

- [Regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53020026831/job/164170673210) passed all 856 discovered cases, including the socket test skipped by the local environment. The [installer build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53020026831/job/164180076707) passed 19 setup, 42 maintenance and 3 event tests. The simulated NAS method-switch test preserved share identity and private state.
- The [virtual USB crash test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53020026785) timed out on the first attempt at the lab reader's open request. The [isolated retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53020026785/job/164182022624) passed on unchanged code. It verified that drive A kept its read handle and exact bytes when B was removed and reinserted, rejected B's stale handle, and checked a killed reader and unchanged source files. This exercised the lab configuration. The reason for the initial timeout remains unconfirmed.
- The [installed D+ job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53020026831/job/164181784407) passed emulated parallel copy, recovery, verified imaging, independent extract after release and restart. Combined continuation was tested at the app layer with each provider and disposable files.
- [GitHub verified the ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53020026831/job/164181784101). A separate download matched the 671,284,415-byte ZIP digest, revision, installer digest, embedded launch command and guide. Offline archive verification passed. Nine setup modules, ten runtime files and the six changed guest files matched source. Running the extracted app with the older transfer module reproduced the failed open and zero counters, then all four continuation cases and eleven focused checks passed with the packaged code and native programs. The reduced plan skipped the separate full archive reload job. The linked setup comes from GitHub, independently of a local fallback built during the queue delay.
- [Boot and installed workflows](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53020026831/job/164181784165) passed first launch and interrupted restart, C with an emulated four-port controller, parallel verified imports, deleted-file recovery, imaging over SMB 3.1.1 and browsing after USB release. The installed Combined app completed concurrent copying and imaging with the card in each role, including reload, the private reader link and simulated standard ports. All four hosted workflows finished successfully.
