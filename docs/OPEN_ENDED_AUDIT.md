# Open-ended post-Run-5 audit | 0.5.1

Baseline: GitHub main commit [5aaa4d8](https://github.com/ManethonSega/Xel-USB-Importer/commit/5aaa4d850da0f9fd2a11157634bfd611c168cd9a), verified local tree `ca265fad804ae23091f807205bd384136406c347`. Baseline [CI 50344948254](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50344948254) passed all three jobs. The original [specification](Xel_USB_Importer_Functional_Specification.md) remains unchanged. This audit supplements the historical Run 5 register.

**Release decision: NOT READY for production USB storage.** The implemented app is an offline demonstration and development package, not the finished importer described by the specification. Both live modes use the disabled adapter. Do not connect Xel's irreplaceable media.

**Run 6 continuation:** [0.6.0 implementation checkpoint](RUN_6.md) and [authority contract](RUN_6_ARCHITECTURE.md). The previous audit remains a historical baseline; the updated register describes current candidate software and blockers. [Final Run 6 evidence](evidence/run6/README.md) records the exact tested code, package and 35 browser screenshots. No F ID has been closed by plan or unqualified metadata work.

**Follow-up plan:** [Runs 6 to 11](../tasks/plan.md) assigns every P/M item below to a primary run and rechecks every S item; [task checklist](../tasks/todo.md). This historical audit is unchanged in substance; the plan is not evidence of additional completion.

**Status counts:** 15 S (implemented and tested in current software/fixture scope), 24 P (partial functionality), 5 M (central production implementation missing). Total: 44. No item is labeled hardware qualified; S is not production acceptance.

| ID | Function | Scope | Observed implementation and remaining gap |
| :-- | :-- | :--: | :-- |
| [F01](REQUIREMENTS.md) | Offline interface | S | Bundled assets, HTTPS and desktop/mobile Chromium; Docker no-network tests. Real private LAN and mobile CA trust untested. |
| [F02](REQUIREMENTS.md) | Setup wizard | P | Setup checks and disposable sample work; tool inventory versions added. No step-by-step installation wizard or verified physical media. |
| [F03](REQUIREMENTS.md) | Authorization | P | Local HTTPS account, CSRF, expiry, grants and path requests. No TrueNAS-integrated approval/review workflow, delegated identity or role UI. |
| [F04](REQUIREMENTS.md) | Actual destination tree | P | Descriptor-relative folder browser and write checks, including symlink refusal. CIFS mount checks exist; real ACLs/shares untested. |
| [F05](REQUIREMENTS.md) | Device discovery | P | Synthetic insert/remove/reconnect and separate reader/media/connection registry. C inventory/udev probes are not integrated into a live adapter. |
| [F06](REQUIREMENTS.md) | Protect originals | M | No actual block read-only, mount prevention or physical USB ownership implementation; real modes intentionally disabled. |
| [F07](REQUIREMENTS.md) | Prevent wrong-disk access | P | Rejects system-marked fixture, arbitrary /dev paths and raw output. No actual pool/boot enumeration or live identity checks. |
| [F08](REQUIREMENTS.md) | Filesystems and partitions | M | NTFS/exFAT/FAT32/ext4 policy contracts and fixture examples only. No qualified filesystem mounting or real multi-volume adapter. |
| [F09](REQUIREMENTS.md) | Preflight | P | Fixture source/target preflight, reservations and free-space checks. Quotas are not independently measured; no suspect-drive hardware preflight. |
| [F10](REQUIREMENTS.md) | Complete file import | P | Complete synthetic tree copy and exceptions; real filesystem reader is not connected to import engine. |
| [F11](REQUIREMENTS.md) | Deep directory trees | S | Iterative paths and explicit collision/name exceptions exercised. Actual SMB filename/path semantics remain untested. |
| [F12](REQUIREMENTS.md) | Safe output | S | Exclusive publication and retained staging tested with race/failure injection. Real CIFS hardlink/rename semantics not qualified. |
| [F13](REQUIREMENTS.md) | Integrity | S | SHA-256 source/read-back and inventory checks including empty folders. Not a physical ZFS scrub or cache-bypassing proof. |
| [F14](REQUIREMENTS.md) | Disk imaging | M | Synthetic acquisition, raw file and map. Actual ddrescue CLI is bundled/tested on disposable regular file/descriptor; not a live imaging worker. |
| [F15](REQUIREMENTS.md) | Damaged drives | P | Fixture fault injection, retry limits and checkpoint stop. No real HDD fault or disconnect behavior, native engine cancellation incomplete. |
| [F16](REQUIREMENTS.md) | Image integrity | S | Saved hash, coverage and map identity separated; map-tamper comparison defect fixed. Healthy source comparison still fixture only. |
| [F17](REQUIREMENTS.md) | Image library | P | Library registers ordinary sector-aligned raw files, tags, searches and hashes; known fixture FAT and bounded MBR preview only. Large registration/hash operations synchronous and not job-managed. |
| [F18](REQUIREMENTS.md) | Browse and extract | P | Known-image extraction and path search; real TSK on digest-known fixture; arbitrary filesystems/partitions unavailable. |
| [F19](REQUIREMENTS.md) | Deleted-file recovery | P | Synthetic chain image then recovery. Direct healthy live-drive scans are not implemented. |
| [F20](REQUIREMENTS.md) | Metadata recovery | P | Deleted fixture metadata and exact bytes from TSK; arbitrary image deleted entries and timestamp fidelity not qualified. |
| [F21](REQUIREMENTS.md) | Deep recovery | P | Signature type selection and known-fixture PhotoRec; do not infer general PDF/PNG or other arbitrary image recovery. Actual package test checks selected types. |
| [F22](REQUIREMENTS.md) | Parallel work | P | Independent fixture jobs and source locks tested; external image registration/verify calls outside queue; live/native engine resource coordination open. |
| [F23](REQUIREMENTS.md) | Job controls | S | Fixture reorder, pause, retry, resume, cancel and fresh scan output. Native long-running process checkpoint/revocation not qualified. |
| [F24](REQUIREMENTS.md) | Progress | P | Job stage, bytes, speed, elapsed, errors, aggregate metrics and reconnect. ETA deliberately unknown; no physical rates. |
| [F25](REQUIREMENTS.md) | Interruption | P | Fixture disconnect, changed medium and safe resume. Live removal signals and retained physical maps unimplemented. |
| [F26](REQUIREMENTS.md) | Safe removal | P | Synthetic leases and safe release. No physical partition unmount/all-handle confirmation or automatic hardware release. |
| [F27](REQUIREMENTS.md) | Reports and history | S | JSON/CSV/text and history, restricted by account and root; setup report added, previous legacy rows remain readable. |
| [F28](REQUIREMENTS.md) | Alerts | S | Fixture alerts for approval, cancellation, completion, failed/interrupted and low capacity; real device events untested. |
| [F29](REQUIREMENTS.md) | Resource settings | P | Stored requested CPU/RAM, job slots, priority and managed copy pacer. Kernel limits require administrator configuration; native engines not rate-limited. |
| [F30](REQUIREMENTS.md) | Data retention | S | Fixture no-overwrite, partial retention, private metadata backup. ZFS snapshots/holds, real ACLs, off-server data backup remain necessary. |
| [F31](REQUIREMENTS.md) | Installation and switching | P | Separate documented C/D+ configuration and stopped local mode switch. Not a TrueNAS app/VM appliance or real hardware handover. |
| [F32](REQUIREMENTS.md) | Option C | M | Only isolated-controller design, guest inventory and udev probes; no controller passthrough installer or block adapter. |
| [F33](REQUIREMENTS.md) | Option D+ | M | Disabled D+ prototype and sealed fixture descriptor test only; no scoped production helper/service or live revocation. |
| [F34](REQUIREMENTS.md) | Device registry | P | Synthetic reader/medium/connection and event history, recognition confidence. No real device identity or user-editable source label management. |
| [F35](REQUIREMENTS.md) | Approval and revocation | S | Fixture approvals, block/unblock and revocation tests; persistent block preservation fixed. Physical grants unavailable. |
| [F36](REQUIREMENTS.md) | Separate permissions | P | Independent fixture source, port and storage decisions; real approved-port and TrueNAS destination permissions unavailable. |
| [F37](REQUIREMENTS.md) | Selective imports | S | Selected fixture file/folder/volume paths and reported scope. Physical filesystem reader unwired. |
| [F38](REQUIREMENTS.md) | Duplicate awareness | S | Fixture prior-import and exact-hash duplicate warnings without merging/deleting. Large archive scale unqualified. |
| [F39](REQUIREMENTS.md) | Scheduling | S | Timezone-aware schedule, missed-start review and source revalidation. Real media scheduling unqualified. |
| [F40](REQUIREMENTS.md) | Chained jobs | P | Fixture chain with full coverage/space gate, provenance, retry. Physical imaging and arbitrary recovery unavailable. |
| [F41](REQUIREMENTS.md) | Resource profiles | S | Five profiles, budget validation and effective/pending ceilings. Actual VM/container administrator configuration still external. |
| [F42](REQUIREMENTS.md) | Diagnostics | P | Redacted diagnostics, tools/version inventory, effective mode, capacity and failed physical gates. Real VM/helper health and physical ports not implemented. |
| [F43](REQUIREMENTS.md) | Safe degradation | S | Fail-closed production modes, manual activation remains intent only and independent authorized file work continues. Physical qualification absent. |
| [F44](REQUIREMENTS.md) | Upgrade and portability | P | Stopped metadata backup/restore, schema rollback, permission revalidation and retained image/map references. No actual archive transfer, prior runtime or cross-host qualification. |

## Confirmed defects and corrections

| Severity | Finding | Correction / evidence |
| :-- | :-- | :-- |
| High | Revoke could erase persistent blocked-medium rule, so reconnect asked for permission again. | Preserve explicit block until unblock. Regression failed before fix, passed after. |
| High | Image/source comparison checked the saved image digest but ignored altered sector map. | Refuse comparison unless both checks pass, before leasing the source. Regression failed before, passed after. |
| Medium | Synthetic setup job had no downloadable detailed report and legacy paths were not JSON. Duplicate lookup could ingest sample manifest format. | Add scoped sample report + JSON/CSV/text UI, normalize new sample paths with legacy reader, exclude setup jobs from import duplicate detection. Regression failed before, passed after. |
| Medium | Save-performance response omitted draining-slot feedback. | Return active jobs and slot-change pending state immediately. |
| Medium | Recovery UI had no path filter; Recovery navigation pointed at a hidden panel before image selection. | Add path filter that never silently changes recovery scope and route navigation to image library until selection. |
| Medium | Diagnostic versions and usable capacity missing from UI. | Show fixed packaged tool/version names, unqualified physical protection, approved physical port count, and lowest available destination capacity; keep identities and paths out. |

## Testing and independent limitations

- Reproduce the local suite with `python -m unittest discover -s tests -v`. The real Chromium test takes screenshots from the actual application running over HTTPS, using only disposable fixtures. Screenshot generation is tied to the same regression workflow. See [CI workflow](../.github/workflows/standalone.yml) and [passed audit CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50350476002): 74 regression tests, both actual browser sizes, offline real bundled engines, and independent archive reload. The code revision tested is `90cf3b42730bea1acfd6e6170570b725e80099b9`.
- The bundled test uses real ddrescue, TSK and PhotoRec against small deterministic fixtures, with no hardware access or network. The first 0.5.1 build passed with both PDF and PNG expected bytes; [CI 50350010433](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50350010433) exposed a browser-harness polling expression rejected by the strict CSP. The locator-based correction preserves CSP; [CI 50350476002](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50350476002) then passed all three jobs. TestDisk is version-only, repair is intentionally disabled.
- The source environment has neither Docker nor a complete Chromium executable; actual browser/OCI execution is on the independent GitHub Actions runners. No hardware test was attempted.
- A code review and fixture pass cannot establish the safety of arbitrary USB filesystems. Nor do they prove actual SMB quota, ZFS scrub, throughput, USB-controller isolation, descriptor revocation or sustained load.
- Remaining release order: (1) implement and qualify real C adapter and read-only mounts, (2) bind actual native acquisition and arbitrary saved-image workers to the safe access model, (3) validate installation on disposable devices, SMB and ZFS, (4) only then qualify D+ or ship it explicitly disabled, (5) execute all H01–H12 tests. Do not add a bypass to manual activation.

## Repository hygiene and documentation

- Original functional specification preserved; historical run reports describe tested revisions, not present-day completion. Current README and requirements register distinguish demo, partial and missing production features.
- [Screenshot gallery](screenshots/README.md): 26 actual PNG captures (21 desktop, 5 mobile), [hash and dimension manifest](screenshots/MANIFEST.md), with explicit demo labels. No private archive data, credentials, generated certificates, state databases or physical-device images belong in Git. Browser screenshots use only disposable fixtures and never contain personal filenames or credentials.
- Release packages are development OCI archives; no ready-to-install TrueNAS catalog app or VM has been produced. Runtime dependencies bundled within the image, no assertion of a complete signed SBOM, reproducible OS snapshot or legal distribution review.

## Run 7 continuation audit (0.7.0, 2026-12-18)

This is the current classification supplement to the historical 0.5.1 table above. [Run 7 exact evidence](evidence/run7/README.md), [implementation report](RUN_7.md), [CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50378737895). 94 tests and all three CI jobs passed; 41 actual screenshots. Native parser is process-isolated, sealed and bounded; actual multi-format file and tree verification on generated fixtures, populated exFAT and GPT, kernel RO disposable loop supervision, independent denial/revocation and isolated Samba/CIFS tests. None qualifies the physical target. Review found and corrected narrow controls, stale volume feedback, misleading report wording and Linux seal constant portability; final tests and package repeated.

**Current totals (44): 15 S / 25 P / 4 M.** Only classification change from the historical table is F08 M→P, because a real allocated-entry parser/copy now exists, but arbitrary large media and physical acquisition are absent. No gap is fully closed. F03/F04/F09/F10/F25/F26 and joint authorization F36 remain P, F06/F32/F14/F33 remain M. F05/F07/F34 remain P. All historical S entries remain only in their documented fixture scope, in particular F11/F37 cannot be assumed fulfilled for arbitrary media. [Per-ID register supplement](REQUIREMENTS.md#run-7-candidate-status).

Remaining blockers: actual C controller/automount/RO provisioning, scoped authority service, D+, real saved-image lifetime and recovery worker integration, source substitution and complete release, actual TrueNAS credential/ACL/quota/trust setup, deep path/metadata limitations and throughput, installer and target tests. No cache-bypassing or ZFS scrub claim. Do not promote the package to production. Next: [Run 8](RUN_8.md) with added blocking native-worker and immutable large-image prerequisites.


## Run 8 continuation audit (0.8.0, 2026-12-18)

This latest supplement supersedes earlier classifications, preserving the original 44-item baseline. [Exact tested source and artifacts](evidence/run8/README.md), [implementation task audit](RUN_8.md), [requirements register](REQUIREMENTS.md#run-8-candidate-status), [CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50386846196).

- Native acquisition: actual managed GNU ddrescue on sealed demo only; map coverage independent of hash, 1 MiB domain checkpoints, stopped process and resumed exact bytes. Incomplete domain remains untried. Real defective drive and physical reconnect unproven.
- Native saved-image extraction: source path replaced neither by browser raw paths nor arbitrary writable mounts; authorize and hash while building immutable sealed memfd; validate layout and paths, separate output, no overwrite. Real native FAT16/FAT32/ext4/NTFS/populated exFAT and multi-volume GPT, server-side CIFS bytes. Bounded 128 MiB parser; large geometry preview does not qualify extraction. Some names and metadata cannot be represented.
- Recovery: actual FAT16 deleted content from unknown digest, uncertainty in deleted names, supported entry types only; actual known-fixture signature recovery. Arbitrary PhotoRec and direct physical scans disabled. No historical original digest claim for deleted data.
- Queue and authorization: register/verify share managed slots, recheck current root grant and file identity, verification does not silently replace the saved digest, linked job results filtered by grants. Real CIFS extraction and queued revocation evidence. TrueNAS ACL/quota, TLS certificate setup and independent ZFS scrub still unqualified.
- Regression findings: first build caught a shadowed recovery output-folder variable; subsequent browser run caught stale recovery-method state on image switch. A third browser run confirmed the mode was disabled in HTML but Playwright misclassified the option; also identified a stale recovery schedule. The corrected test checks the actual disabled attribute and a new image resets its schedule and output folder. Exact revision regression repeated. Larger geometry and 4Kn tests added instead of pretending large parsing is available.
- Security and environment: fixed-CLI supervisor is not arbitrary hostile-parser sandbox, direct child exit is not proof every physical FD holder has stopped. Actual USB controller/automount, independent privileged authority and D+ still missing; manual activation remains intent only. No target install, original-media connection or real USB access.

**Current totals (44): 16 S / 25 P / 3 M.** F14 moves M→P, F17 moves P→S only within tested software scope. Six other Run 8 IDs remain P. 28 gaps remain, including central F06/F32/F33. All previous S statuses remain bounded by their evidence. This is not a production release; target H01–H12 remain unperformed/blocked. [Next Run 9](RUN_9.md) owns carry-forward authority, immutable large-image protocol, D+ feasibility, combined actual native budgets and telemetry.


## Run 9 continuation audit (0.9.0, 2026-12-18)

Latest classification supplement: [exact evidence](evidence/run9/README.md), [task audit](RUN_9.md), [CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50394760163), [register](REQUIREMENTS.md#run-9-candidate-status). 112 tests, 57 actual browser captures (36 desktop, 21 mobile), all three CI jobs passed. Original 44 IDs retained.

- Raw authority: private peer-checked inherited socket, parent death, kernel RO and bound requests tested on disposable loop/primitives. No separately privileged production authority or proof of all unrelated holders released. C metadata-only; D+ supported dynamic mechanism unproven, remains unavailable. No broad host device permission.
- Saved images: trusted catalog chunks and byte verification before parsing, bounded inherited channel, no mutable image FD for native parser. Real 134,221,824-byte FAT allocated/deleted results and altered chunk rejection. 4 TiB design cap, no multi-TB test or ZFS immutability claim. Generic PhotoRec remains unavailable, known sample only. Whole-file verified on completed recovery; cache is not physical integrity proof.
- Mixed workers: actual managed demo imaging and native saved-image extraction overlapped, third same-image verify queued, one root revoke interrupted only that operation and partial retained. No actual USB disconnect/reconnect or damaged drive, no all-holder proof. Build mixed run: 1.092 CPU equivalents, 59,813,888 sampled charged bytes, 3.026 s. Reload: 1.084 CPU equivalents, 59,973,632 sampled charged bytes, 2.98 s. Both observed 2 CPU / 4 GiB ceilings; separate offline container confirmed 1 CPU / 2 GiB. Synchronized overlap/revocation is a controlled correctness test, not a throughput benchmark or peak-RAM claim.
- Resource control and telemetry: CPU/RAM request separate from observed ceilings, administrator stopped apply required, active native children and cgroup counters distinct from physical I/O. Queue admission/drain and progress stage rates are not benchmark claims. Only managed file copy paced; native I/O cap unavailable. Hash-phase ETA only.
- Defects addressed: deep-scan queue reason ordering regression, native provenance and recovery stage labels misleading for large verified image; corrected and retested. Explicit grant filtering for saved-image job history. Raw authority, filesystem coverage, permissions/quotas, physical throughput, general carving and actual installer still unresolved.

**Current totals (44): 16 S / 25 P / 3 M. 28 gaps remain** (F22/F24/F29 stay P, F33 stays M; additionally F06/F32 M). No new S because pass conditions still incomplete. [Run 10](RUN_10.md) carries the real access/worker and image prerequisites plus setup, diagnostics, backup, installer and stopped migration. No target testing until complete software; no originals until actual acceptance.

## Interface review before Run 10

The [interface audit](INTERFACE_REVIEW.md) records navigation, destination selection, recovery scope and job feedback corrections. [Browser gallery](screenshots/pre-run10/README.md) and [test evidence](evidence/pre-run10/README.md). The functional counts above remain unchanged.


## Run 10 audit delta

0.10.0 [implementation checkpoint](RUN_10.md), [installation guide](INSTALL_0_10.md), [gated Run 11](RUN_11.md). Guest installer, setup workflow, diagnostic fingerprints and archive image/map copy verification implemented within the limited development scope. C metadata-only and D+ disabled; no bootable guest image, full archive transfer/rebind, generic carving or actual physical source authority. Counts unchanged: **16 S / 25 P / 3 M**. [120 tests, 92 browser captures, all three CI jobs including actual offline guest install passed](evidence/run10/README.md); physical qualification remains blocked. No user testing of originals.


## Run 11 terminal checkpoint

0.11.0 [audit](RUN_11_AUDIT.md), [test kit](RUN_11_TEST_KIT.md), [next action](NEXT_ACTION.md). 16 S / 25 P / 3 M, 28 open; all target checks not performed. Completed tree verification and idle source-worker release lab remediation; no actual target, physical acquisition or D+ helper. No production release. Proposed Run 12 requires explicit approval. [126 regression tests, 94 actual screenshots, all three CI jobs passed](evidence/run11/README.md). No hardware qualification.
