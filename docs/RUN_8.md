# Run 8: Real disk imaging, image library and file recovery

**Status:** 0.8.0 development candidate, software checkpoint delivered; production acceptance remains blocked.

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

**Incoming 0.7.0 candidate:** [Run 7 report](RUN_7.md), [architecture](RUN_7_ARCHITECTURE.md), [tested source](https://github.com/ManethonSega/Xel-USB-Importer/commit/7b6f733aee3d321fc125d1c8d1962f6b195f8a02), [final CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50378737895), [exact evidence and verified archive](evidence/run7/README.md). All three CI jobs passed; 94 tests, native corpus (FAT16/FAT32/ext4/NTFS/populated exFAT, multi-volume GPT), actual RO loop and supervised child revocation, isolated Samba/CIFS and 41 browser captures. F08 M→P; 15 S/25 P/4 M, all 29 gaps open. No target access qualified.

### Revised blocking prerequisites and task order

1. **8.0 (L, before 8.1 and 8.3):** Carry F06/F07/F32/F36 from Runs 6/7. Put raw authority and source supervision in isolated service boundary; use typed independent `LeaseChecks` and `protected_worker.py` as prototype, with protected read-only source verified by kernel. Prove no unmanaged duplicate FDs, no new opens after revoke, controlled process group, cancellation and confirmed exit before release. Kernel read-only provisioning and guest automount remain unqualified; require preprotected disposable input and actual controlled target checks. No physical web route or activation bypass.
2. **8.0a (L, before arbitrary saved-image work):** Design pinned large immutable saved-image descriptor and persistent supervised parser/engine protocol. `native_reader.Slice` and native C helper currently accept sealed regular memfd slices up to 128 MiB, depth 512; do not drop those limits/seals or reuse a filesystem path from browser. Keep fixed sample intact. Test read-only descriptor identity and map provenance, concurrent mutation/replacement, bounds/large sparse image, time/output limits and cleanup. Durable image provenance and grants must survive the browser. Actual ZFS snapshot/hold privileges remain explicit target requirements.
3. **8.1/8.2:** Implement real managed ddrescue acquisition and map continuation under authority boundary, fixed arguments, read-only descriptor, validated output and map paths under approved root, gentle pass and bounded retry, coverage independent of hash, logical capacity reservation; native worker revocation and cleanup on interrupt, checkpoint and resumed matching identity. Test real disposable loop/file and fault ranges before any physical input. Existing ddrescue fixture smoke is not application-managed arbitrary imaging.
4. **8.3/8.4:** Only after 8.0a, use scoped read-only descriptor workers for actual multi-volume browsing, extraction, deleted metadata and carving with saved image independent of original. Preserve safe names/paths and explicitly report unsupported metadata, recovery ambiguity and unreadable/missing ranges. Test populated exFAT, native corpus, known deleted PDF/PNG and native engine failure. Avoid mounting originals, repair or unrestricted output.
5. **8.5/8.6:** Schema 8 separately reviewed registered roots, service account outside web, grants checked each launch and during native I/O. Use actual loopback CIFS lab for denied destination, revoke while active, staging/no-overwrite and server-side bytes. Uphold safe worker removal and repeated authorization before any queue/chain; test restart, mutation and source removal. Native preflight/capacity reservation and all 7.3–7.5 remaining gaps continue where dependent. Keep actual TrueNAS ACL/CA/quota/controller and D+ blocked until qualified; update Run 9.

Reassess after 8.0/8.0a, then after 8.2 and 8.4. The extra L-sized prerequisites are necessary, not scope reductions; if a safe boundary cannot be proved, deliver independent saved-image components and keep affected tasks open. Run 8 still owns F14/F15/F17–F21/F40; no baseline pass condition is removed.

## Mandatory successor update

Edit [RUN_9.md](RUN_9.md): document tested engine invocation, lease/descriptor lifetime and revocation, process-group controls, durable map/manifest checkpoint guarantees, progress telemetry, resource measurement design and limitations. Include actual CPU/memory/I/O observations where measurable, D+ feasibility dependencies and simultaneous test fixtures. Revise concurrency budgets and D+ cases; carry unclosed native items and update master plan/checklist.

### Run 7 integration constraints

Reuse `native_reader.Slice`, bounded GPT/MBR parsing, strict hex name protocol and native worker supervision for the next implementation where appropriate. Current C helper accepts **only sealed regular memfd slices** and is an allocated-entry reader, not a physical or large saved-image reader. Do not remove the seal or descriptor checks merely to make ddrescue/PhotoRec work. Design independent large-image pinning/immutable storage, verified raw-handle worker and subprocess ownership. Use schema 8 registered-root grants and revocation boundary in every native job. No claim of actual target C or D+ or arbitrary recovery. See final CI and evidence above.


## Actual implementation and task audit (2026-12-18)

[Tested source](https://github.com/ManethonSega/Xel-USB-Importer/commit/e9c666aa8483f14f539411f6b944a5f6e0adac3a), [CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50386846196), [exact evidence](evidence/run8/README.md), [native architecture](RUN_8_ARCHITECTURE.md), [actual UI captures](screenshots/run8/README.md).

| Task | Delivered and exercised | Unclosed acceptance / next owner |
| --- | --- | --- |
| 8.0 | Existing typed RO lease lab and child exit controls retained. New bounded native supervisor (fixed CLI, inherited descriptors, deadline, output cap, parent-death signal, process group). | Blocked: independent raw authority, every holder stopped, physical automount isolation, C/D+ real access. Run 9. |
| 8.0a | Authorized saved image opened by descriptor-relative path; exact size, indexed hash and read-only identity checked; sealed snapshot for native parser. 512/4096-byte sector geometry; large image layout preview without mounting or arbitrary parser. | Partial: persistent immutable large-image reader and ZFS snapshots/holds. No weakening 128 MiB / depth 512 parser cap. Run 9. |
| 8.1 | Managed GNU ddrescue actual disposable demo acquisition, unique map, fixed read-only source, validated range reconciliation at 1 MiB checkpoints, stop/resume and exact full-image comparison. Simulated faults retained as separate test path. | Partial: physical source, authentic bad media, repeated disconnect and fault map resume at scale. Run 9/11. |
| 8.2 | Queued registration and verification, original-device/date/tag/status/location filtering, geometry, coverage/hash, linked job reports and revocation. Registration of large sparse 4Kn raw fixture. Hash mismatch does not update original digest. | F17 software scope achieved; ZFS immutability and independent healthy physical comparison remain open. |
| 8.3 | Real isolated TSK allocated-entry browsing/extraction from bounded registered raw images, multi-partition GPT/MBR, native FAT16/FAT32/ext4/NTFS/populated exFAT corpus, separate output and read-back, actual CIFS extraction. | Partial: arbitrary large images, all metadata and deep paths, hostile format qualification. Run 9. |
| 8.4 | Conservative deleted FAT metadata extracted from previously unknown digest; actual known-fixture PhotoRec PDF/PNG retained; UI disables unavailable modes. | Partial: generic signature carving, broader deleted metadata/timestamps, healthy physical direct scan. Run 9/11. |
| 8.5 | Catalog jobs share persistent queue, permission checks before and during read, image and map verification, recovery provenance, existing chained jobs and partial statuses. | Partial: full native workflow across interruption/review, concurrent resource enforcement and real physical source release. Run 9. |
| 8.6 | Full software regression, bundled native tools, offline package/reload, lab integration, real browser capture, final audit and successor. | Target acceptance separate, still blocked. |

### Supported-format matrix

| Operation | Tested input | Explicit limits |
| --- | --- | --- |
| Whole-disk ddrescue | Preselected sealed disposable fixture, healthy actual native engine | No arbitrary USB or damaged physical device acquisition |
| Register / verify / layout | Approved raw files, 512/4096 logical sector, sparse large geometry | Index/read/hash independent of coverage; large layout preview is not recovery |
| Allocated files | FAT16, FAT32, ext4, NTFS and populated exFAT; multi-volume GPT/MBR | Sealed bounded native input, portable names only, unsupported entries and metadata reported |
| Deleted metadata | Actual FAT16 sample not whitelisted by digest; conservative FAT16/FAT32 entry implementation | No general claim about deleted directories, historic bytes or timestamps |
| Deep signature recovery | Exact known built-in PDF/PNG fixture | Arbitrary registered-image PhotoRec deliberately disabled |

**Audit result:** F14 M→P, F17 P→S within tested software scope; other six Run 8 IDs remain P. Totals **16 S / 25 P / 3 M**, 28 gaps open, not 36/44. Neither physical mode is qualified. No original media or actual server tested. [Revised Run 9](RUN_9.md).
