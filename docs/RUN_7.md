# Run 7: Complete real filesystem import

**Status:** Planned, not implemented by this document.

**Owns:** F03, F04, F08, F09, F10, F25, F26

[Master plan](../tasks/plan.md) | [Tasks](../tasks/todo.md) | [Previous: Run 6](RUN_6.md) | [Next: Run 8](RUN_8.md)

## Objective and dependencies

Connect protected lease to real partition/filesystem reading and authorized TrueNAS destination. Operator connects a drive, picks approved destination, creates folder and clicks Import, with clear preflight and progress. Run 6 protection/identity contracts mandatory. Destination enforcement completes F36 integration. Native imaging interruption/release retested in Run 8.

## Work breakdown

| Task | Work and likely locations | Dependency / size | Acceptance and planned evidence |
| --- | --- | --- | --- |
| 7.1 | Destination adapter, scoped TrueNAS service-account/ACL model, admin authorization review, role UI, trusted local HTTPS and durable credentials isolated from browser secrets. Safe descriptor-relative folder browse/create in storage.py, app.py, db.py. | 6.4 / L | Real SMB test share where available plus malicious path/symlink/alias tests; deny unauthorized roots, revoked grants, read-only share, expired session and self-approval. Background jobs survive browser closure; no secrets in logs. |
| 7.2 | Enumerate partitions (GPT/MBR, multiple volumes); isolated read-only filesystem access for NTFS, exFAT, FAT32, ext4 with pinned tools/drivers, no replay/repair or unprotected mount. Identify locked/unsupported types. | 6.3 / L | Real generated filesystem images, compare source before/after; dirty fixtures safe or explicitly refused. Corrupt offsets/sizes, unsupported/encrypted partitions, multi-volume and hostile links/names. |
| 7.3 | Bind reader to importer.py/source_tree.py, full tree and subtree, metadata, long paths, Unicode, empty/hidden folders, collision handling, no overwrite and staging publication. Health/space/target preview, shared reservations and quota/loss checks. | 7.1, 7.2 / L | Exact inventory and hashes for supported entries, list unsupported metadata/path exceptions; no silent rename. Combined requests exceeding space held; quota failure preserves partials, no fallback SSD. |
| 7.4 | Real interruption, identity revalidation and safe removal across all source handles, mounts and workers; durable manifests, checkpoints and resume. UI accurate safe-to-remove state. | 7.2, 7.3 / M | Revoke, unplug, restart, substitute identical-model media, stale mount and lost storage; only matching source resumes after validation. Busy handle prevents release. Unrelated jobs continue. |
| 7.5 | One-click end-to-end UX, import reports, exact exceptions, directory/hash verification, alerts and duplicate awareness; revalidate scheduling/grants at launch. | 7.1–7.4 / M | Desktop/mobile actual workflows, failed verification, restricted path, partial copy, resumption and release; cache limitation stated, read-back after close/flush where feasible, scrub separate. |
| 7.6 | Package dependencies, full common regression, lab integration, audit and handoff. | 7.1–7.5 / M | Reload exact artifact offline with real generated filesystem fixtures; verify negative cases/prior gates. Document unperformed SMB/hardware checks, refresh screenshots and successor. |

## Test matrix and exit gate

- F03/F04/F36: actual scoped ACL boundary, review workflow, revocation after scheduling, no admin secret, share identity and TOCTOU constraints; deep paths and symlink races.
- F08/F10/F11/F12/F13/F37/F38: byte corpus across required filesystems/partitions, complete vs selected tree, path/name incompatibilities, duplicate signals only, metadata limitations and read-back mismatch. Locked/unsupported media explicitly unavailable. Suspect HDD directed to safer imaging.
- F09/F25/F26: read-only preflight, health warnings without prolonged fragile-drive scan, quota/disconnect, reboot, substitute source refused, release requires all mounts/leases closed, never unmount unrelated devices.
- F27/F28/F35/F39/F43: alerts, history, authorization, scheduled revalidation and safe degradation, including fixture flows.
- H03/H04/H08 lab rehearsal, H02/H06 target tests in Run 11. Test CIFS semantics on isolated SMB where possible; local tests not equivalent to ZFS/SMB qualification.

Checkpoints after 7.2 and 7.4. Execute [common contract](../tasks/plan.md#mandatory-execution-contract-for-every-run), deliver reader, real import, destination UI, interruption/release, corpus, packaging, actual reports/screenshots. Protection, overwrite or silent omission failure blocks workflow.

## Incoming handoff

Pending actual Run 6 outcome. Run 6 must update this section and revise tasks/tests with verified source lease contract, constraints and blockers.

## Mandatory successor update

Edit [RUN_8.md](RUN_8.md): supply tested raw-handle API, mount isolation/cleanup, destination/credential API, quota and publication semantics, interruption/revalidation state, image/recovery output policy, corpus and failures. Adjust Run 8 tests to delivered storage and safety interfaces. Identify F36 status and native interruption checks remaining. Update master plan, checklist and required evidence.
