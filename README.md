# Xel USB Importer

An offline web application planned for **TrueNAS Community Edition 25.10**. Plug in a USB drive, choose a folder on the server, and start a verified file import, a full disk image or a recovery job. The server does the work, so closing the browser should leave the transfer running.

> **Project status · Run 5 development checkpoint (0.5.0)**
> The repository contains the specification, five-run plan, and a synthetic file-import, whole-disk imaging, image-library and recovery application with a concurrent queue, scheduling, reports, resource settings, private metadata backup/restore, diagnostics and manual activation request. No installer or physical USB access is qualified. Keep original media disconnected during development.

[Full specification](docs/Xel_USB_Importer_Functional_Specification.md) · [Five-run plan](docs/FIVE_RUNS.md) · [44 requirement checks](docs/REQUIREMENTS.md) · [Hardware acceptance](docs/ACCEPTANCE.md)

## Development plan

Each run has one deliverable and a set of checks. Each requirement has one primary run, even when later runs test it again. The counts below show planned coverage.

| Run | Deliverable | Requirements | State |
| :-- | :-- | --: | :-- |
| [1. Foundation](docs/FIVE_RUNS.md#run-1) | Offline app, operator access, approved storage, USB isolation and both access prototypes | 9 | Foundation delivered, qualification open |
| [2. File imports](docs/FIVE_RUNS.md#run-2) | Detect drives, preserve folders, verify copies and resume safely | 13 | Synthetic implementation delivered, qualification open |
| [3. Imaging and recovery](docs/FIVE_RUNS.md#run-3) | Capture disk images, browse them and recover files without changing the source | 9 | Synthetic imaging and recovery delivered, native tools and hardware unqualified |
| [4. Operations](docs/FIVE_RUNS.md#run-4) | Finish the dashboard, simultaneous jobs, CPU and RAM controls, scheduling and reports | 9 | Fixture implementation delivered; production qualification open |
| [5. Release candidate](docs/FIVE_RUNS.md#run-5) | Validate integration, package offline, test upgrades and prepare the operator handoff | 4 plus all 44 reviewed | Development implementation; production release blocked |

**Run 5 decision:** [Development bundle only](docs/RUN_5.md). See the [44-item release audit](docs/RELEASE_AUDIT.md). Read the [Run 4 checkpoint](docs/RUN_4.md), [Run 3 checkpoint](docs/RUN_3.md), [Run 2 checkpoint](docs/RUN_2.md), [Run 1 checkpoint](docs/RUN_1.md) and [developer deployment foundations](deployment/README.md). Xel's first test session comes after Run 5, once a complete candidate passes the development checks. Only expendable devices and synthetic files belong in that session.

**Standalone release requirement:** the final offline install must bundle the runtime, all application code, web assets, recovery engines and their dependencies. The [standalone build recipe](deployment/standalone/README.md) produces a development bundle, not a hardware-qualified distributable. Xel will not need to install recovery commands individually. The [continuous packaging and test workflow](.github/workflows/standalone.yml) now checks each change with the real bundled tools, browser regression, offline runtime smoke and clean-runner archive reload when a suitable GitHub Actions runner is available. The [packaging checkpoint](docs/PACKAGING_CHECKPOINT.md) records local evidence and blockers.

## What Xel will be able to do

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
