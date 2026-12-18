# Run 8: Real disk imaging, image library and file recovery

**Status:** Planned, not implemented by this document.

**Owns:** F14, F15, F17, F18, F19, F20, F21, F40

[Master plan](../tasks/plan.md) | [Tasks](../tasks/todo.md) | [Previous: Run 7](RUN_7.md) | [Next: Run 9](RUN_9.md)

## Objective and dependencies

Integrate bundled GNU ddrescue, The Sleuth Kit and PhotoRec as actual managed native workers. Acquire whole-disk images from verified read-only leases, preserve coverage/maps, browse and recover after original removal. Require Run 6/7 protection, authorization, space and interruption contracts. Never repair originals; image-first for fragile/unique drives.

## Work breakdown

| Task | Work and likely locations | Dependency / size | Acceptance and planned evidence |
| --- | --- | --- | --- |
| 8.1 | Managed ddrescue worker in imaging.py/tool_engines.py/jobs.py, fixed validated arguments, geometry/identity, output image/map, gentle first pass, bounded retries, checkpoint, pause/cancel and resumable association. Handle sparse logical capacity and real free space. | 6.3, 7.1, 7.4 / L | Real subprocess on disposable block/image fixtures, multi-partition/unallocated bytes, known fault ranges; map survives stop/restart; reject stale/tampered map or different source. No source writes or false full coverage. |
| 8.2 | Job-manage image registration, hashing, coverage and provenance, library tags/filters, optional healthy source comparison, immutable finalized image policy (read-only access plus configured ZFS snapshot/hold where supported). | 8.1 / M | Registration asynchronous with account/resource limits; mutate saved byte/map and detect separately; comparison never compulsory for fragile drive. Record actual protection and snapshot privilege limits. |
| 8.3 | Real TSK partition/filesystem browsing, paginated tree and extraction with deep paths and safe output. Validate sector offsets, bounds and formats; isolate hostile parsers/output names. | 7.2, 8.2 / L | Known GPT/MBR and multi-partition supported filesystem corpus beyond a single fixture digest, extraction byte/tree comparison with original disconnected, unsupported format explicit; image unchanged. |
| 8.4 | Real deleted-entry metadata and signature recovery (TSK/PhotoRec) with supported search/filter/type selection, recoverable names/relationships, separate output, unknown paths and incomplete/false-positive disclosure. Healthy direct scan only within same protection and explicit review. | 8.2, 8.3 / L | Known deleted named entries and carved files including PDF/PNG, compare recovered bytes, metadata and coverage. Reject traversal and repair. Direct scan refused for unknown/unhealthy media. |
| 8.5 | Chained image/hash/review/extract/metadata/deep scan jobs with provenance, enforced image coverage/space gate, approval, cancellation, failure and retry. UI distinguishes incomplete capture, saved hash, optional comparison and recovery. | 8.1–8.4 / M | Missing-sector chain pauses, reviewed allowed action retains partial warning; changed grants halt queue; duplicate output preserved, individual logs exported safely. |
| 8.6 | Package engines, licenses and isolation; native-worker automated tests, browser recovery workflows, fault/restart, ownership regression, audit and successor. | 8.1–8.5 / M | Exact extracted offline artifact executes actual worker commands, process termination/checkpoint confirmed. Evidence per supported format and recovery mode. |

## Test matrix and exit gate

- F14/F15/F16: full logical disk byte comparison on healthy fixture, coverage/map independent of hash, sector geometry, readable ranges first, bounded retry, partial status, map checkpoint before pause, stopped process cannot keep reading.
- F17/F18/F19/F20/F21: multiple formats/partitions within qualified support, registration/verification as managed jobs, extraction with no original, metadata/signature recovery, corrupt inputs, long path and no-overwrite. Clearly label unsupported features or engine resume limitations.
- F40/F23/F25/F26/F30: cancellation, restart, changed source, revoked grant, no active lease after safe release, image immutable to workers, map/partial retained, managed queue and no source writes.
- H05/H09 rehearsal uses disposable images and fault injection; genuine physical disk and bad-media behavior remain target/lab qualification as available. Native tools actually executed by app, not version-probed.

Checkpoints after 8.2 and 8.4. Execute [common contract](../tasks/plan.md#mandatory-execution-contract-for-every-run). Deliver pipelines, library/recovery UI and reports, supported-format matrix, fixtures, offline package and evidence; retest Run 6/7 gates. Matching hash of incomplete image never means complete.

## Incoming handoff

Pending actual Run 7 result. Run 7 must revise section and integration/tests with delivered storage, lease and interruption behavior.

## Mandatory successor update

Edit [RUN_9.md](RUN_9.md): document tested engine invocation, lease/descriptor lifetime and revocation, process-group controls, durable map/manifest checkpoint guarantees, progress telemetry, resource measurement design and limitations. Include actual CPU/memory/I/O observations where measurable, D+ feasibility dependencies and simultaneous test fixtures. Revise concurrency budgets and D+ cases; carry unclosed native items and update master plan/checklist.

### Run 7 candidate integration notes (pending final verification)

Reuse `native_reader.Slice`, bounded GPT/MBR parsing, strict hex name protocol and native worker supervision for the next implementation where appropriate. Current C helper accepts **only sealed regular memfd slices** and is an allocated-entry reader, not a physical or large saved-image reader. Do not remove the seal or descriptor checks merely to make ddrescue/PhotoRec work. Design independent large-image pinning/immutable storage, verified raw-handle worker and subprocess ownership. Use schema 8 registered-root grants and revocation boundary in every native job. No claim of actual target C or D+ or arbitrary recovery. Final CI and evidence to be added to Run 7 handoff.
