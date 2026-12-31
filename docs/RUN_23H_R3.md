# Xel USB Importer | Run 23H-R3

[Setup and recovery](TRUENAS.md) · [Screenshots](screenshots/run23hr3/README.md) · [Plan and acceptance criteria](RUN_23H_R3_PLAN.md) · [14 development rules](../AGENTS.md)

## Delivery for TrueNAS 25.10

- [One installer for C, D+ and Combined](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53009537858/artifacts/18349230364) · [Packaged source](https://github.com/ManethonSega/Xel-USB-Importer/tree/f7a04986beb4ae140a54d0f509502b042ebd070d) · [Hosted results](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53009537858)
- ZIP SHA-256 `b98cfef82f6215967a945a59431e343d78cd63c4ead5cf81b2becb7513227095`
- Installer SHA-256 `f8f07fe3b58c991aa82959160a2c829650577f8f54253fccac2db98efa567079`

Keep a copy of the complete ZIP for a future installation. Use **3** and **UPDATE** for an existing app. If an earlier change stopped midway or the VM was deleted, use **6** and **REINSTALL** after checking the listed locations. Leave surviving Xel folders and accounts in place. Setup can reconnect existing data, but cannot recover erased files without another copy.

**One app, both kinds of USB ports.** Use setup option **7**, type **Combined**, then **SWITCH**. New users can select **Combined** during installation. Allow any current transfers to finish first. One app handles the destination list, transfer queue, image library and history. The Standard USB switch affects the standard ports. C alone continues to use a private SMB share. D+ alone uses direct storage without a VM. Combined writes directly and uses a separate reader VM for the card. The app shows the reader allocation separately from the resources available to the web and transfer workers.

**Access and permissions.** This release keeps direct Web UI access. Anyone with access can use the enabled readers and change shared transfer history. Combined uses the existing installer certificate on a private guest link. The web process has no general host API or raw host disk access. C follows server policy for SMB 3.1.1. Data on this private bridge can travel unencrypted. No global SMB, browser HTTPS or storage encryption setting is changed.

## What was measured

The [pipeline test](../tests/r3_pipeline.py) compared the [R2 baseline](https://github.com/ManethonSega/Xel-USB-Importer/tree/e5bc7176bafe53818dc1fa423d3091c3a73e8151) with R3 during development. The dates and times in these measurements belong to the software test. There was no connection to the owner's TrueNAS server. One matched sample per method used the same generated 96 MiB ext4 image on warm local storage, nine available logical CPUs, Unlimited, a local socket pair, a memory-backed target and independent output hashes. The workload covers a 64 MiB file and 128 files of 16 KiB. File rates exclude inventory. The totals below include inventory and verification. Imaging includes independent read-back in Xel. The test harness checks the resulting files again, outside the measured interval.

| Operation | C before and after (MB/s) | D+ before and after (MB/s) |
| --- | ---: | ---: |
| Reader transport and hashing | 31.90 → 369.64 | 22.34 → 288.10 |
| Xel image write | 27.09 → 119.31 | 15.76 → 70.92 |
| Xel image including verification | 24.15 → 81.27 | 14.60 → 52.67 |
| GNU ddrescue write | 35.04 → 162.27 | 24.76 → 79.55 |
| GNU ddrescue including verification | 29.62 → 85.94 | 19.00 → 52.43 |
| Large file | 26.94 → 67.83 | 19.23 → 65.45 |
| Many small files | 1.89 → 2.46 | 1.04 → 3.25 |

For a 96 MiB disk the C reader sent 100,676,630 response bytes instead of 134,220,379. D+ sent 100,677,504 instead of 134,220,675. All ten candidate jobs avoided text payloads. Control headers remain structured. Every result matched the expected contents. The same small-file workload still required 346 reads per method. Enumeration, per-file work, flushes and verification still cost time. Rates on physical media depend on the USB link, source drive, error recovery, other work and storage.

[Raw stage and timing data](run23hr3-measurements.json) · [Combined test](../tests/r3_dual.py)

In the simultaneous test, C copied the large file while D+ imaged with Xel reader. Both were active for 1.788 seconds of 4.805 seconds total. With their roles reversed and GNU ddrescue on C, they overlapped for 2.617 seconds of 4.404 seconds. The aggregate verified payload rates were 34.92 and 38.10 MB/s. These are separate concurrency checks with both TLS relays, independent source files and shared rate control. They include the harness verification and are unsuitable for comparing hardware or predicting a time for a 931.5 GiB disk.

### Storage comparison

The [packaged guest check](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53009537858/job/164139648108) measured a separate 64 MiB verified storage operation. The two SMB shares used the same test endpoint. The direct destination used local test storage. This isolates a storage operation without timing a physical USB read.

| Storage | Observed SMB cipher | Wall time | Client CPU time |
| --- | --- | ---: | ---: |
| Server negotiation | None | 0.1302 s | 0.0960 s |
| Server requires encryption | AES-128-GCM | 0.1397 s | 0.1116 s |
| Direct local | No SMB | 0.0785 s | 0.0658 s |

The direct path avoids the extra network hop. The small cached samples varied between builds, including a reversal in the SMB timings. These results do not establish encryption as the cause of the slow HDD. Use the same drive, port, destination and job type when comparing physical speeds.

## Requirements and evidence

R3 preserves the [original functions and tasks](RUN_23H_RESULTS.md), [F01 to F23](RUN_23H_R.md) and [F24 to F45](RUN_23H_R2.md). The earlier deferral of simultaneous use in repair F01 is superseded. These are separate registers. Earlier dated test results remain historical.

The columns name the strongest evidence for each method. Shared code means that behavior was exercised separately on the standalone methods. Host and switch fixtures simulate the TrueNAS API. Installed tests use packaged programs with emulated devices.

| R3 | C | D+ | Combined | Result and coverage |
| --- | --- | --- | --- | --- |
| 01 | Register | Register | Register | Registered the reviewed baseline, rules and changed F01 decision. The remaining earlier scope carries forward. |
| 02 | Reproduced | No C guest | C guest path | [Pending-change reproduction](../deployment/truenas/test_reinstall.py) covers the running original VM, apps-pool and Trial. The original 6, 5, 3 sequence reached both reported errors. |
| 03 | Host fixture | Host fixture | Host fixture | Separate simulated snapshots cover repair, update, rollback, removal, reinstall and a method change. Tests also cover a lost start response, mixed disk versions, an unrelated disk, active work and a failed shutdown followed by retry. |
| 04 | Host fixture | Host fixture | Host fixture | [Host fixtures](../deployment/truenas/test_repair_workflows.py) cover missing runtime components, ownership checks, a second pool, startup registration, offline storage, storage retry and fresh or repaired Combined. No forced VM shutdown. |
| 05 | Measured | Measured | Concurrent sample | The before and after comparison above isolates the software path. It does not measure a real HDD or RAIDZ pool. |
| 06 | Transport and guest | Transport and app | Live bridge | Two binary reader handlers and a version-aware client. [Frame tests](../tests/test_r3_stream.py) exercise fragmented 1 MiB TLS replies, an offset of 4 TiB, wrong job, connection and range, media errors, truncation and cancellation. Older readers retain compatibility. |
| 07 | Two workers | Two workers | Shared rate | One database worker context per USB transfer. Two concurrent workers waiting at 0.01 MiB/s switched to Unlimited during the first block. The test includes a count of opened connections. |
| 08 | Both engines | Both engines | One per source | Ordered writes overlap with one subsequent read. The GNU adapter honors the rescue map. [Fault test](../tests/test_managed_rescue.py) covers disconnect, retry, resumed output and one damaged sector with a known offset. |
| 09 | File samples | File samples | Concurrent copies | Reused parser sessions and folder handles. Compared selected files and the small-file tree with independent checksums, report paths and counts. |
| 10 | SMB tested | Direct storage | Direct storage | Removed the forced encryption flag at the common C mount point. Existing server policy remains authoritative. Guest status distinguishes positive mount evidence from an unknown state. |
| 11 | SMB sample | Local sample | Direct sample | Combined writes to the selected host dataset. Standalone C retains its share. See the destination comparison above. |
| 12 | Guest | App | Both | One host application, catalog and scheduler. The card VM in Combined runs a reader and no second web app. |
| 13 | Emulated | Emulated | Both together | Separate observations and connection generations. The standard provider excludes the card controller. [Disconnect checks](../tests/lab_23hr_disconnect.py) on both standalone methods covered concurrent work, a writable replacement and automatic continuation. |
| 14 | Card source | Host source | Both directions | The simultaneous tests above cover both directions with independent hashes. The installed app also saw four drives. With a deliberate test rate of 2 MiB/s, card copy and standard imaging overlapped (2.016 MB/s total), then standard copy and card imaging overlapped (1.733 MB/s total). The host app was recreated and retained all four jobs. |
| 15 | Switch fixture | Switch fixture | Switch fixture | [Switch test](../deployment/truenas/switch_lab.py) uses a simulated TrueNAS API and disposable ext4 state. The retained catalog and history move between methods. Rollback keeps a copy of the older catalog and brings the latest state forward. |
| 16 | Browser | Browser | Filters and layout | [Installed screens and browser fixtures](screenshots/run23hr3/README.md). C and D+ keep the dedicated workspaces and both imaging engines. Setup option 7 owns method changes. |
| 17 | Fixture | Fixture | Shared controls | Diagnostics include live worker status, protected source counts, available driver and link data, rate configuration and phase timings. A missing measurement remains unknown. Tested diagnostic export after GNU imaging without the private folder label. |
| 18 | Journey | Journey | Verified outputs | Independent output checks, filesystem identity checks, independent image browsing and separate deletion of the image. Recovery outputs, maps and unrelated files stay in place. |
| 19 | Browser and restart | Browser and restart | Shared history code | The [browser checks](../tests/lab_23hr_browser.py) cover single and multiple removals, filtered clear-all, a second session, reload, Undo, live work and retained output. Reports and restart state stay separate. |
| 20 | Both engines | Both engines | Both directions | Both image engines saved to the selected Trial directory with the new folder empty. The form, API, worker, map and registered path agreed. The source was removed and a known file extracted from the image. |
| 21 | Browser and faults | Browser and faults | Shared release code | A stopped read needs a release receipt. A lost reply can be checked against its original job and connection. The browser test distinguishes confirmed release from an outstanding warning and retains partial output. |
| 22 | Reduced checks | Reduced checks | Extension | Focused checks, one consolidated review and hosted reduced checks. Earlier candidates exposed a memory mismatch in the Combined fixture and cancellation compatibility failures. These are recorded separately from the final results. |
| 23 | Same ZIP | Same ZIP | Same ZIP | Downloaded the exact release in 15 parts. The 671,248,559 bytes matched GitHub’s ZIP digest. All six entries, matching launch commands, guide, installer verification, source revision, nine setup modules, nine app files and four native tools checked. |

The [extra blank-folder test](../tests/r3_blank.py) used the final package’s reader. A pre-existing map was preserved, a scheduled job was cancelled, an image was saved directly into the destination root and a deleted FAT file was recovered from it. Both methods retained the bytes and history after reopening the app. A separate hybrid ISO test saved the image but the deleted-name scan could not start on that layout. Ordinary browsing worked. Use signature search for content when the filesystem offers no supported deleted names. A saved image does not guarantee recoverable files.

## Release audit

The final package commit reached GitHub at 17:35:28 UTC. First job logs appeared seven seconds later. The runtime build took 4 min 39 s and the regression job took 5 min 18 s in parallel. Python ran 852 tests in 238.514 s, all passing. The state migration exercise took nine seconds. The offline build started seven seconds after the runtime job finished and took 3 min 43 s, including 42 installer tests and three additional checks. Packaging the verification slices took another 34 s alongside the installed journeys. The installed C and Combined job ran for 4 min 31 s, including four UEFI boots. It checked the installer digest above before starting. The userspace guest read across a live private bridge. The host app wrote to disposable directories.

The first D+ browser navigation on this revision returned a connection refusal after the backend had responded. These two endpoints are different. Only the [failed D+ job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53009537858/job/164141944234) was retried against the same artifact. It passed in 1 min 25 s, including transfer, independent image extraction after release and restart. The refusal did not recur and its cause remains unconfirmed. The full final workflow elapsed time including this retry was about 15 minutes. [Virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53009537941) and [integration](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53009537875) passed. The earlier candidates had a compatibility issue with legacy read replies and an incorrect guest memory allowance in a test. Both were corrected. A local browser capture also needed a fresh run after temporary storage pressure.

**Scope and deviations**

- The release keeps direct access, both standalone methods, both engines, data protection and the original controls. No extra production activation, size, CPU or RAM ceiling was added. The installer and local service use the existing access described above. The selected storage, permissions, availability of hardware and actual OS allocation still matter.
- Method selection stays in setup option 7. The running service does not hold the complete offline installer needed to switch. Settings can control standard USB access. Connection checks can probe a reader and reconnect. They do not force a guest restart.
- Installed tests used virtual USB devices and disposable storage. The browser and installer fault tests were separate. We did not perform a full TrueNAS administration session, move an interrupted physical disk between methods during a write, or run a sustained multi-terabyte workload. When storage identity changes, partials remain protected. Continuation after every possible remount was not demonstrated.
- The reduced run omitted the separate full archive reload and extended hardware checks. The ZIP was independently checked as described above. No change was made to the owner’s live NAS and there is no measured hardware speed guarantee.
