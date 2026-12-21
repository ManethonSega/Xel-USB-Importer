# Xel USB Importer

An offline web application in development for **TrueNAS Community Edition 25.10**, intended to import USB files, create disk images and recover deleted files. The current development package runs managed imaging on disposable demo media, bounded recovery on authorized saved images and private reviewed native import and ddrescue descriptor qualification. Arbitrary physical USB devices are not supported. The server owns the queue so browser closure does not stop jobs.

**Development build 0.17.1 candidate** · [Run 17 safety corrections](docs/RUN_17.md) · [Run 17A safety evidence](docs/evidence/run17a/README.md) · [Run 17B gate](docs/RUN_17B.md) · [Run 16 upstream consolidation](docs/RUN_16.md) · [44-item component map](docs/RUN_16_COMPONENTS.md) · [Current remaining runs 17–24](docs/REMAINING_RUNS.md) · [Open-source integration](docs/OPEN_SOURCE_INTEGRATION.md) · [Run execution protocol](docs/RUN_EXECUTION_PROTOCOL.md) · [Run 15 reviewed imaging](docs/RUN_15.md) · [Run 14 reviewed native import](docs/RUN_14.md) · [Run 13 static D+ helper](docs/RUN_13.md) · [Run 12 Option C authority](docs/RUN_12.md) · [Recovery guide and limits](docs/RECOVERY.md) · [Verified Run 15 build](docs/evidence/run15/README.md)

Choose a saved image in **Images & recovery**. Search for deleted names, browse existing files, or scan the image for seven file signatures. Review candidates by category, size, date or path, preview supported files, and recover a selection into a fresh authorized folder. The server saves signature-search progress. Keep original media disconnected. Both optional source authority candidates are restricted to disposable qualification; web physical acquisition and server acceptance remain blocked.

[Full specification](docs/Xel_USB_Importer_Functional_Specification.md) · [Five-run plan](docs/FIVE_RUNS.md) · [44 requirement checks](docs/REQUIREMENTS.md) · [Hardware acceptance](docs/ACCEPTANCE.md) · [Current independent open-ended audit](docs/POST_RUN_15_OPEN_ENDED_AUDIT.md) · [Historical Run 15 audit](docs/RUN_15_AUDIT.md) · [Run 15 checkpoint](docs/RUN_15.md) · [Remaining runs](docs/REMAINING_RUNS.md)

