# Xel USB Importer

Offline USB file import, disk imaging and data recovery manager for **TrueNAS Community Edition 25.10**. Designed to preserve original media, keep work inside the server and let the local browser supervise independently authorized jobs.

> **Development only: NO-GO for original media or production.** Run 20 passed the bounded disposable software and laboratory gate. Both physical access methods remain unqualified. Do not connect original data or activate physical acquisition.

**Run 20 · 22 December 2026 · Development build 0.17.1**

The [integration record](docs/RUN_20_ACCEPTANCE.md) covers the Pause/Resume correction, The Sleuth Kit (TSK), the repaired Unearth fork and the offline package. Use `main` for the consolidated development version.

**Pausing a disk image** stops new reads. Xel waits for the imaging process to stop and the source to be released. Resume requires fresh permission and an independent check of the saved image and its progress map. If release cannot be confirmed, keep the partial files and investigate the source status. Repeated clicks cannot clear quarantine.

## Current capabilities and evidence

| Area | Verified development scope |
| --- | --- |
| USB discovery and file import | Run 18: scoped Option C authority, native TSK allocated-file import, full/selected trees, independent server manifests and safe interruption on disposable C/SMB lab sources. SMART may be unknown. |
| Disk imaging | Run 19: GNU ddrescue, exact full/selected images beyond 4 GiB, validated map coverage, retained partial output, durable checkpoints and bounded lifetime retries. |
| Jobs and resource controls | Independent source leases, shared queue and concurrency, tested CPU/RAM envelopes and measured guest block-device I/O cap; no global USB/SMB bandwidth claim. |
| Recovery | Run 20: actual sealed/chunk-verified multi-volume browse and extraction; bounded FAT, NTFS (ADS), exFAT deleted metadata; confined PhotoRec whole and FAT16 free-space and non-writing TestDisk FAT16 discovery on bounded saved images; selected verified output and explicit provenance. |
| Offline package | Bundled native tools, Python server and local assets, independent clean-runner load and offline retest. No runtime network downloads. |

### Verification

**7/7 hosted jobs passed**, including 384 Python tests and 576 Rust tests. The [correction `c9fc252`](https://github.com/ManethonSega/Xel-USB-Importer/commit/c9fc2520f6d950cad3997efdfcb6e7009aa80e0b) is covered by the [standalone regression, build and offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445446), [virtual USB, ZFS and CIFS lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445467) and [independent and combined recovery checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445481). See the [earlier Run 20 baseline](docs/RUN_20.md#run-20-disposable-software-and-laboratory-closure) for previous results.

## TSK + repaired Unearth (experimental saved-image adoption)

The offline package pins [Unearth main, `eaf4ab7`](https://github.com/ManethonSega/Unearth/commit/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210), including the PR #16 qualified implementation and PR #17 documentation. The Sleuth Kit remains the primary filesystem and volume parser; Unearth adds narrowly scoped ext4 named candidates, not a replacement for TSK or PhotoRec.

- The fork includes V3 crash-resume, guarded Linux/Windows imaging, Windows carving checkpoint and Unicode fixes. Xel only invokes the confined saved-image undelete interface; Xel imaging stays on GNU ddrescue. The fork's [post-merge qualification](https://github.com/ManethonSega/Unearth/blob/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210/FORK_STATUS.md#verification-on-main) is distinct from Xel integration evidence.
- Build-time acquisition, locked Rust dependencies, license inventory, executable hash and exact revision checks are retained. The former revision is no longer accepted by the new runtime. Explicit experimental enablement and the existing saved-image, TSK geometry, read-only broker and verified export safeguards remain unchanged.
- Use TSK to browse allocated files. For an eligible ext4 saved image, the optional Unearth search lists named candidates. Metadata alone yields a report. An independently supplied path, byte count and SHA-256 can verify a match. Inspection may expose overwritten bytes and labels them unverified.
- The 712-byte NIST `Botein.txt` matched the independent reference. Metadata alone still cannot recover it reliably. [How to run the search](docs/RECOVERY.md#experimental-repaired-unearth-extension-run-20).
- 4 TiB saved images are a design ceiling, not a tested scale guarantee. The 512 MiB selected-volume content-correlation scope and worker limits remain. Large cached exports require complete current-image revalidation; large cached preview remains refused. Physical and actual multi-TiB qualification remain open.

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
| 20 | [Bounded core recovery and validated saved-image chain laboratory exit](docs/RUN_20.md#run-20-disposable-software-and-laboratory-closure) |
| 21 | Recovery explorer, advanced formats, previews and operator workflow; not started |
| 22 | Independent D+ hotplug and parity |
| 23 | Standalone installation, dependency qualification and migration |
| 24 | Physical Lenovo/TrueNAS qualification |

[Complete roadmap and gates](docs/REMAINING_RUNS.md) · [Current handoff](docs/NEXT_ACTION.md) · [Living checklist](tasks/todo.md) · [Verification policy](docs/RUN_EXECUTION_PROTOCOL.md)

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

Keep actual media, personal files, generated recovery output, real USB identifiers, credentials, private keys and server-specific configuration outside Git. Use only disposable generated fixtures until the applicable safety gates pass. Run 20 requires separate authorization.
