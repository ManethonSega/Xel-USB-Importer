## Run 23H-R6 | Current integration

Pinned [Unearth source](https://github.com/ManethonSega/Unearth/tree/5f15ca28a38bddac2efa81af4ea7a3b293e5c605). The previous Run 20 ext4 decision below is historical. Xel keeps The Sleuth Kit, PhotoRec, its own record and signature readers, Xel imaging and GNU ddrescue. Unearth supplements these through supervised read-only ranges. No Xel browser request provides a device path to the native program.

| What the user selects | What to check |
| --- | --- |
| Fast recovery | Deleted records. Original names depend on surviving metadata. |
| Advanced recovery | Compatible volume records, Unearth signatures and lost-volume detection, PhotoRec and native searches. Check each outcome separately. |
| Manual Unearth | Xel checks FAT12/16/32, exFAT, NTFS, ext2/3/4, HFS+ and HFSX slices independently. A detected filesystem does not guarantee a recovered file. |
| Unearth whole source or free space | The scan worker reports offsets and hashes. The supervisor reads the candidate range again before indexing. Free-only requests require allocation evidence. |
| Unearth imaging | The supervised imager retries media errors. The shared writer verifies output and resumes verified prefixes. External standalone map imports remain unqualified. |

The [signature registry](evidence/run23hr6/registry.tsv) has 188 declarations and 155 distinct extension labels. Several declarations share one label. These numbers measure source entries only. See [R6 evidence](RUN_23H_R6.md) for what actually ran.

# Unearth and The Sleuth Kit in Run 20

The [original upstream comparison](UNEARTH_EVALUATION.md) is archived alongside this fork history. The [integration decision](RUN_20_ACCEPTANCE.md) and [current operator procedure](RECOVERY.md#experimental-repaired-unearth-extension-run-20) supersede earlier candidate instructions. The shipped fork revision is `eaf4ab743142a1eaf8ec89fc6771d4b51aae9210`. The chronology below preserves earlier pins, failed benchmarks and corrective work for audit.

# Run 20: repaired Unearth + TSK candidate

Date: 21 December 2026. Authorized by Sega, independent of Run 21.
Xel qualified recovery baseline [51e57b0](https://github.com/ManethonSega/Xel-USB-Importer/commit/51e57b061392100d84ff3454a7f50440cc564a5c).
Unearth source: [ManethonSega/Unearth exact repaired main 30b77a4](https://github.com/ManethonSega/Unearth/commit/30b77a4d00c79aa38f3468b94f081f510745172c), MIT 0.4.1.
Build only from this checked-out revision with Cargo.lock, not upstream release,
crates.io executable or dynamic main. The fork itself is unchanged.

## Candidate contract

- TSK/libtsk remains the allocated-tree, geometry and FAT/NTFS/exFAT deleted
  recovery engine. PhotoRec and previous recovery paths stay unchanged.
- For an explicitly opted-in experimental extension, require an exact build-generated
  fork revision and binary hash record plus the existing executable manifest.
  The confined child checks it again. The standard standalone runtime does not
  include or require Unearth. No runtime network downloads or raw devices.
- Reuse the saved-image grant/identity/complete-coverage gate and sealed regular
  snapshot, require 512-byte sectors and <=128 MiB image, exactly one readable
  ext4 volume identified by TSK. Copy only its bounded slice into the
  existing private tmpfs/Landlock/seccomp worker. Fixed undelete arguments,
  16 MiB aggregate accepted output, 512 candidates, bounded report/tree,
  no path/symlink/hardlink/special-file escape. No permission expansion.
- Treat the fork's report as untrusted. Only explicit fork ext-family (literal ext2/3/4) offset-zero rows on a TSK-validated ext4 volume
  with recovered=false and unverified status, matching actual file size and
  SHA, are exportable. Skips are not exports. No live path aliases or ambiguous
  report keys, output paths or extra files. Index candidate bytes privately,
  bind selection to exact saved-image and engine revision, use the existing
  exclusive verified destination writer. Display named candidates separately
  from reconstructed signatures; report original integrity unknown regardless
  of candidate copy/read-back success. No guarantee of historical path or bytes.
- Existing search history is retained; no overwrite by an engine switch.
  No automatic recovery chain or real media use for this candidate.

Sources: [fork's actual report implementation](https://github.com/ManethonSega/Unearth/blob/30b77a4d00c79aa38f3468b94f081f510745172c/src/main.rs),
[fork ext4 implementation](https://github.com/ManethonSega/Unearth/blob/30b77a4d00c79aa38f3468b94f081f510745172c/src/ext4.rs),
[fork status](https://github.com/ManethonSega/Unearth/blob/30b77a4d00c79aa38f3468b94f081f510745172c/FORK_STATUS.md).
Fork's prior nine kernel journal controls passed; original NIST Botein.txt
remains absent, overwritten free blocks may be exported but are unverified.
This limitation blocks unconditional runtime adoption and release.

## Evidence at candidate assembly

- RED: new focused tests initially failed because adapter module did not exist.
  During GREEN, CPython lacked F_GET_SEALS; reused existing Linux constant.
  Six local focused tests passed, including mocked combined results through
  actual catalog, grant, selection, verified writer and byte read-back; strict
  report/path/digest negatives and required pin. Mocks are not actual Rust evidence.
- Actual independent DFTT FAT/NTFS TSK writer, pinned archives: 11/11
  required known outputs exact, 3 documented fragmented FAT diagnostic
  mismatches, both source hashes unchanged. Command:
  `PYTHONPATH=. python deployment/standalone/qualify_run20_fat.py tests/data/dftt`
  with existing locally extracted native reader and libraries.
- Full first local regression: 375 tests, 370 passed, four skipped, one failed
  (Insufficient unreserved capacity or free-space floor). Baseline exact
  runtime reproduces same failure on /tmp (701 MiB available).
  Rerun on workspace-backed TMPDIR without changing the product safety floor: 376 tests, 372 passed, 4 skipped, zero failures.
- Exact fork main CI 50870296840, job 157015076541: 553 passed, zero failed/ignored across logged suites, formatting/Clippy succeeded.
- Source review of the pinned fork's recover.rs revealed that the CLI reports the literal ext2/3/4, not ext4. Corrected the parser to require the actual token and keep independent TSK ext4 admission; focused negative tests include the former incorrect token. This is a concrete adapter compatibility correction, not a weakening of filesystem admission. The first actual hosted candidate d0bd8e5 [run 50878293073](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50878293073) reproduced the failure at report parsing after actual confined Rust exit. Independent TSK, nine fork journal controls and original benchmark classification passed; benchmark strict recovery gate exit 2.
- Second-model critical protection review (GPT-6.3 Astra) found allocated-directory/file-ancestor aliases, skipped/exported duplicate path, stale cache accepted before job admission, and ambiguous or oversized pin parsing. All addressed with targeted local regression; no source write or destination overwrite path observed by reviewer. No safety permission changes.
- Independent code review identified generic manifest attribution, optional
  dependency diagnostics, receipt search domain and stale/ambiguous provenance
  problems. Dedicated pin plus child enforcement, optional tool only,
  receipt revision + extent scope, strict duplicate-key parser and cached pin
  checks added. No broadening of the original source or destination contract.
- Syntax and focused browser state JS contract passed. No actual browser UI,
  installed offline artifact, clean reload or physical hardware qualified here.

## Focused hosted qualification

The candidate workflow builds exact fork from source and native TSK. It tests
TSK independently using DFTT, fork tests and original benchmark plus kernel
journal fixtures independently; then actual confined Unearth and TSK allocated
extraction and combined registered saved-image service/writer against the same
kernel-generated image and overwritten-free-block counterpart. It verifies
source SHA unchanged and original integrity explicitly unknown. It also checks
the existing confinement probe. Actual native execution and final workflow results are recorded below.

No F/E/H status promotion. No changes to qualified active or main. The candidate
must pass actual combined confinement, independent corpus and adverse cases;
full standalone bundle/SBOM, ordinary browser, independent offline reload and
remaining safety/hardware gates before activation.

Skills: Agent Skills using-agent-skills/context-engineering/planning-and-task-breakdown
for exact branch and contract; spec/constraint-driven development for bounded
candidate; source-driven development against exact fork source; incremental and
test-driven development for RED/GREEN adapter and catalog; security-and-hardening
and doubt-driven development for report, isolation, provenance and independent review;
code-review-and-quality and code-simplification for review/fixes; Git workflow for
isolated exact-base candidate; CI/CD and documentation/ADRs for focused native gate
and preserved acceptance; verification-before-completion for distinguishing
local, hosted, package and physical evidence. No recurring timer.

## Actual first successful combined qualification

Exact runtime `55c73778e2c3bdf32ff9cd6f2168dc4624bde1f5`:
[hosted run 50878623055](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50878623055),
[job 157044052021](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50878623055/job/157044052021),
[artifact 17469854592](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50878623055/artifacts/17469854592).
All job steps passed. The strict original benchmark recovery exit remains 2;
the reporting classification gate passed (not recovery clearance).

| Case | TSK allocated anchor | Standalone Unearth | Combined writer | Original integrity |
| --- | --- | --- | --- | --- |
| Kernel-journal deletion, 8,192 B | Exact | Exact | Exact | Test ground truth matches |
| Overwritten free blocks, 8,192 B | Exact | Changed candidate | Same changed candidate | Test ground truth differs |

Both source SHA-256 values unchanged. Combined original fixture digest
`7d7e3abe2ccfb063d8354f5a25bc436f81735308a6594c9484e3199c65bbffd2`,
overwritten export
`18ba527153c894aabc9468f7780f50e9e88421be6d3bd69b56f2fa740ed21c34`.
Both reports explicitly unverified ext4 named candidates. Nine independent fork
journal cases again passed, three known exact modern/synthetic/overwritten
classification checks retained, original NIST Botein.txt absent. Both independent
TSK DFTT source hashes unchanged; 11 required and three documented diagnostic cases.

Second-model corrective follow-up (same parent Run 20, no new run number):
tighten pin parsing, reject stale cache at preflight, reject exact live directory
and non-directory ancestor aliases, reject skipped/exported duplicate report
paths; observed six focused tests passed, 24 existing Run 20 tests (22 passed,
2 skipped), five scanner tests passed. Add actual grant revocation and no-output-
overwrite checks to combined qualification, and exact receipt source revision
assertion. Final descendant retested the actual native workflow (see below). No package,
ordinary browser, hardware or strict NIST recovery gate promotion.


## Final exact candidate verification (21 December 2026)

Runtime commit [a73a1a85ee0819352931ffc7c81ff2289f9891b8](https://github.com/ManethonSega/Xel-USB-Importer/commit/a73a1a85ee0819352931ffc7c81ff2289f9891b8).
[Hosted run 50879283199](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50879283199),
[job 157046351867](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50879283199/job/157046351867):
**success, all steps passed**. [Evidence artifact 17471498883](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50879283199/artifacts/17471498883);
archive SHA-256 `77eb0895679e3d735ea05dac2910b27b65b4658857d3df7c29c270cccd1ee348`.
Actual independent TSK DFTT required cases 11/11 exact, three known fragmented
diagnostics; independent repaired Unearth kernel-journal qualification passed
nine cases. Actual combined worker and writer results:

| Control | Journal deletion | Overwritten free blocks |
| --- | --- | --- |
| TSK allocated anchor matches known original | Yes | Yes |
| Standalone Unearth output equals combined output | Yes | Yes |
| Output equals known deleted original (8,192 B) | Yes | No |
| Report class | Unverified ext4 named candidate | Unverified ext4 named candidate |
| Source SHA-256 unchanged | Yes | Yes |
| Existing destination overwrite refused | Yes | Yes |
| Revoked grant refused | Yes | Yes |

Journal image SHA-256 `3d0b333c5fb4a8e17506eb4ed0cd8b79bed242ef87ca17eae63757592049037a`;
overwritten control image SHA-256 `bf539579090b422e03c975037e2cf0b6ae81e9e944bed32ed9e7ef6020f82ea6`.
Output digests remain the same as the first successful result above.
Combined test also checks the receipt's exact source revision.
Original independent NIST and overwrite benchmark still exits 2, its deliberately
negative recovery classification was retained and verified; the NIST Botein.txt
file was not recovered. A green workflow must not be interpreted as a green
strict original-recovery gate.

Final full local regression on workspace-backed TMPDIR: 376 tests completed,
372 passed, four skipped, zero failures, exit 0. Two skipped Unix socket tests
were executor restricted; two skipped native TSK tests lacked the actual reader
in that particular full local regression (actual native focused hosted results
are separate evidence). No ordinary installed browser or independent offline
archive reload, full bundle/SBOM, physical media or strict NIST recovery
qualification in this work. The optional experimental candidate remains off by
default, limited to supported saved-image cases. Qualified active and main
are unchanged. No F/E/H status promotion or Run 21 advancement.

 
## User-authorized fixes: NIST missing map and large saved-image streaming

Previous exact runtime a73a1a8 kept two known limitations. Follow-up candidate
uses pinned fork [f2616b8f606c6bfba9c1479b0724850cf38877fe](https://github.com/ManethonSega/Unearth/commit/f2616b8f606c6bfba9c1479b0724850cf38877fe),
on its isolated xel/missing-map-broker branch, not main. The previous assumptions
and caps above are historical for a73a1a8.

- Independent exact NIST image diagnostic: live directory slack includes
  Botein.txt at inode 13; live and only descriptor-referenced journal inode
  have generation 406633874, zero size and empty extent map. No metadata-backed
  historical recovery is possible from those records. The actual free block
  contains the basename more than once. Added explicit generic content
  correlation for missing-map text names on clean non-bigalloc ext4 volumes
  <=512 MiB, up to 16 missing names. A unique padded text free block provides
  a candidate whose name and length are inferred, not proof of original data.
  No corpus-specific strings, offsets or hashes in recovery code.
- Local actual fork standalone NIST candidate exact 712 bytes, digest
  ff736588517912e854040ac0616ffe966f6cb915fc1fce5247579ac3e6f7d2db;
  source unchanged; duplicate, allocated and erased controls refused. Original
  metadata-only benchmark is retained, not redefined; overwrite-negative
  strict original gate remains separate.
- Remove whole-image 128 MiB restriction for Unearth only: use existing
  VerifiedImage manifest and independent TSK slice on larger images up to
  the existing 4 TiB catalog ceiling. No original file/device FD or path reaches
  Unearth. Pass a private socket on stdin, safe Rust AsFd duplication, relative
  <=1 MiB requests, parent verifies each catalog chunk and checks authorization.
  Aggregate 1 GiB read, 1 million request, 90s wall, 60s CPU, 768 MiB address
  space and existing 16 MiB output/512 file/256 MiB private tmpfs bounds remain.
  PhotoRec and TestDisk retain their original bounds. Correlation is limited
  to small volumes independently of the metadata streaming range.
- Actual local Rust supervised broker from the complete 1,073,742,336 byte
  NIST image, partition 333,432,832 bytes, returned the same exact candidate;
  source SHA unchanged. This direct local worker test did not use the installed
  Landlock stage. Eight focused tests passed including real private socket
  requests, cross-boundary/oversize/short request refusal, candidate method,
  existing writer and large preflight. Final full local and actual hosted
  confined qualification pending.
- Independent review: fixed ambiguity before filters, including size and name,
  optimized common checks and replaced unsafe FD adoption with safe stdin
  clone, preserving fork unsafe-free policy. Second-model critical protection
  review: preserve reaping on post-launch close/attach failures, separate
  inferred candidate method, deletion unknown, receipt/UI method; actual
  supervised socket exact/truncation/bounds/revocation controls passed.
- New qualification runs original NIST independent benchmark and separate
  actual content-correlation positives/negatives plus the full 1 GiB NIST
  image through queued catalog, actual TSK-selected extent, confined broker,
  verified candidate writer and source SHA. No production, hardware, standalone
  offline/browser, full strict original recovery or 4 TiB physical claims.
  Experimental opt-in remains required. No numbered run or timer.

Skills applied: using-agent-skills, context/planning, constraint/spec definition
and source-driven inspection of exact fork and existing VerifiedImage; systematic
debugging and test-driven RED on missing mode and 129 MiB verified stream;
incremental implementation, security and doubt-driven independent reviews,
code simplification, git workflow, documentation/ADR, focused CI and
verification-before-completion. No new dependencies or permissions.

 
### Corrective follow-up on the same candidate

Initial fork f2616b8: actual independent NIST and journal job 50882822435
passed; general CI 50882822429 failed Clippy's manual-is-multiple-of warning.
MSRV 1.89 and local Clippy passed after the same validation was written using
is_multiple_of, commit e7e8044. The first Xel hosted workflow 50883106379
passed TSK, nine independent journal and both actual combined small-image
controls, and independent NIST correlation and duplicate/allocated/erased
controls. Its large-image test refused the archive before performing recovery
because of a one-digit typo in the pinned test hash. Corrected to independently
verified 1f98fc96dfc8fe8ae53f51be391f47fcb08065d9f94aafbaa9d6d479382b0cea.
Local full Xel regression: 378 executed, 374 passed, four environment-dependent
skips, zero failures. Initial full local Rust regression 555 passed, zero
failed/ignored. Local actual catalog/TSK/broker/writer path then reached the
90-second broker deadline during uncached journal access (no candidates
published); sequential 1 KiB reads incurred repeated DB checks.

Final pinned fork [42531215e68450bb10534649e7713d43fcafa2f8](https://github.com/ManethonSega/Unearth/commit/42531215e68450bb10534649e7713d43fcafa2f8)
adds a single 64 KiB verified relative page with exact tail and cross-page
handling, failure invalidation, >=64 KiB direct bypass and unchanged worker
deadline. Independent second-model safety review of the cache: charge actual
bytes, independently monitor authorization, check final source, never treat
50ms selector interval as a guaranteed revocation deadline. Unit test passed.
Local actual cached flow and exact hosted combined requalification required.
No default activation or strict original metadata gate promotion.

Local cached retest: actual queued catalog, pinned-data TSK extent, actual Rust
byte broker and scoped writer completed for the full NIST 1,073,742,336-byte
image; source SHA-256 855e7dfdc3a807beae3dadd519243f1c047d9a7bd2c08a4e70e7a8eda8f75901
unchanged; candidate exact 712 bytes and content-correlated method/deletion
unknown in receipt. Broker 3,808 requests, 322,058,240 transferred bytes,
37.394 seconds, same bounds. Local lab replaced only the installed confinement/
manifest check with a test harness using real Rust and TSK; its Python module
had the previous revision constant loaded at launch, so this is not exact
pinned installed evidence. Final hosted test must verify exact pin and
confinement. Local final cache unit, Rust 1.89 all-target check and Clippy pass.

### Exact hosted qualification (21 December 2026)

- Fork runtime `42531215e68450bb10534649e7713d43fcafa2f8`: [full hosted Rust CI](https://github.com/ManethonSega/Unearth/actions/runs/50884052583) and [independent kernel-journal and NIST qualification](https://github.com/ManethonSega/Unearth/actions/runs/50884052627) passed every step. Final local fork: 556 tests passed, zero failed/ignored; Rust 1.89 and Clippy passed.
- Xel runtime `8936a61549098c02138ccd2d0569fe08edd4f3bd`: [exact hosted integration](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50884358198), job 157063939332, all steps passed, including independent TSK/adapter and actual repaired-fork journal controls, actual confined standalone and combined kernel-journal/overwritten controls, full NIST saved-image catalog and verified writer, and independent content-correlated positive/negative controls. [Retained artifact](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50884358198/artifacts/17473982377) SHA-256 `9eb27a4806387cf704cf6dfcdfbf9532107be619a3c254ac6d92fb1206fd7f1d`.
- Actual combined NIST image 1,073,742,336 bytes, TSK volume-03. Exported Botein.txt exactly 712 bytes, SHA-256 `ff736588517912e854040ac0616ffe966f6cb915fc1fce5247579ac3e6f7d2db`; independently matches the original, source SHA unchanged, report explicitly unverified ext4 content-correlated candidate; deletion status unknown. Duplicate, allocated and erased controls refused. Existing output and revoked grants refused in both combined small-image controls. Overwritten content was correctly **not** represented as proven original; its SHA did not match ground truth.
- Original strict metadata-only benchmark still exits 2: missing-map metadata is not reconstructed and overwritten named candidates are not all eliminated. The new fallback is explicitly inferred, not proof of original identity, deletion, length or integrity.
- 128 MiB input ceiling replaced for this experimental Unearth path with catalog-backed streaming up to existing 4 TiB design ceiling; tested actual complete 1.074 GB image, not 4 TiB. Per execution: aggregate broker reads 1 GiB / 1 million requests; 90 s wall, 60 s CPU, 768 MiB address space, 16 MiB output / 512 candidates. Text correlation remains narrow (clean non-bigalloc ext4 <=512 MiB selected volume, at most 16 missing names, unique free block with repeated basename). PhotoRec/TestDisk bounds unchanged.
- Local Xel regression 374 passed, four skipped, zero failures before final cache/pin and archive-hash corrections; eight focused tests rerun on final pin. Exact hosted combined workflow is green. This is focused qualification, **not** full installed/offline/browser/hardware qualification, strict original-recovery acceptance or 4 TiB throughput evidence. Both main branches and qualified Xel active remain unchanged; no production enablement, F/E/H upgrade, Run 21 or timer.

### Latest qualified main contract update (21 December 2026)

Sega authorized repinning the existing integration branch and independent/combined retests, no timer or promotion. Fork code pin [a8e08581c069f35e4e2e3456d4f5be590b5c37df](https://github.com/ManethonSega/Unearth/commit/a8e08581c069f35e4e2e3456d4f5be590b5c37df) passed [full fork CI](https://github.com/ManethonSega/Unearth/actions/runs/50896526778) and [ext4 qualification](https://github.com/ManethonSega/Unearth/actions/runs/50896526773). Main head 4c41f10 is docs-only relative to that pin. The earlier pin remains historical.

Contract: default Unearth only reports ordinary ext4 metadata candidates (empty digest, no exported file); report-only count is separate from selectable payloads. Pinned fork may emit logical zeros for fully unwritten extents; Xel independently checks that default metadata payloads are all zero, but cannot independently prove extent provenance. Explicit operator inspection opt-in can emit overwritten bytes, never as proven originals. The operator may supply up to 16 independent relative PATH:SIZE:SHA256 text references (1..65536 bytes, actual single-block and 512 MiB selected-volume correlation limits). Xel independently verifies the exact path, size and digest of each exported correlated payload; no reference means no correlated export. References are arguments to the private worker, never file paths to open. They can be visible in process arguments to a privileged/local process observer; private process visibility must be addressed before production adoption. Reference authenticity is not established by the app. No new privileges, dependencies, resource limits or schema changes.

Set options before the first search; saved search is immutable even if it has no exports. Active/persisted options are bound to a SHA-256 policy fingerprint, pin, candidate ID, selection, and receipt. A changed policy/revision is refused rather than silently replacing retained history. Explicit inspection and reference count appear in scan status; receipt includes inspection choice and policy fingerprint. New options are experimental, not packaged or enabled in production. No direct source/raw device use. Preserve existing grant, chunk verification, writer and release contracts.

RED: adapter test rejected report-only rows and had no way to bind reference results. GREEN: focused tests include report-only, stray artifacts, wrong/missing/duplicate references, no unrequested metadata bytes, opt-in and policy mismatch, stale revision, verified broker and existing writer. Actual local fork release build and Rust suite completed; independent NIST extracted partition returned exact 712 bytes and refused duplicate/allocated/erased. Local full Xel and exact hosted independent/combined results are recorded separately after completion. Hosted workflow now checks full Rust suite, independent TSK, kernel-journal and content-correlation fixtures, default report-only and explicitly opted-in combined intact/overwrite paths with verified writer plus complete NIST image with independent reference. The strict original benchmark remains negative (exit 2) with the default overwrite gate passing and the positive gate failing. No claim of multi-TiB performance, physical qualification, installed/offline/browser acceptance or production promotion.

Skills: using-agent-skills; source-driven comparison of current qualified fork CLI/report and code (PR #6); focused test-driven regression; bounded security and independent & second-model safety reviews; scope and git workflow; CI/verification and documentation. No numbered successor or timer.

Local exact-candidate results: the locally reconstructed fork checkout used the 30 changed paths from the qualified main tree, each checked against its Git blob SHA, and the already qualified previous source snapshot. Rust 1.89 offline locked release build passed; local test runner reported 556 passed including doctest, zero failed/ignored. The fresh NIST partition test passed exact reference and all three negative controls. The generated-image and true kernel fixture harnesses require mkfs.ext4/docker unavailable to the local executor; actual hosted tests provide their evidence. Independent local actual TSK DFTT-6 FAT and DFTT-7 NTFS: 11 exact outputs, three known FAT diagnostic differences retained; source hashes unchanged and stale-orphan refusal passed. Final full local Xel suite 381 executed, 377 passed, four environment-dependent skips, zero failures using a workspace TMPDIR. Earlier run on 701 MiB /tmp hit the existing free-space floor; same single test passed on workspace storage, then the full suite passed, no safety threshold changed. Eleven focused adapter tests, compileall, Node syntax, pip check, authenticated API option forwarding and strict boolean/unknown-key refusal passed. Review fixes included explicit option equality across cache/selection, separate non-carve views, byte-budget limit, revalidation in parser/cache/payload reader, and receipt policy.

Same full NIST local saved-image file lab and real Rust broker/TSK/verified writer: exact 712 B SHA-256 ff736588517912e854040ac0616ffe966f6cb915fc1fce5247579ac3e6f7d2db, full image SHA unchanged. 218 broker reads, 86,782,976 transferred bytes, 2.790 s native worker vs earlier 3,808 requests, 322,058,240 bytes, 37.394 s. Lab bypassed installed confinement/identity only, not a hosted sandbox pass or whole workflow timing. Report-only metadata inspection bytes withheld by default; prior strict metadata positive gate remains impossible for missing-map original without references. Large-image cached exports are historical SHA-bound scan bytes; they do not fully rehash all original source chunks again on export. Full current-source revalidation for a same-inode same-size image changed after scan is a separate release-gate concern; no production claim.

Exact hosted integration PASS, runtime commit `256b4a7d25949b369342e471efb17618c1bf5a85`:
[workflow 50899741021](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50899741021),
job 157116865383, **all steps successful**. Exact locked full Rust tests/build, actual independent TSK metadata/adapter, 11 kernel-journal cases, 10 generated correlation tests, and confined standalone/combined verification all passed. Default intact-journal and overwritten cases each reported one metadata candidate and exported zero bytes in both standalone and combined; source unchanged and revoked grants denied. Explicit inspection of intact and overwritten cases exported through verified writer; intact SHA matched, overwritten SHA differed as expected, both unverified, existing output and revoked grants refused. Full 1,073,742,336 B NIST image, TSK volume-03, actual confined broker, exact Botein.txt 712 B with matching independent reference, source SHA unchanged, inspection false; policy bound to receipt. Duplicate/allocated/erased controls passed. Original strict benchmark exit 2 intentionally retained, reporting **PASS**, overwrite gate **PASS**, positive metadata-only gate **FAIL**, adoption-qualified false. [Retained evidence artifact](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50899741021/artifacts/17481540729), SHA-256 `dec58f343cc9dbe9142c3cb9165010dece002cfdd288b26ef950e410400d8a69`. All previous release limitations remain, including 4 TiB design ceiling versus tested 1.074 GB, 512 MiB selected-volume correlation ceiling, immutable one-search history, unverified inspection, private process visibility, cached historical bytes versus full source revalidation, and production/offline/browser/hardware qualification. No active/main promotion, no timer or successor run.


## Standalone adoption candidate (22 December 2026)

The latest fork main is `4c41f10a3f9b9ce55231dd9798ab729ab9d17d36` (documentation only relative to the qualified implementation `a8e08581c069f35e4e2e3456d4f5be590b5c37df`). Keep the latter immutable runtime pin. The exact focused workflow 50899741021 is the prior baseline, not evidence that the standalone adoption candidate already passed.

### Package and safety procedure

1. Build on a trusted development runner with `deployment/standalone/build_bundle.sh`. Resolve the Python and Rust 1.89 Bookworm builder images to digests. Fetch the exact fork commit and locked Cargo dependencies at build time; compile offline; include the executable at `/usr/bin/unearth`, root-owned binary and provenance manifests, Cargo.lock, dependency metadata and available license notices. The inventory includes lock-resolved Rust components (not necessarily installed or linked); it is not legal clearance.
2. Run the existing strict package and independent clean-runner reload gates. The package uses the checksum-pinned [NIST CFReDS DFR-01 ext test archive](https://cfreds-archive.nist.gov/dfr-images/dfr-01-ext.dd.bz2) (test-only source, compressed SHA-256 `1f98fc96dfc8fe8ae53f51be391f47fcb08065d9f94aafbaa9d6d479382b0cea`) for the actual combined TSK/Unearth saved-image test with no network, host mounts/devices, added capabilities or relaxed security profile. The exact source and output digests must match; a changed same-size source after scan must be refused before destination creation. Full Python/browser and virtual lab qualification are still required.
3. Default runtime remains OFF. In a disposable, trusted private guest only, explicitly set `XEL_EXPERIMENTAL_UNEARTH=1` for the importer service and provide the bounded private `/run/xel-recovery` tmpfs (size 256 MiB, 2048 inodes, owner UID/GID 10001, mode 0700, noexec/nosuid/nodev). The C/D+/demo templates and generated guest compose provide this staging; do not activate physical/mass storage or change grants. Do not mount the host PID namespace or use a shared guest; independent reference arguments are visible to privileged guest-host observers.
4. Register the authorized, complete regular saved image; verify its checksum, then browse the TSK volume. Start the experimental ext4 search with default report-only metadata policy. Optionally enter independently known relative path, byte length and SHA-256 for narrow text correlation; only exact independent content matches are candidates. Opt-in inspection exposes unverified bytes that may be overwritten, never original recovery. Select candidates and publish only to a new authorized destination. Receipt binds method, source revision, policy and actual copied hash; not deletion history.
5. Cached candidates from large saved images are now rehashed against every trusted chunk and the complete catalog SHA-256 before any destination is created; check opened descriptor identity at output publication and retain the final digest check. Large cached candidate preview is intentionally refused until a nonblocking equivalent verification path exists. Existing histories are retained, never silently reinterpreted. As with other verified copy workflows, concurrent external mutation after publication has residual risk; a failed final digest or grant check leaves retained, interrupted output, not a success receipt.

Independent review identified the package/guest stage, exact Rust provenance, license inventory and cached source-verification gaps; second-model safety review required pre-publication whole-image revalidation and explicit private-guest reference privacy limitations. Focused regression covers exact manifest gates and changed unread chunks. Uploaded candidate and hosted qualification are separate steps. No timer or hardware operation.

### Gates that must not be reclassified

The original independent metadata-only NIST positive gate remains FAIL (exit 2); overwrite gate PASS; default report-only candidates are not recoveries. Exact reference-backed recovery is a different, narrower feature. The design supports bounded verified reads up to 4 TiB, not fully qualified multi-TiB performance; the actual tested saved image is 1.074 GB. Package build/reload and feature-specific browser proof must be checked on the new exact commit. The candidate also adds host-wired live HTTPS desktop/mobile Unearth search checks, distinct from installed artifact UI proof. NIST CFReDS [test data attribution](https://cfreds-archive.nist.gov/dfr-test-images.html) and [NIST copyright/disclaimer](https://www.nist.gov/copyrights-disclaimers) are recorded in the package inventory. No production/main/active promotion; both physical methods remain unqualified. Keep original F/E/H acceptance and prior evidence intact.

Local reconstructed integration workspace: 382 tests executed, 378 passed, four environment-dependent skips, zero failures; 12 focused repaired-fork and current-image tests passed. Python and shell syntax checks passed. Independent and second-model reviews found no critical bypass in the new pre-publication check. Docker and the actual hosted NIST / browser / bundle tasks are not available locally; await exact hosted evidence rather than treating local results as installed verification.


First hosted package attempt [50993299771](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993299771) on `7a70222628fb2035f8bd5abdcb9981827e1d5b89` stopped at the NIST corpus acquisition step with HTTP 403 (Python urllib), before runtime completion. Correct the build-time acquisition to the same curl method used by the independent benchmark, preserving the exact compressed hash, byte bound and no-runtime-network policy. No package pass on the first attempt.


First exact adoption integration run [50993290039](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993290039), commit `7a70222628fb2035f8bd5abdcb9981827e1d5b89`: independent locked Rust/TSK, kernel journal, pinned archive, all four combined intact/overwrite default/inspection controls, reference-backed full NIST output and saved-image mutation refusal passed. The log explicitly recorded `LARGE_CACHE_MUTATION_REFUSED before destination creation`, exact 712 B Botein.txt and unchanged source digest. Independent original benchmark retained its negative positive-metadata gate. The new browser harness timed out filling the hidden registration form; corrected by opening the same Register an existing raw image details control as the established browser suite. No runtime safety change or claim of browser pass from this run.


### Verified adoption candidate evidence (22 December 2026)

- Runtime/build candidate `603cc80e064db8cbd63d3fd2bc6e48acbefa41b3`, [standalone workflow 50993626484](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993626484), job 157429777608: PASS actual digest-resolved Rust Bookworm build, locked offline Rust compilation, package license inventory and tool manifest, installed strict no-network NIST test and full package checks, static D+ disposable mapping. NIST output exact; changed unread source refused before destination creation. [Development bundle](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993626484/artifacts/17520356203), artifact SHA-256 `82675d0347d863550b6b3edf438d26b4eb6ff9815f20162205241d7e0290ef88`; [build evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993626484/artifacts/17519827418). The bundle is development-only, not production release.
- [Virtual lab 50993626693](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993626693): 3/3 jobs PASS, including virtual USB, ZFS/SMB and scoped CIFS application laboratory, not physical hardware.
- Test/documentation-only descendant `86a2077ff85f6e4160434a680a32d89d9f8fa880` has the same runtime/build files. [Exact independent/combined workflow 50994225419](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50994225419): PASS all steps, 556 Rust tests, independent TSK and kernel-journal tests, four combined default/inspection intact/overwritten controls, exact reference-backed 712 B Botein.txt across 1,073,742,336 B saved image with unchanged source digest, changed-cache refusal before destination creation and actual HTTPS desktop 1280x900/mobile 390x844 search controls with no external browser requests. [Evidence/screenshots](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50994225419/artifacts/17519468300). The hosted browser used the exact installed host-side fork/TSK and Xel source application, not the reloaded OCI artifact.
- Strict independent original benchmark retained exit 2: original metadata-only positive gate FAIL, overwrite negative gate PASS, adoption-qualified false. Reference-backed candidate functionality is not general original metadata recovery. No change to acceptance conditions.
- Standalone regression initial attempt passed unit/API/contracts and earlier checks but failed in the pre-existing reviewed imaging CIFS lab at fresh exact retained image review renewal. Independent archive reload was skipped by dependency gating. Unchanged failed regression job retry requested, with no safety relaxation. Report actual retry and reload before treating this as fully qualified.

Actual skills used: using-agent-skills, source-driven development against the exact fork and runtime, CI/CD and automation, verification-before-completion, focused test-driven regression, independent code and second-model safety reviews. This is completion work within Run 20, not a new numbered run or automatic schedule.

## Latest qualified Unearth main re-pin (22 December 2026)

Sega requested adoption and independent/combined retests, with the Run 19+ verification cadence and no timer. Base Xel integration work `850e092`; exact new source [eaf4ab743142a1eaf8ec89fc6771d4b51aae9210](https://github.com/ManethonSega/Unearth/commit/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210) (previous `a8e08581c069f35e4e2e3456d4f5be590b5c37df`). PR #16 merge `6d2efb2` and current main differ only in README/FORK_STATUS. Fork post-merge results: 575 instrumented Linux Rust tests, 577 stable Windows tests and 28 Rust 1.89 imaging tests; all four workflows successful, Codecov upload rejected and release publish skipped. [Fork evidence](https://github.com/ManethonSega/Unearth/blob/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210/FORK_STATUS.md#verification-on-main).

Implementation: update all exact revision checks in adapter, OCI builder/provenance and independent CI checkout/provenance. Keep the existing TSK engine, GNU ddrescue, explicit opt-in, broker and confinement, resource limits, report parsing and verified writer. No new raw device access, source permissions, imaging backend or schema. The added fork imaging/Windows capabilities are not Xel capabilities merely because the executable was updated. Prior cached search/export policy includes the old revision and must not be used as if produced by the new binary.

Focused local evidence: Rust 1.89 locked offline release build succeeded; 12 adapter tests passed, including new former-pin rejection. Local independent DFTT TSK (existing extracted native tools) reproduced 11 exact required outputs, three documented fragmented FAT diagnostic differences, source hashes unchanged. The full dedicated stage cannot be mounted in this unprivileged workspace; hosted checks preserve the actual confinement/fixture contract. Local all-target dependency license inventory needs additional cached Windows/target dependencies; hosted builder fetches the complete lock at build time as before. No safety gate bypass.

Verification cadence: one candidate push runs the existing standalone (including independent offline reload), virtual lab and dedicated integration workflow; the latter now triggers on the existing adoption candidate rather than routine work pushes. Review focused on pin consistency, unchanged fixed undelete arguments and sandbox/authority, previous revision fail-closed, and unchanged ext4/broker interfaces. No second-model review for the pin-only adapter update; no permissions, writer, or image-map protection logic altered. Skills applied: using-agent-skills for scope, source-driven development against exact fork diff, code-review-and-quality for consolidated compatibility and safety review, git workflow for preserved base, CI/CD for candidate-only verification and verification-before-completion for evidence. ### Exact hosted integration result

Xel commit [`0fa54cd`](https://github.com/ManethonSega/Xel-USB-Importer/commit/0fa54cd95b05533b86843842c8b126857ee3a7c4), [workflow 51070257082](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257082), [job 157688726923](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257082/job/157688726923), [evidence artifact 17550464539](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257082/artifacts/17550464539): all steps completed successfully. 576 Rust tests passed, zero failed/ignored; independent TSK and 12 adapter tests passed; 11 kernel-journal cases and 10 correlation cases. Four actual combined cases (default report-only and explicit inspection, both intact and overwritten) passed; independent TSK allocated anchor and verified export bytes matched their expected payloads, default withheld unverified exports, inspection of overwritten bytes was explicitly unverified and differed from known original. Sources unchanged, existing destination refused, revoked grants denied. Full pinned 1,073,742,336-byte NIST image produced an exact 712-byte reference-backed candidate (SHA-256 `ff736588517912e854040ac0616ffe966f6cb915fc1fce5247579ac3e6f7d2db`), source unchanged, mutation outside scanned range denied before creating destination; desktop 1280x900 and mobile 390x844 actual search UI passed. Original metadata-only positive gate remains false (exit 2), overwrite negative gate true, duplicate/allocated/erased controls passed. Additional local recovery regression 22 passed and two initially skipped for missing native tools; those two were rerun with the extracted TSK tools and both passed. The locally unavailable Docker/kernel mount checks were performed on the hosted runner. No full production qualification, no promotion, no next run.

Broader qualification checkpoint (22 December 2026): [Broader standalone regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257210/job/157688726800): all 382 Python tests passed, then the existing reviewed-imaging renewal check failed closed in the loopback CIFS lab (`Fresh exact independent retained image review required`). The previous package candidate ultimately passed its regression/build/reload on retry ([50993626484](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993626484)); the renewal code and harness are unchanged by this repin. The build passed. The [unchanged retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257210/attempts/2) passed regression and offline reload. See [the subsequent correction](RUN_20_ACCEPTANCE.md). [Virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257036): 3/3 jobs passed (actual guest virtual USB, ZFS/SMB, CIFS). No retry loop or scope expansion; no qualified active/main promotion.
