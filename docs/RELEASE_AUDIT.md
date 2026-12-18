# Run 5 release audit

**Current status:** [Post-Run-5 open-ended audit (0.5.1)](OPEN_ENDED_AUDIT.md). Historical results below remain revision-specific.

Every requirement remains open for production acceptance. The register links the concrete pass conditions and earlier tests. The table records the current scope of software evidence, not 44 passes. [Run 5](RUN_5.md) · [Requirements](REQUIREMENTS.md) · [Lenovo acceptance](ACCEPTANCE.md).

| ID | Function | Priority | Hardware test | Evidence / limitation |
| :-- | :-- | :-- | :-- | :-- |
| F01 | Offline interface | MUST | [H10](ACCEPTANCE.md#h10) | In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| F02 | Setup wizard | MUST | [H01](ACCEPTANCE.md#h01) | In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| F03 | Authorization | MUST | [H03](ACCEPTANCE.md#h03) | In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| F04 | Actual destination tree | MUST | [H03](ACCEPTANCE.md#h03) | In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| F05 | Device discovery | MUST | [H02](ACCEPTANCE.md#h02) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F06 | Protect originals | MUST | [H02](ACCEPTANCE.md#h02) | Blocked physical qualification ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F07 | Prevent wrong-disk access | MUST | [H01](ACCEPTANCE.md#h01) | In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| F08 | Filesystems and partitions | MUST | [H04](ACCEPTANCE.md#h04) | Blocked physical qualification ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F09 | Preflight | MUST | [H08](ACCEPTANCE.md#h08) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F10 | Complete file import | MUST | [H04](ACCEPTANCE.md#h04) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F11 | Deep directory trees | MUST | [H04](ACCEPTANCE.md#h04) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F12 | Safe output | MUST | [H04](ACCEPTANCE.md#h04) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F13 | Integrity | MUST | [H04](ACCEPTANCE.md#h04) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F14 | Disk imaging | MUST | [H05](ACCEPTANCE.md#h05) | Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| F15 | Damaged drives | MUST | [H05](ACCEPTANCE.md#h05) | Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| F16 | Image integrity | MUST | [H05](ACCEPTANCE.md#h05) | In progress (fixture checks) ([Run 3 evidence](RUN_3.md#requirement-results)) |
| F17 | Image library | SHOULD | [H09](ACCEPTANCE.md#h09) | In progress (fixture checks) ([Run 3 evidence](RUN_3.md#requirement-results)) |
| F18 | Browse and extract | MUST | [H09](ACCEPTANCE.md#h09) | Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| F19 | Deleted-file recovery | SHOULD | [H09](ACCEPTANCE.md#h09) | Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| F20 | Metadata recovery | SHOULD | [H09](ACCEPTANCE.md#h09) | Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| F21 | Deep recovery | SHOULD | [H09](ACCEPTANCE.md#h09) | Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| F22 | Parallel work | MUST | [H06](ACCEPTANCE.md#h06) | Fixture concurrency tested; physical-source integration open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| F23 | Job controls | MUST | [H06](ACCEPTANCE.md#h06) | Fixture controls tested; native checkpoint integration open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| F24 | Progress | MUST | [H06](ACCEPTANCE.md#h06) | Fixture progress and UI implemented; real throughput/ETA qualification open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| F25 | Interruption | MUST | [H06](ACCEPTANCE.md#h06) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F26 | Safe removal | MUST | [H02](ACCEPTANCE.md#h02) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F27 | Reports and history | MUST | [H10](ACCEPTANCE.md#h10) | Fixture report/export tested; production and upgrade acceptance open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| F28 | Alerts | MUST | [H08](ACCEPTANCE.md#h08) | Fixture alerts implemented and interruption/space tested; hardware alerts open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| F29 | Resource settings | MUST | [H07](ACCEPTANCE.md#h07) | Requested/effective controls and managed copy pacer tested; target C/D+ limits open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| F30 | Data retention | MUST | [H11](ACCEPTANCE.md#h11) | Retention and restore exercised with fixtures; actual ZFS/SMB protection open ([Run 5](RUN_5.md)) |
| F31 | Installation and switching | SHOULD | [H12](ACCEPTANCE.md#h12) | Local stopped migration and lock exercised; physical install/switch blocked ([Run 5](RUN_5.md)) |
| F32 | Option C | MUST | [H01](ACCEPTANCE.md#h01) | Blocked physical qualification ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| F33 | Option D+ | SHOULD | [H01](ACCEPTANCE.md#h01) | Blocked physical qualification ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| F34 | Device registry | SHOULD | [H02](ACCEPTANCE.md#h02) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F35 | Approval and revocation | MUST | [H02](ACCEPTANCE.md#h02) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F36 | Separate permissions | MUST | [H03](ACCEPTANCE.md#h03) | In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| F37 | Selective imports | SHOULD | [H04](ACCEPTANCE.md#h04) | In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| F38 | Duplicate awareness | MAY | [H04](ACCEPTANCE.md#h04) | Fixture exact-hash duplicate warning tested; full archive scale open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| F39 | Scheduling | MAY | [H08](ACCEPTANCE.md#h08) | Fixture schedule, changed source, revoked approval and restart tested; hardware open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| F40 | Chained jobs | SHOULD | [H09](ACCEPTANCE.md#h09) | In progress (fixture checks) ([Run 3 evidence](RUN_3.md#requirement-results)) |
| F41 | Resource profiles | MAY | [H07](ACCEPTANCE.md#h07) | Profiles validated against ceilings; target installation qualification open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| F42 | Diagnostics | MUST | [H10](ACCEPTANCE.md#h10) | Redacted diagnostics and activation preference implemented; target integration open ([Run 5](RUN_5.md)) |
| F43 | Safe degradation | MUST | [H01](ACCEPTANCE.md#h01) | In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| F44 | Upgrade and portability | MUST | [H11](ACCEPTANCE.md#h11) | Metadata backup, clean restore and schema rollback exercised; cross-host archive portability open ([Run 5](RUN_5.md)) |

## Seven test phases

| Phase | Current software evidence | Release gap |
| :-- | :-- | :-- |
| 1 USB and permissions | Synthetic discovery, permission checks, no live sources, activation request | Physical C/D+ and hotplug never qualified (H01-H03) |
| 2 Import and verification | Fixture tree, collision, hash and no-overwrite tests | Arbitrary filesystems, actual SMB and large archive (H04) |
| 3 Imaging and concurrency | Fixture coverage, maps, queue and independent workers; native disposable probe in CI | Physical imaging, bad sectors and disconnection (H05-H06) |
| 4 Resource controls | Aggregate container ceilings measured in package CI, profile validation | Actual VM and TrueNAS ceilings, native workers (H07) |
| 5 Storage failure/restart | Fault injection, queued state, backup/restore and local switch | Real storage loss, quota and upgrade (H08/H11-H12) |
| 6 Image recovery | Known saved fixtures and bundled TSK/PhotoRec worker gate | Arbitrary image formats and production parser isolation (H09) |
| 7 Offline release | Offline image workflow, trusted local HTTPS and clean reload gate | Qualified installer, operator acceptance and cross-host rollback (H10-H12) |

**Decision:** no live importer release. A manual activation request never bypasses qualification.
