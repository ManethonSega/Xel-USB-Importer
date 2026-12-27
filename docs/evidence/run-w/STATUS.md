# Run W and L | Development evidence

**Run in progress.** Branch feature/option-w-native-windows keeps C and D+ unchanged. Option L is included in the same parent run. No physical or production acceptance. The selected desktop runtime is Python/Tk with pinned TSK Python wheels for both platforms. This replaces the earlier optional Avalonia suggestion. It is an initial shared saved-image implementation, not a fully ported Run 23 service.

| Task | Result today |
| --- | --- |
| W01 Shared architecture and requirements | Shared source, separate packages and both target matrices. Original 44 requirements retained. |
| W02 Device protection | **Open on W and L.** No physical source access. Windows post-mount protection service and Linux pre-mount authority must be implemented and qualified. |
| W03 Desktop and installation | Native window implemented. Offline script installers and x64 bundling added. Signed installer, full setup wizard, private network authentication and device services open. |
| W04 Browse and copy | Actual TSK regular-image traversal, paged index, full and selected verified copies, separate per-job output. Windows and Linux platform qualification pending. Real NAS access, device registry, complete metadata and destination confinement remain open. |
| W05 Jobs and continuation | SQLite jobs, two-worker coordinator, delayed starts, pause/cancel and durable publication intent. Recovery from interrupted publication tested locally. Reboot startup, actual device reconnect, complete rate and resource profiles, safe removal and notifications open. |
| W06 Imaging and recovery | Actual saved FAT image browsing, raw-file duplication, deleted metadata and contiguous signature candidates. No physical acquisition, damaged sector maps, direct USB recovery or full format parity. |
| W07 Handover and packaging | Hash-pinned dependencies, separate bundle creation, non-overwriting user installers and package checksum. Full inventory/advisory assessment, upgrades, stopped backup and restore, shared state migration and signing open. |
| W08 Simplified software evidence | Six grouped saved-image test cases passed in local Linux Python 3.12. GitHub matrix and independent reinstall to be checked. These are subsets of the six release journeys. |
| W09 Hardware qualification | **Unperformed on both W and L.** No actual USB devices or original NAS are connected to the development environment. |

## Local results

The deterministic FAT image is parsed by the actual TSK binding. Independent expected text, PDF/PNG candidate bytes and entire raw-file copy are compared. Both saved images remain unchanged. Two worker calls overlap, one interruption after publication retains its exact output and resumes without replacement. Existing outputs and replaced destination folders are refused. The paged SQLite index searches past 100,000 generated rows. That test does not demonstrate a million-entry native-media walk. Scheduled, cancelled and restored state checks pass on the local fixtures.

No test uses real storage hardware or runs a privileged device command. The new reader is unprivileged but does not yet have the existing Linux native worker's confinement. It is suitable only for controlled disposable image testing. A successful digest of a candidate does not prove that the original deleted file survived. A successful copy of a saved raw file does not establish physical sector coverage. The complete [requirements](../../RUN_W.md#coverage-of-all-44-requirements) and [six release journeys](../../RUN_W.md#simplified-acceptance-plan) remain authoritative.

## Implementation and verification approach

Use the repository's existing raw FAT fixture as independent software evidence and adapt its contiguous signature scanner. The desktop source is in xel_desktop, and the original xel_importer runtime and original deployment configurations are unchanged. The new grouped tests and separate package workflow provide new evidence without rerunning every small case during development. Follow the single parent review and complete release qualification once the device services and remaining acceptance conditions are ready. Keep the prior SHA and evidence independent of any later corrected candidate.

The first GitHub desktop workflow [52181051232](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52181051232) was rejected before jobs started because the YAML plain scalar contained an unquoted colon in the pip wheel option. Changed that command to a YAML block scalar and validated parsing. The local rebuilt Linux archive passed checksum verification, a fresh user installation and the package's actual saved-image workflow self-test.

The corrected matrix [52181161677](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52181161677) passed its Linux build and grouped tests. Windows failed five grouped tests at the comparison of path-stat and open-handle file identity. The Windows adapter now uses GetFileInformationByHandleEx with FILE_ID_INFO and FILE_BASIC_INFO on open handles, rejects reparse points, and opens source images with read sharing only. This avoids comparing different Windows stat representations and denies concurrent writers/deletes for the lifetime of the read handle. All six local Linux grouped tests pass after the change. The Windows matrix must establish the corrected behavior.

## First paired build and fresh installation

[Workflow 52181379101](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52181379101) passed both build jobs and both independent reinstall jobs on Windows Server 2025 x64 and Ubuntu 24.04 x64. Both fresh runners verified the archive digest, installed it into a new directory, completed the actual saved-image workflow and opened the native desktop window. This qualifies the development candidate on those runner configurations, including the Windows native handle correction, with physical device operations disabled.

The next candidate adds stopped-state metadata backup and restore with paused restored jobs, read-only USB metadata discovery, and the actual filesystem/scale workflow. Its backup/reopen test passes locally. The actual corpus results remain pending.