**Run 19 disposable software/laboratory gate: PASS, 21 December 2026.** [Exact evidence and remaining safety constraints](docs/RUN_19.md#run-19-disposable-lab-exit-and-remaining-safety-constraints). All six hosted jobs passed on `fc6d03e28fdf2bd3f903d221a7646baf35eef45e`; the isolated branch was advanced non-forced from policy-only `6244c61` to that exact implementation. Actual full/selected imaging, durable interrupted damage handling, concurrent acquisitions and measured guest I/O, and four ordinary reviewed C/SMB browser scenarios passed. Managed raw USB replug and an OS reboot during active raw acquisition remain unqualified within the existing loop-only scope. No original media, target hardware, production activation, main merge, timer, or Run 20.

**Run 18 Option C lab qualified.** [Exact verification and current limits](docs/RUN_18.md#run-18-disposable-lab-closure). The disposable browser workflow passed whole and selected imports, independent server verification and safe interruption. Physical Lenovo/TrueNAS tests remain a separate milestone.

**Previous 17D status: PASS (disposable-lab development gate).** [Exact final evidence and Run 18 handoff](docs/RUN_17D.md#final-decision-pass-shared-disposable-lab-gate-run-18-next).
All six hosted jobs passed, including previously failed storage labs,
virtual USB service, 256 hosted regression tests and independent offline
archive reload. Run 18 is next on Sega's instruction; no Run 17E. No
physical deployment or original media. Earlier status references below
are historical.

## Automated virtual laboratory (Run 17B)

[Laboratory architecture and test contract](docs/VIRTUAL_LAB.md) · [Automation workflow](.github/workflows/virtual-laboratory.yml) · [Lab evidence](docs/evidence/virtual-lab/README.md) · [Run 17B.1 laboratory stabilization](docs/RUN_17B1.md) · [Revised safety closure Run 17C](docs/RUN_17C.md). Separate GitHub-hosted QEMU/Debian USB, real CIFS application and file-backed ZFS/SMB quota jobs run on every push/PR and can run manually. Run 17B.1 passed all six exact GitHub jobs (three laboratory and three standalone); [evidence](docs/RUN_17B1.md#final-result-pass-infrastructure-qualification-only). Run 17C [partial qualification](docs/RUN_17C.md#interim-qualification-result-partial--no-go): guest crash/restart passed; CIFS and ZFS app failures require further qualification. [Run 17D corrective candidate and evidence](docs/RUN_17D.md), local focused safety tests passed, exact hosted qualification pending; Run 18 blocked. No physical USB/TrueNAS readiness implied.

## Active roadmap after Run 17A

**0.17.1 candidate, PARTIAL/BLOCKED, NO-GO for originals.** Run 17A corrects publication verification, settings audit and authority restart handling and the browser race. [Run 17A report](docs/RUN_17A.md#execution-report-0171) · [Exact evidence](docs/evidence/run17a/README.md) · [Remaining safety gates: Run 17B](docs/RUN_17B.md). Run 18 stays gated. Strict 4 S / 40 P / 0 M, target 0/12 per method. The [remaining runs](docs/REMAINING_RUNS.md) and [16 upstream projects](docs/OPEN_SOURCE_INTEGRATION.md) preserve full scope; every corrective phase must apply [Agent Skills and successor update protocol](docs/RUN_EXECUTION_PROTOCOL.md). Historical screenshots and evidence are retained.

## Historical completion roadmap: Runs 6 to 11

[Detailed master plan](tasks/plan.md) · [Living checklist](tasks/todo.md)

Historical fixture-scope baseline: the original audit found 29 gaps (24 partial, 5 missing). The Run 11 audit left 28 open (25 partial, 3 missing). Run 12 advanced F06 and F32 from missing to partial. Run 13 advances F33 from missing to partial, leaving **28 open (28 partial, 0 missing)**. Run 14 adds a private independently reviewed native import path and advances F03/F04/F08/F09/F10 without fully closing their acceptance. Run 15 adds private reviewed disposable ddrescue, durable interruption review, source quarantine and shared-queue qualification without closing the remaining physical integration gates. The [historical Runs 12 to 18 plan](tasks/plan.md#runs-12-to-18) must be reassessed against the [new audit and closure proposal](docs/POST_RUN_15_OPEN_ENDED_AUDIT.md).

| Run | Scope | Remaining-gap owners |
| :-- | :-- | --: |
| [6](docs/RUN_6.md) | C, physical USB discovery and read-only safety | 6 |
| [7](docs/RUN_7.md) | Real filesystems, full authorized import and interruption | 7 |
| [8](docs/RUN_8.md) | Native imaging, recovery and image library | 8 |
| [9](docs/RUN_9.md) | D+, parallel jobs and CPU/RAM control | 4 |
| [10](docs/RUN_10.md) | Complete offline install, setup, diagnostics and portability | 4 |
| [11](docs/RUN_11.md) | Final hardware qualification and decision on all 44 | All 44 rechecked |

Every run must test and package the standalone runtime, perform an open-ended audit, update actual screenshots and evidence, and revise the next run based on verified results before committing. Run 11 updates the [release/remediation handoff](docs/NEXT_ACTION.md). User-side testing starts only after the software candidate is complete; production use remains blocked until applicable physical safety and acceptance checks pass.


[Run 9 architecture](docs/RUN_9_ARCHITECTURE.md) · [Run 9 implementation checkpoint](docs/RUN_9.md) · [Run 8 native architecture](docs/RUN_8_ARCHITECTURE.md) · [Run 8 implementation checkpoint](docs/RUN_8.md) · [Run 7 architecture and threat model](docs/RUN_7_ARCHITECTURE.md) · [Run 7 implementation checkpoint](docs/RUN_7.md) · [Run 6 history](docs/RUN_6.md)

[Run 10 installation guide](docs/INSTALL_0_10.md) · [Run 10 checkpoint](docs/RUN_10.md) · [Run 11 gated handoff](docs/RUN_11.md)

[Run 11 terminal audit](docs/RUN_11_AUDIT.md) · [Test kit](docs/RUN_11_TEST_KIT.md) · [Proposed next engineering work](docs/NEXT_ACTION.md)

## Screenshots

The previous verified gallery contains 106 real browser captures of development build 0.15.0 (53 desktop and 53 mobile). The screens use disposable test data and simulated C and D+ authority status, not physical hardware. The private reviewed authority import and imaging labs have no operator-facing physical job page.

| Deleted file and text preview | Signature results in dark mode |
| --- | --- |
| [![Deleted file](docs/screenshots/run15/1280-48-deleted-preview.png)](docs/screenshots/run15/1280-48-deleted-preview.png) | [![Signature results](docs/screenshots/run15/1280-50-signature-grid.png)](docs/screenshots/run15/1280-50-signature-grid.png) |

[All 106 screenshots, desktop and mobile](docs/screenshots/run15/README.md) · [Hex viewer](docs/screenshots/run15/1280-49-disk-hex.png) · [Recovery report](docs/screenshots/run15/1280-51-reconstruction-report.png) · [Recovery guide](docs/RECOVERY.md)

| Hex and ASCII viewer | Completed recovery |
| --- | --- |
| [![Image hex viewer](docs/screenshots/run15/1280-49-disk-hex.png)](docs/screenshots/run15/1280-49-disk-hex.png) | [![Recovery report](docs/screenshots/run15/1280-51-reconstruction-report.png)](docs/screenshots/run15/1280-51-reconstruction-report.png) |

| Browse and compare folders | Review a disk image | Choose files to recover |
| --- | --- | --- |
| [![Split browser](docs/screenshots/run15/1280-41-split-browser.png)](docs/screenshots/run15/1280-41-split-browser.png) | [![Imaging review](docs/screenshots/run15/1280-13-image-preflight.png)](docs/screenshots/run15/1280-13-image-preflight.png) | [![Recovery results](docs/screenshots/run15/1280-44-recovery-file-types.png)](docs/screenshots/run15/1280-44-recovery-file-types.png) |

[Run 14 gallery](docs/screenshots/run14/README.md) · [Run 13 gallery](docs/screenshots/run13/README.md) · [Run 12 gallery](docs/screenshots/run12/README.md) · [Historical 0.11.1 gallery](docs/screenshots/recovery-0.11.1/README.md) · [Run 11 gallery](docs/screenshots/run11/README.md) · [Interface review](docs/INTERFACE_REVIEW.md) · [Run 10 gallery](docs/screenshots/run10/README.md). [Pre-Run 10 gallery](docs/screenshots/pre-run10/README.md). [Previous Run 9 gallery](docs/screenshots/run9/README.md). [Run 8 gallery](docs/screenshots/run8/README.md). [Run 7 gallery](docs/screenshots/run7/README.md). [Run 6 gallery](docs/screenshots/run6/README.md). [Historical 0.5.1 gallery](docs/screenshots/README.md).

| C authority status and blocked source | Manual approval on disposable fixture |
| --- | --- |
| [![Authority status](docs/screenshots/run15/1280-22-c-registry-blocked.png)](docs/screenshots/run15/1280-22-c-registry-blocked.png) | [![Approval intent](docs/screenshots/run15/1280-24-c-fixture-intent.png)](docs/screenshots/run15/1280-24-c-fixture-intent.png) |

| D+ manual activation remains blocked | Static helper diagnostic (simulated health) |
| --- | --- |
| [![Activation blocked](docs/screenshots/run15/1280-52-dplus-activation-blocked.png)](docs/screenshots/run15/1280-52-dplus-activation-blocked.png) | [![Helper diagnostic](docs/screenshots/run15/1280-53-dplus-helper-fixture.png)](docs/screenshots/run15/1280-53-dplus-helper-fixture.png) |

## Audit results

**Post-Run-15 independent audit: NO-GO.** [New all-44 assessment, findings, and closure proposal](docs/POST_RUN_15_OPEN_ENDED_AUDIT.md) reopens twelve formerly green requirements. The earlier 16/28/0 counts are historical fixture-scope results, not current software readiness. Confirmed synthetic failure injections exposed false verified completion and output-location integrity defects. Do not use originals or trust current completion reports for irreplaceable data. The audit itself made no runtime changes. Run 16 enforces packaged executable identity and adds independent DFTT recovery tests, but these critical publication/authority defects remain.

| Current strict software assessment (44 requirements) | Count |
| :-- | --: |
| Implemented within tested software scope | 4 |
| Partially implemented or unresolved software defect | 40 |
| Central implementation missing | 0 |
| Target H checks performed | 0 of 12 per method |

[Historical Run 15 CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50510241304) passed all three jobs (181 tests); [new audit evidence](docs/evidence/post-run15-audit/README.md) explains why green tests are insufficient. Preserve the original specification and both access methods. [Run 16 evidence](docs/evidence/run16/README.md) records independent upstream recovery with 11 exact and 3 incorrect known fragmented FAT cases, and updated [closure plan](docs/REMAINING_RUNS.md). No new F is fully closed.

[Successful 0.5.1 CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50350476002): 74 regression tests, actual desktop/mobile browser smoke, offline bundled-tool build and independent clean-load/retest all passed. These checks do **not** qualify live USB or physical source protection.

**Run 6 evidence:** [Final CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50372677781) passed all three jobs: 85 regression tests, actual disposable Linux loop read-only check, browser workflows, offline build and independent clean archive reload. [Evidence, exact bundle manifest and results](docs/evidence/run6/README.md). All 29 remaining F gaps remain open; six advanced, none fully closed. [Revised Run 7](docs/RUN_7.md).

**Run 7 evidence:** [Final CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50378737895) passed all three jobs: 94 regression tests, populated real multi-format filesystem corpus, actual RO loop supervision and independent source/destination denial, real isolated CIFS copy and ACL/grant denial, offline build/reload. [Exact artifacts and test logs](docs/evidence/run7/README.md). F08 advances missing to partial; all 29 gaps remain open. No physical acquisition and no arbitrary saved-image parser exposed to operators. [Revised Run 8](docs/RUN_8.md).

**Run 8 evidence:** [Final CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50386846196), [exact evidence and verified development archive](docs/evidence/run8/README.md). 105 regression tests, actual managed ddrescue stop/resume and byte comparison, bounded native saved-image extraction and deleted FAT recovery, queued catalog checks, 4Kn geometry, isolated CIFS and offline packaging. F14 advances M to P, F17 P to S in tested software scope only. **28 outstanding gaps.** [Revised Run 9](docs/RUN_9.md). No physical USB or arbitrary large-image recovery qualification.

**Run 9 evidence:** [Final CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50394760163), [exact evidence and verified development archive](docs/evidence/run9/README.md). 112 tests, 57 actual browser captures (36 desktop, 21 mobile), all three CI jobs passed. Real 128 MiB + 4 KiB catalog-verified FAT image, native concurrent imaging/extraction, queued same-image verification, independent revocation, actual 2 CPU / 4 GiB and 1 CPU / 2 GiB ceilings. **28 outstanding gaps remain.** [Revised Run 10](docs/RUN_10.md). D+ remains unavailable; no physical access, generic carving or qualified TrueNAS installer.

[Pre-Run 10 test results](docs/evidence/pre-run10/README.md) cover the updated browser workflows and a clean offline reload of the development package. This is historical 0.9.0 evidence.

## Development plan

Each run has one deliverable and a set of checks. Each requirement has one primary run, even when later runs test it again. The counts below show planned coverage.

| Run | Deliverable | Requirements | State |
| :-- | :-- | --: | :-- |
| [1. Foundation](docs/FIVE_RUNS.md#run-1) | Offline app, operator access, approved storage, USB isolation and both access prototypes | 9 | Foundation delivered, qualification open |
| [2. File imports](docs/FIVE_RUNS.md#run-2) | Detect drives, preserve folders, verify copies and resume safely | 13 | Synthetic implementation delivered, qualification open |
| [3. Imaging and recovery](docs/FIVE_RUNS.md#run-3) | Capture disk images, browse them and recover files without changing the source | 9 | Synthetic imaging and recovery delivered, native tools and hardware unqualified |
| [4. Operations](docs/FIVE_RUNS.md#run-4) | Finish the dashboard, simultaneous jobs, CPU and RAM controls, scheduling and reports | 9 | Fixture implementation delivered; production qualification open |
| [5. Release candidate](docs/FIVE_RUNS.md#run-5) | Validate integration, package offline, test upgrades and prepare the operator handoff | 4 plus all 44 reviewed | Development implementation; production release blocked |

**Run 5 decision:** [Development bundle only](docs/RUN_5.md). See the [historical post-Run-5 audit](docs/OPEN_ENDED_AUDIT.md) and [historical Run 5 audit](docs/RELEASE_AUDIT.md). Read the [Run 4 checkpoint](docs/RUN_4.md), [Run 3 checkpoint](docs/RUN_3.md), [Run 2 checkpoint](docs/RUN_2.md), [Run 1 checkpoint](docs/RUN_1.md) and [developer deployment foundations](deployment/README.md). Xel's first physical test session must wait for an implemented, qualified candidate. The existing bundle is a development package for disposable media and bounded saved-image workflows, not physical-source testing.

**Standalone release requirement:** the final offline install must bundle the runtime, all application code, web assets, recovery engines and their dependencies. The [standalone build recipe](deployment/standalone/README.md) produces a development bundle, not a hardware-qualified distributable. Xel will not need to install recovery commands individually. The [continuous packaging and test workflow](.github/workflows/standalone.yml) now checks each change with the real bundled tools, browser regression, offline runtime smoke and clean-runner archive reload when a suitable GitHub Actions runner is available. The [packaging checkpoint](docs/PACKAGING_CHECKPOINT.md) records local evidence and blockers.

## Target functions (not yet a live importer)

| Task | Result on the server |
| :-- | :-- |
| Import files | A browsable copy of the accessible directory tree, including hidden files and empty folders. Unsupported paths, metadata and read failures appear in the report. |
| Create a disk image | A raw image of the whole addressable drive, a progress map, a coverage report and a checksum. The image can contain deleted personal data. |
| Recover deleted files | Recovered files in a separate folder. Original names and folders depend on surviving filesystem information. Recovery is never guaranteed. |
| Manage jobs | A shared queue with per-drive progress, interruption handling and adjustable total CPU, RAM and job limits. |

The initial migration is approximately **12 TB of files**. A full image can require the entire capacity of its source drive. Extracting files takes additional space. The importer must check capacity for all active jobs before starting.

## Where it runs

- **Server** · Lenovo System x3650 M5 (8871), dual Xeon E5-2640 v4 processors, 64 GB ECC RAM.
- **Storage** · 256 GB boot SSD, planned 512 GB application SSD and eleven 4 TB HDDs in one RAIDZ2 pool. Only approved folders receive output. Individual pool disks are never import targets.
- **Software** · Python, FastAPI, local web assets, SQLite, GNU ddrescue, The Sleuth Kit, TestDisk and PhotoRec. Installation media must include runtime dependencies.
- **Access** · One local operator initially. A restricted SMB account writes to approved destinations. The web interface never needs the TrueNAS administrator password.

```mermaid
flowchart TD
    A["USB storage"] --> B{"Active access method"}
    B --> C["C · Dedicated controller in a Linux VM"]
    B --> D["D+ · Restricted USB service"]
    C --> E["Importer and job queue"]
    D --> E
    F["Local browser"] --> E
    E --> G["Authorized RAIDZ2 folders"]
```

**Option C** is the primary target, subject to controller isolation and restart tests. **D+** remains a separate development target. It stays disabled wherever safe access to newly connected drives cannot be demonstrated. Only one method can own the ports. Moving between methods is a planned maintenance operation.

## Which document governs the work?

The [original Revision 1.1](docs/Xel_USB_Importer_Functional_Specification.md) preserves the complete project description, F01 through F44, hardware notes, seven test phases and technical references. The [planning decisions](docs/FIVE_RUNS.md#decisions) explain the proposed changes since that revision, including the move from D+ first to C first. The [requirements register](docs/REQUIREMENTS.md) tracks the work still owed for each item.

## Data handling

Keep images, recovered data, USB identifiers, real file lists, reports, passwords, private keys and server-specific configuration outside Git. Use synthetic fixtures in the repository. Preserve original drives and an independent backup. RAIDZ2 and snapshots alone cannot protect against loss of the server.


**Run 10 evidence:** [All three CI jobs passed](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50409630264), [exact evidence and verified development archive](docs/evidence/run10/README.md). 120 regression tests, 92 browser screenshots, true clean reload and offline Compose install with TLS, account, kernel limits, tool fingerprints, restart and uninstall retention. Registered-image/map copy validation and stopped restore tests passed. 16 S / 25 P / 3 M still; physical acquisition and general carving remain blocked. Not a complete TrueNAS VM appliance. [Next Run 11 remains gated](docs/RUN_11.md).


**Run 11 checkpoint:** actual completed tree reconciliation, acceptance corpus and idle source-worker reaping improvements; target NO-GO remains. [All 44 and H01–H12 audit](docs/RUN_11_AUDIT.md). [All three CI jobs passed](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50454592804); [126 tests, 94 captures, exact offline package and independent reload evidence](docs/evidence/run11/README.md). All twelve real hardware gates remain blocked.

**Run 12 checkpoint:** [All three software CI jobs passed](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499435481); [144 tests, 102 captures, real disposable-loop kernel/broker evidence and verified development archive](docs/evidence/run12/README.md). F06/F32 advance missing to partial, 16 S / 27 P / 1 M. Actual USB/TrueNAS qualification and native jobs remain blocked. [Run 13 handoff](docs/NEXT_ACTION.md#run-12-delivery-and-run-13).

**Run 13 checkpoint:** [Exact CI and artifacts](docs/evidence/run13/README.md), [all-44 audit](docs/RUN_13_AUDIT.md). 157 regression tests, 106 actual browser captures and actual restricted static OCI loop mapping with unchanged backing hash. F33 M→P, **16 S / 28 P / 0 M**, 28 open. A static sidecar is not automatic hotplug, and acquisition is still blocked. No user or original-media testing. [Revised Run 14](docs/NEXT_ACTION.md#run-14-authorized-native-file-import-f03-f04-f08-f09-f10).

**Run 14 checkpoint:** [Exact CI and artifacts](docs/evidence/run14/README.md), [all-44 audit](docs/RUN_14_AUDIT.md). 169 regression tests, 106 actual browser captures, actual disposable C loop through peer-checked authority native parser to a real isolated CIFS destination; C/D+ reviewed generated transport tests with native multi-volume copy, permission and capacity interruption. **16 S / 28 P / 0 M**, 28 open. TrueNAS ACL, physical acquisition, live job integration and automatic D+ hotplug remain blocked. [Run 15 handoff](docs/NEXT_ACTION.md#run-15-physical-source-imaging-retry-concurrency-and-release-f14-f15-f22-f24-f25-f26-f29).

**Run 15 checkpoint:** [Exact CI and artifacts](docs/evidence/run15/README.md), [all-44 audit](docs/RUN_15_AUDIT.md). 181 regression tests, 106 actual browser captures, two actual reviewed disposable loop images verified against independent CIFS server bytes, shared queue and same-device serialization, controlled resume and simulated bad sector, durable uncertain-release quarantine. **16 S / 28 P / 0 M**, 28 open. TrueNAS ACL, physical acquisition, new-attachment resume, actual D+ imaging and production integration remain blocked. [Run 16 handoff](docs/NEXT_ACTION.md#run-16-saved-image-recovery-and-image-first-chaining-f18-f19-f20-f21-f40).
