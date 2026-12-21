# Xel USB Importer

Offline USB file import, disk imaging and data recovery manager for **TrueNAS Community Edition 25.10**. Designed to preserve original media, keep work inside the server and let the local browser supervise independently authorized jobs.

> **Development only: NO-GO for original media or production.** Run 19 passed the disposable software and laboratory gate. Both physical access methods remain unqualified. Do not connect original data or activate physical acquisition.

**Current milestone:** Run 19, 21 December 2026 · Runtime version: `0.17.1` development candidate · [Exact evidence](docs/RUN_19.md#run-19-disposable-lab-exit-and-remaining-safety-constraints) · [Repository integration record](docs/REPOSITORY_STATUS.md)

## Current capabilities and evidence

| Area | Verified development scope |
| --- | --- |
| USB discovery and file import | Run 18: scoped Option C authority, native TSK allocated-file import, full/selected trees, independent server manifests and safe interruption on disposable C/SMB lab sources. SMART may be unknown. |
| Disk imaging | Run 19: GNU ddrescue, exact full/selected images beyond 4 GiB, validated map coverage, retained partial output, durable checkpoints and bounded lifetime retries. |
| Jobs and resource controls | Independent source leases, shared queue and concurrency, tested CPU/RAM envelopes and measured guest block-device I/O cap; no global USB/SMB bandwidth claim. |
| Recovery | Existing bounded saved-image browse, deleted FAT metadata and signature recovery, previews and separately authorized output. Further real independent corpus and coverage/identity chain qualification remain Run 20 work. |
| Offline package | Bundled native tools, Python server and local assets, independent clean-runner load and offline retest. No runtime network downloads. |

Latest exact implementation: [`fc6d03e`](https://github.com/ManethonSega/Xel-USB-Importer/commit/fc6d03e28fdf2bd3f903d221a7646baf35eef45e), **346 Python tests and 6/6 hosted jobs passed** on the disposable candidate. Main incorporates the identical runtime, tests, packaging and workflows, with documentation cleanup and all branch histories preserved. This evidence qualifies that exact implementation, not target hardware or a production release.

- [Standalone build, regression and independent offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50765981057)
- [Virtual USB, ZFS/SMB and CIFS laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50765981008)
- [Run 19 actual browser screenshots and logs](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50765981057/artifacts/17423806473)
- [Development runtime archive](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50765981057/artifacts/17422612241) (artifact availability may expire; not a production installer)

## Screenshots

Historical development build 0.15.0 gallery, using generated media only. See the latest Run 19 artifact above for current tested browser cases.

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
| 20 | Core recovery and validated saved-image chain; not started |
| 21 | Recovery explorer, advanced formats, previews and operator workflow |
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

The Run 19 lab used isolated generated read-only sources. Actual managed raw USB disconnect/replug and whole-OS reboot during active raw acquisition are unqualified. A complete selected region is not a complete disk image; incomplete, replaced, uncommitted and uncertain-release input cannot become a verified recovery source. Neither C nor D+ is approved for original media. No production activation is implied by consolidation to main.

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
