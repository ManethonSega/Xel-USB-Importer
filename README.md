# Xel USB Importer

Offline USB file import, disk imaging and data recovery manager for **TrueNAS Community Edition 25.10**. Designed to preserve original media, keep work inside the server and let the local browser supervise independently authorized jobs.

> **Development only: NO-GO for original media or production.** Run 20 passed the bounded disposable software and laboratory gate. Both physical access methods remain unqualified. Do not connect original data or activate physical acquisition.

**Current milestone:** Run 20, 21 December 2026 · Runtime version: `0.17.1` development candidate · [Exact evidence](docs/RUN_20.md#run-20-disposable-software-and-laboratory-closure) · [Repository integration record](docs/REPOSITORY_STATUS.md)

## Current capabilities and evidence

| Area | Verified development scope |
| --- | --- |
| USB discovery and file import | Run 18: scoped Option C authority, native TSK allocated-file import, full/selected trees, independent server manifests and safe interruption on disposable C/SMB lab sources. SMART may be unknown. |
| Disk imaging | Run 19: GNU ddrescue, exact full/selected images beyond 4 GiB, validated map coverage, retained partial output, durable checkpoints and bounded lifetime retries. |
| Jobs and resource controls | Independent source leases, shared queue and concurrency, tested CPU/RAM envelopes and measured guest block-device I/O cap; no global USB/SMB bandwidth claim. |
| Recovery | Run 20: actual sealed/chunk-verified multi-volume browse and extraction; bounded FAT, NTFS (ADS), exFAT deleted metadata; confined PhotoRec whole and FAT16 free-space and non-writing TestDisk FAT16 discovery on bounded saved images; selected verified output and explicit provenance. |
| Offline package | Bundled native tools, Python server and local assets, independent clean-runner load and offline retest. No runtime network downloads. |

Latest exact implementation: [`d02cef3`](https://github.com/ManethonSega/Xel-USB-Importer/commit/d02cef363b14b6aa04c634908b1ba74904db4bc6), **370 Python tests and 6/6 hosted jobs passed**, including independent offline reload. Qualified isolated development branch `feature/run20-recovery-active`; main remains the consolidated Run 19 baseline. No physical qualification or release.

- [Standalone build, regression and independent offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50798983244)
- [Virtual USB, ZFS/SMB and CIFS laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50798983245)
- [Actual desktop/mobile browser screenshots and logs](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50798983244/artifacts/17438502125)
- [Development runtime archive](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50798983244/artifacts/17436014066) (artifact availability may expire; not a production installer)

## TSK + repaired Unearth (experimental saved-image adoption)

The separate [integration branch](https://github.com/ManethonSega/Xel-USB-Importer/tree/feature/run20-unearth-integration-work) now pins [Unearth main, `eaf4ab7`](https://github.com/ManethonSega/Unearth/commit/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210), including the PR #16 qualified implementation and PR #17 documentation. The Sleuth Kit remains the primary filesystem and volume parser; Unearth adds narrowly scoped ext4 named candidates, not a replacement for TSK or PhotoRec.

- The fork includes V3 crash-resume, guarded Linux/Windows imaging, Windows carving checkpoint and Unicode fixes. Xel only invokes the confined saved-image undelete interface; Xel imaging stays on GNU ddrescue. The fork's [post-merge qualification](https://github.com/ManethonSega/Unearth/blob/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210/FORK_STATUS.md#verification-on-main) is distinct from Xel integration evidence.
- Build-time acquisition, locked Rust dependencies, license inventory, executable hash and exact revision checks are retained. The former revision is no longer accepted by the new runtime. Explicit experimental enablement and the existing saved-image, TSK geometry, read-only broker and verified export safeguards remain unchanged.
- The [exact independent/combined hosted qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257082) passed on Xel `0fa54cd`: 576 Rust tests (zero failed/ignored), 12 adapter tests, 11 kernel-journal cases, 10 correlation cases, four confined combined cases, full 1.074 GB NIST source and actual desktop/mobile UI. The 712-byte reference-backed `Botein.txt` matched SHA-256; source integrity, existing-output refusal, revoked grant and changed-image refusal passed. Strict metadata-only positive gate remains negative, overwrite protection passes. Standalone package and virtual qualification are separate checks.
- [Broader standalone regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257210/job/157688726800): all 382 Python tests passed, then the existing reviewed-imaging renewal check failed closed in the loopback CIFS lab (`Fresh exact independent retained image review required`). The previous package candidate ultimately passed its regression/build/reload on retry ([50993626484](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993626484)); the renewal code and harness are unchanged by this repin. New candidate package build still running; independent reload cannot proceed unless both prerequisites pass. [Virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257036): 3/3 jobs passed (actual guest virtual USB, ZFS/SMB, CIFS).
- Prior integration evidence: [workflow 50994225419](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50994225419) passed on the former pin, including a 1,073,742,336-byte NIST image and exact 712-byte `Botein.txt` with an independent path, length and SHA-256 reference. Default metadata-only recovery still fails that positive benchmark; unverified overwritten bytes are withheld by default. Previous results are not evidence of the new Xel pin.
- 4 TiB saved images are a design ceiling, not a tested scale guarantee. The 512 MiB selected-volume content-correlation scope and worker limits remain. Large cached exports require complete current-image revalidation; large cached preview remains refused. Physical and actual multi-TiB qualification remain open.

[Recovery guide](docs/RECOVERY.md#experimental-repaired-unearth-extension-run-20) · [Latest integration qualification](docs/REPAIRED_UNEARTH_INTEGRATION.md#latest-qualified-unearth-main-repin-22-december-2026). No original media, active/main promotion or production activation.

## Screenshots

Historical development build 0.15.0 gallery, using generated media only. See the latest Run 20 artifact above for current tested browser cases.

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

The Run 19 lab used isolated generated read-only sources. Actual managed raw USB disconnect/replug and whole-OS reboot during active raw acquisition are unqualified. A complete selected region is not a complete disk image; incomplete, replaced, uncommitted and uncertain-release input cannot become a verified recovery source. Neither C nor D+ is approved for original media. Run 20 is isolated; no production activation or main merge is implied.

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
