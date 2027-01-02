## Run 23H-R6 | In qualification

Keep the [40 requirements and remaining checks](../docs/RUN_23H_R6.md) with the [32 R5 checks](../docs/R5_CHECKS.md). Preserve C, standalone D+ and both Combined routes. Finish unresolved engine, interruption, upgrade and control coverage against the packaged runtime. Keep the parent open while a required scenario is unverified. No automatic successor or physical deployment.

## R5 recovery follow-up | 2 January 2027

[Recovery corrections and evidence](../docs/R5_RECOVERY_FIXES.md). Keep bounded PhotoRec batches, replay without duplicate exports, a single Performance form and named Unearth checks for supported saved volumes in C, D+ and Combined. Preserve earlier evidence within its original scope. Track packaged verification separately. Also verify full picture previews, reversible clearing of the current list, native files above the old byte thresholds, cross-window matches, and retention of named scans and exports.

## Run 23H-R | 31 December 2026

[Repair register and results](../docs/RUN_23H_R.md) · [Acceptance criteria](../docs/RUN_23H_R_PLAN.md) · [Operator guide](../docs/TRUENAS.md)

Keep the 23 repair IDs separate from the [44 product requirements and earlier tasks](../docs/RUN_23H_RESULTS.md). Continue to test C and D+ separately. Preserve option 6, saved state, private destinations, direct access, read-only media and the controls for both methods. Track unresolved evidence in the repair register. Hybrid ownership is deferred. Hardware testing is outside the operator workflow.

## Earlier scope | Run 23H revision 2

[Run 23H delivery audit, tasks 01 to 16, F01 to F44 and open points](../docs/RUN_23H_RESULTS.md). This register supersedes earlier completion statements for the two managed TrueNAS methods. No Run 24 work was started.

[Requested behavior, F01 to F44 and two workflows](../docs/RUN_23H.md) supersedes older instructions about runtime qualification, sign-in, fixed ceilings and repeated testing. Both C and D+ must work. H01 to H12 remain unperformed, outside the software run. Preserve automatic read-only enforcement, disk exclusions, independent verification and user data. Earlier records follow for provenance.

## Run 23G | Managed Option C after installation

[Installer and updater](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733873/artifacts/18310112864) · [Setup](../docs/TRUENAS.md) · [Test record](../docs/RUN_23G_MANAGED.md)

All 845 hosted regression tests passed. The managed guest passed four boot scenarios, including two virtual USB drives with retained state and with a fresh installation. Next, verify exclusive ownership, read-only hotplug, a two-drive import and a real destination on the Lenovo with expendable media. No hardware sign-off for C or D+. Earlier attachments and test claims below are historical.

## Run 23G | Unified TrueNAS installation

[One installer](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/artifacts/18288775667) · [Setup](../docs/TRUENAS.md) · [Verification and retries](../docs/RUN_23G_DHCP.md) · [Two setup cases](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52865443603/job/163657376442)

All nine jobs passed on [d14489a](https://github.com/ManethonSega/Xel-USB-Importer/commit/d14489ace4d3579979834a502d17c12e41545a2e) after two retries. The standard command handles first setup and existing partial installations. The guest booted through an initially empty Linux bridge. Live TrueNAS setup, physical USB protection and hardware qualification remain open.

## Run 23G | Private bridge startup correction

[One standard installer](../docs/TRUENAS.md) · [Verification](../docs/RUN_23G_DHCP.md) · [Hosted test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52858855637/job/163634936200)

The original DHCP installer stopped at private network setup. The corrected manager accepts an enabled empty bridge before the guest attaches. Lost replies and network rollback were tested. Live installation and physical verification remain open.

## Run 23G correction | Automatic network addresses

[Installation](../docs/TRUENAS.md) · [Verification](../docs/RUN_23G_DHCP.md)

Implemented automatic and configured private IPv4 support on the same adapter. [Tested ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304999/artifacts/18277338815). [All nine jobs triggered on 4b5d424 passed](https://github.com/ManethonSega/Xel-USB-Importer/commit/4b5d4240fb334959949523e257edd26f9bf927a2), including 842 regression tests, 11 setup scenarios, an address change during an authenticated session and a second boot. Live TrueNAS networking, local name resolution and physical USB protection still need verification on the target server.

## Run 23G | Earlier fixed-address build

[Installation](../docs/TRUENAS.md) · [Twelve tasks and evidence](../docs/RUN_23G.md) · [Portal](../docs/screenshots/run23g/ready-1140.png)

The development installer is built from main. First start and restart run without an import destination. [All 19 jobs passed](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557173) on [9e302c0](https://github.com/ManethonSega/Xel-USB-Importer/commit/9e302c00c5a093fb4714e3bfbcde530fa6ba352e), including 842 regression tests, seven management scenarios and two boots with HTTPS sign-in. See the run record for links to all seven workflows. A live TrueNAS installation, physical assignment, reset, read-only and transfer checks remain outstanding. Keep original media disconnected. No release, live deployment or automatic successor.

## Run UI | C, D+, W and L

[Run UI evidence](../docs/RUN_UI.md) · [Screenshots](../docs/screenshots/run-ui/README.md) · [Regression run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52356134739)

[Main now includes Run UI](https://github.com/ManethonSega/Xel-USB-Importer/commit/a26daf89aeae7e073748bb2eec89d8f9bcddaf99) for all four options and the portable Windows build. The merge passed all 17 jobs, including 842 regression tests with no skips. The [workflow maintenance notes](../docs/RUN_UI.md#github-actions-maintenance) cover the switch to Node.js 24. Physical qualification and release decisions remain separate.

## Run W/L desktop branch

[Plan](../docs/RUN_W.md) · [Evidence](../docs/evidence/run-w/STATUS.md)

The Windows and Linux desktop run is in progress. The opt-in protected-source helpers and integrated direct block workflows are implemented, and both hosted virtual-device journeys passed. Remaining gates include native USB connection and administrator-service installation qualification, target physical hardware, damaged-media imaging, NAS use, complete parity and release packaging. No C or D+ requirements have been closed or changed by this branch.

## Remaining work after Run 22.5

[Run 23 checklist](#run-23-standalone-installation-dependency-qualification-and-migration) · [Run 24 checklist](#run-24-physical-lenovotruenas-qualification) · [Acceptance rules](../docs/RUN_EXECUTION_PROTOCOL.md#private-server-acceptance-after-run-225)
**Run 23F.** [Two-drive imports, direct scans, interrupted transfers and software decision](../docs/evidence/run23/run23f.md).

**Prior verification.** [Archive, setup, handover and interrupted imports](../docs/evidence/run23/installation.md) cover both methods. Preserve the [earlier package hashes](../docs/evidence/run23/receipt-addf317.json), previous failures and [remaining distributor records](../docs/evidence/run23/applicability.md).


[Run 23 software acceptance](../docs/evidence/run23/release.md) closes T01 through T08. The hardware checks remain separate. C and D+ each have 0 of 12 physical checks performed. Keep original media disconnected.

## Run 22.5 automatic continuation, 27 December 2026

[Implementation and qualification record](../docs/evidence/run22-5/automatic-continuation.md) · Baseline `6ad0ee8` · Tested implementation `f7f6034`

- [x] Record per-volume content before publication and reuse only verified output. Cover complete, partial and untouched volumes, two interruptions and altered data.
- [x] Reuse one operator decision under a fresh job-specific authorization in C and D+. Exercise stop, cancellation, revocation and release checks. Keep imaging separate and D+ disabled by default.
- [x] Exercise the ordinary HTTPS service, browser, virtual USB, SMB, package and independent reload. Record the review findings and test results. Preserve the previous package receipt.
- [x] Check branch ancestry and include all feature history in main. Preserve the physical test gates and leave Run 23 unstarted.

## Run 22.5 implementation checklist

**Run 22.5, 26 December 2026.** 16/16 implementation tasks accepted (T01 through T16). [Final evidence and limits](../docs/evidence/run22-5/private-server.md). C and D+ passed the software and disposable-lab gate at [6345d24](https://github.com/ManethonSega/Xel-USB-Importer/tree/6345d24b4e4c1516bb636abcdfe9e0e47847985a). Both offline builds passed independent reload. Run 23 has not started. Physical hardware and original media remain unapproved.


[Detailed design](../docs/RUN_22_5.md) · [Dependencies and proof per task](../docs/RUN_22_5.md#ordered-implementation-work) · [Qualification](../docs/RUN_22_5.md#qualification-contract)

Execution started 24 December 2026 from plan commit `c02fc44`. Keep both deployment methods and all eight improvements in scope. The official Agent Skills source was loaded directly during continuation; see the [skills and remaining gates](../docs/evidence/run22-5/README.md#skills-and-remaining-gates). T01-T03 baseline/provenance checkpoint passed on 25 December 2026; later decisions are recorded in the current evidence above. Exact work `01abc73` [combined hosted focused regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51774624334/job/160059814126) passed 60/60 without skips. Later [exact hosted focused regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51782810379) passed 154/154 without skips, including 107 Run 22.5 plus 47 previous authority and review tests.

- [x] T01 Reproduce and profile the main benchmark timeout with the unchanged corpus and deadline. Hosted, local diagnostic and local scored failures are recorded with unchanged source hashes.
- [x] T02 Correct the measured bottleneck and demonstrate reliable verified TSK fallback. Broker bounds corrected, local regression and independent review passed. First corrected hosted four-trial benchmark passed, but native overlap test wrapper failed in build/regression; test-only correction `20eed52` independently reviewed PASS. Second hosted four trials passed, all candidate regression/build/virtual jobs passed. Independent offline reload passed; six exact candidate jobs passed and active created at `20eed52`.
- [x] T03 Pin both historical TrueNAS sources, establish license evidence, capture original behavior and track port diffs. Pristine-only intake; runtime adaptation remains a separate commit.
- [x] **Checkpoint** Baseline and upstream provenance documented.

- [x] T04 Bounded detection, filesystem decision table and unsupported states. See current evidence for the distinction between detection and installed copy support.
  - [x] Classification-only slice: normalize structured low-level evidence without choosing a driver. Tested with separate formatter-generated regular files, existing partition validation and a dirty-ext4 control.
  - [x] Opt-in bounded header evidence on the existing pinned reader, geometry reconciliation, explicit unknown health/cleanliness, controlled revocation and two immutable DFTT reference tests. Real formatter cross-checks added; unavailable on local runner.
  - [x] Pure proposed decision table and FAT16 read-only vfat profile; unknown SMART reported separately, no driver automatically authorized. Focused policy and importer tests passed.
  - [x] Independent full 4 MiB sealed test snapshot over C and D+ peer-checked fixture transports. Corrected zero-byte handshake expectation; hosted focused suite 24/24 passed, including real formatter matrix. Arbitrary-size runtime probing remains unqualified.
  - [x] Actual independent sfdisk GPT with ext4/exFAT volumes, exact bounded scopes and bad backup CRC rejection; combined hosted focused suite 31/31.
  - [x] FAT16/32 independently check both FAT reserved entries and clean/error flags; exFAT checks main/backup checksums and immutable fields, dirty/media-fail controls. Actual formatted images and isolated mounted import lab passed. NTFS non-root TSK hibernation parser independently tested exact absent/zero header and negative active/unknown/short header; sealed exact scope mounted lab passed. Live streaming remains open.
- [x] T05 Prove private read-only C mounting, source exclusivity, per-drive grants and cleanup.
  - [x] C guest authority selects the mounted worker from the paired review on explicit disposable ext4 opt-in. The service unit remains unqualified.
  - [x] Exploratory actual nested read-only loop mapping from pinned exclusive FD (512/4096 sectors), exact edges, write refusal, confirmed mapping cleanup and unchanged source on disposable hosted runner. No runtime grant or actual C/D+ mount acceptance.
  - [x] Exploratory actual private ext4 mount and scoped blkid on both sector sizes; read-only flags, unprivileged bytes, write refusal, initial namespace hidden, explicit cleanup and forced isolated child crash release passed. Runtime integration, actual C/D+ independence and service crash/revocation remain open.
  - [x] Actual private FAT16, FAT32, exFAT and NTFS mount feasibility at 512 bytes; ext4 512/4096 normal and crash gates repeated successfully. D+ host-visible mapping isolation and runtime authority remain open.
  - [x] Candidate ordinary C app/service profile admission, distinct paired one-use receipts, exact independent authority epoch/record and rewalked CIFS parent. Narrow adversarial review passed after companion-receipt, ancestry and malformed JSON regressions. Real guest USB and mounted-engine integration remain open.
  - [x] Actual standard C app HTTPS fixture full desktop, selected mobile and timed operator revocation, actual peer native reader and independent SMB bytes. Exact `74dc416` repeated 3/3; generated loop/guest guard, not ordinary mounted engine or real USB.
- [x] T06 Generalize D+ to independent device generations, multiple partitions and selective removal.
  - [x] Bounded retry after a competing loop claim passed a [hosted replay](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51976916861/job/160704282693). Fresh startup discovery separates a changed disk from loss of the host exclusion inventory. Installed hotplug integration remains open.
  - [x] A third reviewed import waited with reserved space while two independent read-only mounts were active. The server independently verified all outputs and all sources reopened exclusively.
  - [x] Two generated drives shared one HTTPS queue. Both mounts overlapped, with independent job and worker lifetimes.
  - [x] Atomic slot assignment, selective uncertain release and fresh-generation restart in the [two-worker lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51951458589). Installed host integration remains open.
  - [x] Controlled baseline: existing host add refuses a second distinct generation before mutation; singleton mapper would stop A to start B. Versioned independent journal/worker architecture proposed and approved for disposable lab implementation.
  - [x] Approved v2 independent generation control-plane model, strict identities/default-off, per-slot release and all-read revocation, five focused tests and 26 hotplug regressions passed. Actual host journal and independent workers remain open.
  - [x] Actual hosted two-source DAC/exclusivity feasibility, independent A release and uninterrupted B, cross-slot/write denial, unchanged hashes. No actual D+ authority integration.
  - [x] Durable private generation journal primitive: bounded, lock/fsync/atomic replacement, restart and exact acknowledgement, two focused tests passed. Host event and manager authentication still need integration.
  - [x] Exact partition-bearing requests now round-trip; known disk/partition events invalidate only the matching generation, uncertain events revoke all, and released generation replay is refused. Eight focused model tests and 26 existing hotplug tests passed. Actual authenticated runtime dispatch remains open.
  - [x] Actual private journal/controller and two capability-free independently mapped loop workers, exact distinct multi-LUN model, A release uncertainty preserves A and B continues, exact release ack, clean Disable/Enable fresh worker and unchanged source hashes. Actual host topology is modeled and ordinary host/manager/registry remains open.
  - [x] Corrected private journal missing-file fail-open and re-reservation of acknowledged generations. Explicit first-only initialization, atomic retirement tombstones and reserved teardown capacity passed independent narrow review (16 journal/controller tests). No normal host/manager deployment qualification.
- [x] T07 Prove the D+ mount broker, automatic scoped grants, persistent toggle and isolated cleanup. Separate narrow broker privilege approved for disposable lab only; ordinary host/manager/runtime grant integration remains open.
  - [x] Actual CAP_SYS_ADMIN-only broker, no-capability reader, independently verified private namespace/scoped mapping and unchanged originals; separate A revocation and B crash/release.
  - [x] Ordinary C busy rejection preserves a second exact one-use receipt, including concurrent admission race; existing D+ equivalent behavior confirmed.
  - [x] Actual independent C/D+ inherited-source lab cases: 20 whole/selected imports through the broker, independent archive hashes, directory/mtime checks and confirmed cleanup. Not normal installed routes.
- [x] **Checkpoint** Independent mount feasibility recorded for each method.

- [x] T08 Implement paged inventory, reversible filename decisions, timestamps and schema rollback.
  - [x] Preparatory reversible native name evidence and explicit OEM preview, including actual undecodable names; 3 focused, 22 importer and 6 Run 17D tests passed. No schema, paging or filesystem-specific timestamp qualification.
  - [x] Preparatory timestamp evidence: explicit timezone only, reversible DST fold/gap handling and integer readback/precision reporting; 3 focused tests passed. No source-specific or SMB precision qualification.
  - [x] Approved additive SQLite v15 plan/entry storage, checked states, raw names, identities and hashes; two RED/GREEN tests, private v14 backup/rollback, five Run 21 and six Run 5 tests passed. Paged API and runtime integration remain open.
  - [x] Bounded manifest pages and keyset cursor, normalized destination collision rollback, owner/generation/scope checks, digest seal, CAS attempt states and matched hashes/stage identity; two focused and two schema tests passed. No source/copy integration in that slice.
  - [x] Streaming mounted-source inventory, selected ancestry and explicit exclusions, excluded sibling collision refusal, source stamps, 600-file/80-level fixture and multiple pages. Real native timezone and paged API still open.
  - [x] Actual 100001-entry and distinct 40044-entry/41880000-byte path workloads, every ordinal/raw/destination path independently checked, max 256 rows/page; current-mm peak 25892/29904 KiB. No native TSK serialized listing/HTTP or filesystem-specific precision qualification.
- [x] T09 Port the actual import sequence and run confined rsync for whole and selected trees.
  - [x] [Seven HTTPS cases](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51951083404), including full and selected mounted C and D+ on generated whole ext4 volumes. Separate lab launchers and real CIFS.
  - [x] Actual fixed local rsync from the disposable verified private ext4 mount, separate whole/selected NUL manifests (5/2 files), empty dirs, newline name, no sibling/link/special leakage and independent hashes at both sector sizes. Runtime dependency, authorization, confinement and actual C/D+ remain open.
  - [x] Actual distinct pre-format whole-second timestamps for the ext4 fixture, independently matched for mounted source and both whole/selected staged directory/file readback on both sectors. No SMB or complete metadata qualification.
  - [x] Approved exact locked blkid/rsync Docker stage with signed package intake, executable/source hash checks and license notices, networkless smoke passed. Full package and integrated routes remain open.
  - [x] Actual sealed NUL-list fd-relative rsync staging fixed after initial hosted failure; 84/84 hosted tests passed. Capability-free mounted import tested in 20 actual inherited-lease lab scenarios.
- [x] T10 Verify staged bytes and publish exclusively to the authorized destination.
  - [x] Twenty actual SMB whole/selected imports across five filesystems on an independent server, exact hashes and observed mtimes, fixed stale client enumeration and actual no-replace conflict preservation. Exact published directory ancestry is independently rechecked; replacement regression passed. Full normal endpoint, live reservation and ACL/failure matrix remain open.
  - [x] Nine disposable local tests of manifest-bound source/stage hashes, exact stage identity, directory revalidation, private staging, no-replace rename, and conservative publishing state on interruption. No SMB, reservation or runtime integration in that slice.
  - [x] Actual staged page to independently verified file/directory publication, conflict refusal, local capacity-denial guard, known mtime readback and independent real archive/hash checks. Real destination reservations and SMB still open.
- [x] T11 Exercise cancellation, interrupted imports, fresh reviewed resume, orphan cleanup and quarantine.
  - [x] Mobile stop followed by a fresh reviewed 98-file import preserved all 14 published files on c1c3395. Crash recovery retained six receipts. In-place continuation remains open.
  - [x] A normally drained supervisor carried the saved Enable or Disable setting through a simulated new boot. Fresh host observations are required. Unconfirmed release and unclean restart remain blocked.
  - [x] Operator stop and a fresh 98-file import on the reconnected source preserved all 21 previous files. Reusing partial output in place remains open.
  - [x] Operator mobile stop retained published files, independent server hashes and inodes. A fresh generation imported to a new folder. Stale retry and resume were refused.
  - [x] Keep uncertain mounted reservations on restart, cancellation, stopped switch and restore. Block premature resume. Independent narrow re-review passed. Full file-job reconnection remains open.
  - [x] Six disposable local tests of fresh-review confirmation of exact retained published output after missed acknowledgement. Changed bytes/inode/source, revocation and remaining stage fail closed. No process or runtime fresh-grant integration in that slice.
  - [x] Real rsync cancellation and process-group reaping; retained interrupted stage and original plan, fresh separate reviewed disposable revision passed with no deletion or change to old evidence. Partial publication, restart, quarantine and real grants remain open.
  - [x] Actual same-held-mount CIFS lost-ack publication confirmation or tampered-byte refusal, four generated cases and independent oracle, fresh capability-free process without rewriting. Remount/replug or ordinary partial-job recovery not qualified.
  - [x] Existing ordinary packaged D+ TSK/native imaging pause/resume and cancel repeated in independent offline reload exact `2f38a64`. Further observed-withdrawal/same-CID fresh-review correction independently reviewed; exact enhanced `74dc416` packaged D+ build and six browser cases passed; independent offline reload pending. No process restart or replug acceptance.
- [x] **Checkpoint** Verified publication and interruption evidence complete.

- [x] T12 Connect preflight, automatic routing, idempotent submission and reporting to existing endpoints.
  - [x] Admission uses independent source and destination pins for the C dispatch path. A stale directory identity or missing profile fails closed.
  - [x] A lost start response retried the same plan. One job, control record and review event were observed. Admission rechecks the exact scope.
  - [x] [Exact D+ review checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51970177829) cover inventory, preflight and admission. [Transfer reports](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51970697371) separate publication evidence, source release and job state.
- [x] T13 Verify desktop and mobile multi-drive workflow, speed, ETA and terminal outcomes.
  - [x] The [post-crash report](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51974975634/job/160698172129) matched six published files in the browser, JSON and CSV against retained bytes.
  - [x] Two views in one operator session started full and selected imports. Mobile history showed distinct USB ports. The restart report showed incomplete verification and retained capacity.
  - [x] Mobile C and D+ paged selection crossed 264 entries, filtered the intended folder and excluded all unselected siblings.
- [x] T14 Run Q01 through Q09 and compare end-to-end performance for C and D+ independently.
  - [x] [All eight small benchmark pairs](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51978130967) passed on 6067b00. The full audit remains incomplete on both methods.
  - [x] [Paired scale controls](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51968146340) recorded all failures and unchanged source hashes. Both 10,000-file routes timed out for both methods. No scale speedup claim.
  - [x] [Ordinary paired measurements](../docs/evidence/run22-5/https-metrics.json) include timed-out controls. Mixed and dense transfers verified individually. The 10,000-file ordinary cases missed their deadlines.
  - [x] Eight original 33-file/33579034-byte mounted diagnostic trials, exact hashes and release, local 1.026–1.064 s / SMB 2.022–2.053 s. Not ordinary matched route scoring.
  - [x] Generated mixed 1 GiB and dense 4097 MiB independent local/CIFS mounted fixture trials passed on exact `6c50f74`; mount-to-source-oracle 29.787/34.123 s and 37.533/35.697 s respectively. Not matched ordinary route scoring.
  - [x] Actual 10000-small-file fixture: 191.962 s local / 330.395 s SMB, independent hashes/mtime and exact release, all three diagnostic jobs passed. No ordinary matched-route score.
  - [x] Corrected `c3da66a` 202/202 focused, full independent 40+4+8+2 mounted/scale repeat and 20 exact release/source-hash oracles passed.
- [x] **Checkpoint** Operator workflow and measured speed targets evaluated.

- [x] T15 Build and independently reload the actual offline package and repeat qualification.
  - [x] [Independent offline reload on 6067b00](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51978131024/job/160714716417) repeated both mounted C cases and all 12 D+ lab cases. The separate archive audit checked 53 layers, 74 application files and the three configuration archives.
  - [x] Repeat on the ordinary installed service paths with complete prerequisite coverage and release review.
  - [x] The [thirteenth independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51970937662/job/160692322656) matched the build. Subsequent archives require source and manifest receipts.
  - [x] The twelfth archive independently reloaded with the same image digest. The new build receipt also checks revision and manifest before loading. See the [archive record](../docs/evidence/run22-5/README.md#offline-checkpoint-results).
  - [x] Preceding exact `2f38a64` release-shaped candidate passed full regression, runtime build, independent archive reload/offline guest installation and all six normal packaged D+ cases repeated. Existing TSK/ddrescue only; latest recovery correction and actual mounted-port package remain open.
- [x] T16 Complete the review and evidence record, update the ledgers and hand off to Run 23.
  - [x] Consolidated independent review requested changes. Follow-up review passed the loop retry, C dispatch and D+ discovery corrections in isolation. Additional model input is optional under the revised protocol. Consolidated review findings still need resolution.
  - [x] Separate-model reviews reproduced C holder/checker ownership and D+ direct renewal intent/retained-state defects. Corrections and regression tests passed locally (93/95, two environment socket skips); narrow independent and separate-model re-review passed. Exact `fdb1614` 206/206 hosted focused, 3/3 C HTTPS and full mounted/scale repeat passed; exact latest package/D+ browser and ordinary mounted route/final review remain open.
- [x] **Checkpoint** Final package and release decision recorded with no implied physical approval.

# Run 22 software/disposable-lab exit (24 December 2026)

- [x] Correct strict host request, previous-generation admission and effective mount checks.
- [x] Preserve the administrator enable/disable preference across restart; revalidate current generation and persist interrupted disable intent; add focused tests.
- [x] Actual dynamic whole/selected TSK reviewed-import OCI pass, independent manifest/bytes and release on exact final revision.
- [x] Exact predecessor 05bee983 passed all 13 hosted jobs, including independent offline reload.
- [x] Verify exact implementation hosted OCI and browser gates; resolve package/Samba/mobile failures; all 13 hosted jobs passed.
- [x] Candidate implementation: normal CLI D+ root-reviewed composition, helper-native ddrescue, automatic operation-specific receipts, profile revocation, independent output/map pin, automatic enabled restart.
- [x] Implement true HTTPS/CIFS desktop/mobile browser test gate in both build and independent reload (all passed).
- [x] Prove actual browser end-to-end, pause/resume/cancel, device removal/authority revocation, contention, resources and durable interruption within the D+ disposable pathway. Physical disconnect and hardware handling remain Run 24.
- [x] Qualify both options in the documented disposable software scope, recovery, interruption, release and stopped handoff; complete Run 22.4 package build/reload and strict acceptance reassessment (no new strict closures).
- [ ] Physical H01-H12 belong to Run 24; original media remain prohibited.

[Run 22 details](../docs/RUN_22.md)

# Run 21 recovery explorer closure

- [x] 21.1 scoped FTS5 catalog search and paged history search, Unicode paging, saved searches, notifications, measured large catalog and verified migration backup/restore.
- [x] 21.2 fixed read-only QEMU/libyal candidate contracts and explicit adopt/reject decisions. No unsafe host mount or false deleted-recovery claim.
- [x] 21.3 bounded FFmpeg/ffprobe and LibRaw derivative paths, fixed arguments, offline package inputs and malformed/resource tests.
- [x] 21.4 distinct Xel explorer controls, server history, saved sessions and durable notifications.
- [x] 21.5 E01 to E10 comparison recorded. The former Run 21E proposal is superseded by the 27 December scope decision.
- [x] Exact hosted integration, full regression, browser/screenshots, offline build/reload and virtual laboratory all pass on implementation `da15b02`.
- [x] Independent exact-diff review, non-forced consolidation into `main`, and post-merge application, virtual-lab, standalone and offline-reload checks completed at `378e3bc`.

[Run 21 implementation and decisions](../docs/RUN_21.md)

# Run 20 integration status

- [x] Complete Run 20.1 through 20.5 on disposable images.
- [x] Integrate the repaired fork with TSK, verify Pause/Resume and retest the offline package.
- [x] Consolidate all five branch histories into [main](../docs/REPOSITORY_STATUS.md#run-20-branch-consolidation).
- [ ] Carry forward metadata-only recovery, fragmented FAT mismatches and actual multi-TiB testing. Physical acceptance remains separate.

See [current acceptance and outstanding limits](../docs/RUN_20_ACCEPTANCE.md). Earlier task lists preserve decisions at the named revision.

# Historical Unearth evaluation before the fork repairs

- [x] Exact upstream pinned build and actual disposable independent and generated comparison; source hashes unchanged.
- [x] Reproduce alignment and empty-extent defects; preserve patch and repeated actual failed gate.
- [ ] Qualify journal-bearing independent corpus, allocation/transaction/generation integrity and candidate provenance before app adoption. No integration or original-media use yet.

**Historical evaluation of the original upstream build (21 December 2026).** Sega approved evaluation alongside TSK. [Exact experimental report](https://github.com/ManethonSega/Xel-USB-Importer/blob/1cda9e73447e843ba073be5b0b026a5a31571319/docs/UNEARTH_EVALUATION.md) and [test-only branch](https://github.com/ManethonSega/Xel-USB-Importer/tree/1cda9e73447e843ba073be5b0b026a5a31571319). Upstream 0.4.1 `8b307669b1292b6abdbbfadc22e7eed81b67e686`: [actual job 50819705461](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50819705461), one of three exact deleted files, wrong content flagged recovered for the overwritten file. Corrected experimental directory alignment and empty extent recognition: [actual job 50820286260](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50820286260), eight focused Rust tests pass, two of three exact files, independent NIST name found but missing historical map, overwritten file still falsely appears recovered as original. All input hashes unchanged. Direct runtime adoption remains unqualified. Keep TSK and PhotoRec; future gated work must qualify actual journal-bearing independent recovery, bounds and generation/transaction/allocation matching, explicit unverified-original provenance, verified writer and offline package integration. No runtime, source grants, F/E/H status, main or Run 21 change.

# Run 20 (bounded disposable software/lab gate passed)

**Run 20 disposable software/lab gate: PASS, 21 December 2026.** [Exact closure and limitations](../docs/RUN_20.md#run-20-disposable-software-and-laboratory-closure). Exact implementation `d02cef363b14b6aa04c634908b1ba74904db4bc6` passed 370 tests and all six hosted jobs after one unchanged benchmark failed-job rerun; active qualified implementation promoted by lease. Strict F/H register unchanged. At this checkpoint main still contained Run 19. Run 20 has since been consolidated. Earlier staged statuses below are historical.

**Historical checkpoint:** Exact 0104c4f actual installed native recovery, independent DFTT writer, C/SMB saved-image browser recovery, NIST exFAT, large/multi-volume and full virtual lab passed. Later mobile browser failed stale availability on large 4Kn registration; independent reload skipped. Corrected click-time authorization refresh with focused deterministic test; exact next candidate pending. [Evidence](../docs/RUN_20.md#actual-integrated-native-recovery-and-library-race).

**Historical checkpoint:** Exact 800a977 failed regression/build because the locally tested native helper update was omitted from its commit. Direct descendant restores the exact helper blob, all materialized source hashes audited. [Exact evidence and correction](../docs/RUN_20.md#corrected-commit-assembly). No qualification/promotion yet.

**Current (21 December 2026):** Exact 9d4dbb1 confined worker and actual independent DFTT #11 diagnostics passed, all three virtual jobs and standalone build passed. Standalone browser regression failed at disabled saved-image Browse button; independent reload skipped. The new isolated descendant integrates bounded TestDisk/PhotoRec into saved-image admission, selected verified writing and installed HTTPS tests. Exact hosted qualification pending; no active promotion. [Evidence and next action](../docs/RUN_20.md#confined-worker-actual-results-and-final-integration-candidate).

**Current (21 December 2026):** Exact d24beae packaged/three virtual jobs passed; regression genuine browser recovery passed before test manifest path defect; offline reload skipped. Corrected native clone server harness and actual NIST exFAT exact 4396 bytes, 11 earlier DFTT exact and three diagnostic mismatches rechecked. Actual hosted TestDisk/PhotoRec fixed diagnostics successful and Landlock ABI8 probe; new bounded confined helper staged for qualification, generic operator integration still open. [Evidence and next action](../docs/RUN_20.md#21-december-2026-hosted-second-milestone-exfat-and-confined-engine-candidate).

**Current (21 December 2026):** First exact staged candidate failed two standalone jobs on independent FAT metadata; three virtual jobs passed. Corrected descendant actually recovers 11 independent FAT/NTFS cases (including ADS), three known fragmented mismatches, source hashes unchanged, 94 focused tests passed. Exact hosted native/browser/reload and generic TestDisk/PhotoRec sandbox and integration remain open; no qualification or promotion yet. See [current evidence and handoff](../docs/RUN_20.md#21-december-2026-corrected-native-metadata-milestone-actual-local-evidence).

- [x] Exact consolidated main intake, exact six prior jobs, isolated branch, new verification cadence, no timer.
- [x] 20.1 exact eligibility, multi-volume and chunk-verified browse, retained recovered slice.
- [x] 20.2 independent FAT/NTFS 11 exact, three known mismatches, exFAT exact and ext-family limits recorded.
- [x] 20.3 actual confined TestDisk non-writing bounded discovery and TSK writer.
- [x] 20.4 actual confined PhotoRec whole/free, independent DFTT writer and provenance; bounded supported scope.
- [x] 20.5 reviewed saved-image acquisition/release, durable selection/retry and actual C/SMB recovery.
- [ ] Exact candidate CI, reviews and final installed gate; update all F/E/OSS/H and Run 21 interface; stop before Run 21.

[Partial report](../docs/RUN_20.md)

# Run 19 isolated software/laboratory exit

- [x] Exact Run 18 intake and new verification policy, no automation timer.
- [x] 19.1 actual full and selected >4 GiB GNU images, verified map, independent bytes and source unchanged/released.
- [x] 19.2 additive SQLite durable phase/domain/map journal and lifetime retries; actual native and worker death, fresh reviewed restart, quarantine, stopped backup/restore/reboot.
- [x] 19.3 actual dual scoped GNU jobs and shared source exclusion, measured guest I/O, CPU/RAM envelope, separate actual USB descriptor A/B continuity and stale B refusal.
- [x] 19.4 actual reviewed C/SMB HTTPS full, mobile selected, pause/resume and cancel, independent saved bytes/reports and fail-closed unknown SMART comparison.
- [x] Six exact hosted jobs including independent offline archive reload on `fc6d03e28fdf2bd3f903d221a7646baf35eef45e`; lease-checked non-forced active promotion; independent reviews plus second-model critical safety review.
- [x] [Final evidence and scope audit](../docs/RUN_19.md#run-19-disposable-lab-exit-and-remaining-safety-constraints); preserve all F/E/OSS/H and original requirements; no timer, production, main merge or Run 20.
- [ ] Combined managed raw USB acquisition during disconnect/reconnect and whole OS reboot under the existing loop-only contract (not exercised; requires separate safe authorization). Physical Lenovo/TrueNAS H01–H12 0/12 per method; live SMART healthy comparison unqualified.

Historical entries below.

# Run 18 disposable lab qualified

- [x] Intake exact accepted main and six-job Run 17D evidence; preserve existing safety gates.
- [x] Reproduce unrelated-device connection invalidation (focused local RED, see [Run 18](../docs/RUN_18.md)).
- [x] 18.1: reconcile both reviews; correct scoped event invalidation across authority and app; actual guest duplicate-serial, A/B isolation, stale epoch and internal disk proof; decide UDisks2 vs sysfs.
- [x] 18.2: safe unknown/unavailable disposition explicitly authorized; guest-only negative qualification and ordinary metadata/UI advisory exact CI passed. Live SMART query remains unavailable, not accepted. No privilege expansion.
- [x] 18.3 GPT timeout correction: exact six hosted jobs passed including independent offline reload, native large/deep proof and protected loop/CIFS two-frame hash and release (6701175).
- [x] 18.3 residual acceptance cross-check. Record the native depth/listing limits, metadata omissions, and remaining F11 scope in the [final audit](../docs/RUN_18.md#scope-audit-for-run-18).
- [x] 18.4: detached RO Rsync measurements and documented rejection of direct adoption; six exact jobs passed at 2b9793b, repeated eight trials at c840d134 with unchanged source. Final exact candidate also passed all eight trials.
- [x] 18.5 hosted whole-tree, selected subtree, source revocation and SMB ACL-loss cases. Independent server manifests, unchanged sources, confirmed release, standalone build and offline archive reload passed at 54d1e8b.
- [x] Complete the F/E/OSS/H scope audit, close the six-job isolated lab gate and record the Run 19 handoff.
- [x] Start Run 19 on separate authorization. See [Run 19](../docs/RUN_19.md).

Previous entries retained below; historical gate statuses superseded by final Run 17D decision.

# Run 17A execution

- [x] Read exact Run 17 CI and reproduce false completion cases.
- [x] Harden publication checks and record RED/GREEN tests.
- [x] Implement atomic administrator settings events and persistent C authority holder markers.
- [ ] Qualify exclusive destination ACL, actual quota and independent USB guest; blocked pending resources.
- [ ] Confirm exact new three-job CI and independent offline reload.
- [x] Preserve all 44 and both methods, update [successor 17B](../docs/RUN_17B.md) and gate Run 18.

# Run 17 living checklist

- [x] Reproduce defects and implement focused regression corrections.
- [x] Update admin settings and exact registered root UI, packaging test configuration, screenshots log coverage.
- [ ] Whole shared writer containment, independent scoped SMB/credential and authority restart/exclusion proof.
- [ ] Verify exact current CI/package and browser artifact.
- [x] [Publish corrective Run 17A](../docs/RUN_17A.md); block Run 18.

See [Run 17 report](../docs/RUN_17.md), strict F status unchanged. Historical checklist follows.

# Living execution checklist: Runs 6 to 11

[Master plan](plan.md) | [Requirements](../docs/REQUIREMENTS.md) | [Audit baseline](../docs/OPEN_ENDED_AUDIT.md)

All items are planned at publication, not evidence. Update after every checkpoint. Tick only when task acceptance is proven; record the exact revision/evidence and mark blocked with owner and next action instead of ticking. Preserve original IDs and tasks when revising.

## [Run 6: Protected physical source foundation](../docs/RUN_6.md)

- [x] Intake: verify current main, preceding evidence, revise task order if needed.
- [ ] **6.1:** Read official TrueNAS 25.10 virtualization/PCI passthrough guidance; inventory controller, IOMMU groups and guest/host disks; threat model and architecture decision in deployment/c and docs. Specify provider interface (enumerate, lease, revoke, release) and state machine.
- [ ] **6.2:** Integrate Linux sysfs/udev inventory, startup enumeration, event reconciliation and removal; secure device/medium/connection identities and editable labels in devices.py, db.py, deployment/c.
- [x] Checkpoint after 6.2: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **6.3:** Implement minimal privileged opener, source-only handles and lease checks, block read-only validation before access; disable automount/replay. Match trusted major/minor, geometry and connection; reject forbidden ancestry, writes and TOCTOU replacement.
- [ ] **6.4:** Enforce independent port, medium and destination grants at queue start/revalidation; registry labels, allow once/remember/block/revoke, Settings manual activation intent; audit reason codes.
- [x] Checkpoint after 6.4: confirm actual acceptance, safety, dependencies, update remaining work.
- [x] **6.5:** Time-box D+ feasibility: official support, dynamic device events, scoped device access, read-only seekable descriptor and native process inheritance; review revocation limits of duplicated FDs and no host-wide writable access. Restricted probes under deployment/dplus, not active production.
- [ ] **6.6:** Wire C service and candidate packaging, diagnostics, UI, full regression, audit and successor update.
- [x] Full available software regression, actual browser screenshots, standalone offline build/reload/engine/lifecycle and disposable-loop integration tests; [exact evidence](../docs/evidence/run6/README.md). Physical testing remains blocked.
- [x] Open-ended audit, correct defects, retest and update requirement statuses, reports, README, gallery and this checklist.
- [x] Edit ../docs/RUN_7.md with actual results and revised successor plan/decision; commit and verify GitHub.

**Outcome/evidence:** Run 6 candidate implemented; 85 local regression tests passed (11 new), C generated-sysfs packaged check passed, D+ sealed fixture probe passed, source code and syntax verified. [Tested revision 545d746](https://github.com/ManethonSega/Xel-USB-Importer/commit/545d74620b4bcd651c187e2bb70c7406eb5c097d), [CI run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50372677781), [Run 6 report](../docs/RUN_6.md), [final CI and artifact proofs](../docs/evidence/run6/README.md). All three final jobs passed. Checkboxes require full criteria; unresolved hardware and worker checks remain unchecked.

**Task evidence breakdown:** 6.1 official docs, preflight and threat model implemented, actual target inventory blocked; 6.2 integrated metadata/event candidate tested on generated sysfs, genuine hotplug blocked; 6.3 validated FD primitive and disposable loop evidence, automatic protection/isolated worker blocked; 6.4 source/port intent and labels tested, actual destination joint authorization blocked; 6.5 D+ feasibility decision recorded; 6.6 package/candidate evidence and successor update recorded, physical qualification blocked.

**Blockers/owner/next action:** Developer: integrate isolated worker, actual pre-filesystem protection, joint ACL/port/operator grant in Run 7; owner/admin: actual controller/IOMMU, guest automount and hardware tests only in Run 11. No physical source acquisition enabled. D+ helper feasibility Run 9. Recorded incoming handoff in Run 7; no user originals needed.

## [Run 7: Complete real filesystem import](../docs/RUN_7.md)

- [x] Intake: verify current main, preceding evidence, revise task order if needed.
- [ ] **7.0/7.0a (carried from Run 6):** Implement isolated source worker and prove pre-parser RO protection lifecycle on disposable media. Keep physical source gate closed; [revised integration contract](../docs/RUN_7.md#revised-prerequisites-and-integration-contract).
- [ ] **7.1:** Destination adapter, scoped TrueNAS service-account/ACL model, admin authorization review, role UI, trusted local HTTPS and durable credentials isolated from browser secrets. Safe descriptor-relative folder browse/create in storage.py, app.py, db.py.
- [ ] **7.2:** Enumerate partitions (GPT/MBR, multiple volumes); isolated read-only filesystem access for NTFS, exFAT, FAT32, ext4 with pinned tools/drivers, no replay/repair or unprotected mount. Identify locked/unsupported types.
- [x] Checkpoint after 7.2: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **7.3:** Bind reader to importer.py/source_tree.py, full tree and subtree, metadata, long paths, Unicode, empty/hidden folders, collision handling, no overwrite and staging publication. Health/space/target preview, shared reservations and quota/loss checks.
- [ ] **7.4:** Real interruption, identity revalidation and safe removal across all source handles, mounts and workers; durable manifests, checkpoints and resume. UI accurate safe-to-remove state.
- [x] Checkpoint after 7.4: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **7.5:** One-click end-to-end UX, import reports, exact exceptions, directory/hash verification, alerts and duplicate awareness; revalidate scheduling/grants at launch.
- [x] **7.6:** Package dependencies, full common regression, lab integration, audit and handoff.
- [x] Full regression, actual browser screenshots, standalone offline build/reload/engine/lifecycle and applicable integration tests; record exact evidence.
- [x] Open-ended audit, correct defects, retest and update requirement statuses, reports, README, gallery and this checklist.
- [x] Edit ../docs/RUN_8.md with actual results and revised successor plan/decision; commit and verify GitHub.

**Outcome/evidence:** 0.7.0 candidate [7b6f733](https://github.com/ManethonSega/Xel-USB-Importer/commit/7b6f733aee3d321fc125d1c8d1962f6b195f8a02), [final CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50378737895), [exact evidence](../docs/evidence/run7/README.md), [report and task audit](../docs/RUN_7.md). 94 tests; all three jobs passed; 41 actual screenshots. F08 M→P only, 15 S/25 P/4 M. All 29 gaps remain. 7.6 software evidence delivered; unchecked implementation tasks require full acceptance.

**Blockers/owner/next action:** Developer: raw authority and immutable large image integration (8.0/8.0a), native recovery, durable maps/physical resume, health, capacity, metadata, service ACL; true deployment in Runs 9/10. Administrator (Run 11): dedicated controller/IOMMU, preprotected disposable media, genuine USB, actual TrueNAS ACL/quota and independent scrub. No live acquisition enabled. Updated Run 8 contract.

## [Run 8: Real disk imaging, image library and file recovery](../docs/RUN_8.md)

- [x] Intake: verify current main, preceding evidence, revise task order if needed.
- [ ] **8.0:** Isolated raw authority/worker integration per Run 7 evidence; independent typed checks, verified RO FD, process group, no unmanaged holders; physical gate stays closed.
- [ ] **8.0a:** Pinned immutable large saved-image descriptor and bounded persistent native parser; preserve sealed sample protection, verify identity, bounds, mutation, cleanup and authority. Checkpoint before dependent work.
- [ ] **8.1:** Managed ddrescue worker in imaging.py/tool_engines.py/jobs.py, fixed validated arguments, geometry/identity, output image/map, gentle first pass, bounded retries, checkpoint, pause/cancel and resumable association. Handle sparse logical capacity and real free space.
- [ ] **8.2:** Job-manage image registration, hashing, coverage and provenance, library tags/filters, optional healthy source comparison, immutable finalized image policy (read-only access plus configured ZFS snapshot/hold where supported).
- [x] Checkpoint after 8.2: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **8.3:** Real TSK partition/filesystem browsing, paginated tree and extraction with deep paths and safe output. Validate sector offsets, bounds and formats; isolate hostile parsers/output names.
- [ ] **8.4:** Real deleted-entry metadata and signature recovery (TSK/PhotoRec) with supported search/filter/type selection, recoverable names/relationships, separate output, unknown paths and incomplete/false-positive disclosure. Healthy direct scan only within same protection and explicit review.
- [x] Checkpoint after 8.4: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **8.5:** Chained image/hash/review/extract/metadata/deep scan jobs with provenance, enforced image coverage/space gate, approval, cancellation, failure and retry. UI distinguishes incomplete capture, saved hash, optional comparison and recovery.
- [x] **8.6:** Package engines, licenses and isolation; native-worker automated tests, browser recovery workflows, fault/restart, ownership regression, audit and successor.
- [x] Full regression, actual browser screenshots, standalone offline build/reload/engine/lifecycle and applicable integration tests; record exact evidence.
- [x] Open-ended audit, correct defects, retest and update requirement statuses, reports, README, gallery and this checklist.
- [x] Edit ../docs/RUN_9.md with actual results and revised successor plan/decision; commit and verify GitHub.

**Outcome/evidence:** 0.8.0 [tested source](https://github.com/ManethonSega/Xel-USB-Importer/commit/e9c666aa8483f14f539411f6b944a5f6e0adac3a), [CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50386846196), [exact evidence](../docs/evidence/run8/README.md), [task audit](../docs/RUN_8.md). 105 tests; F14 M→P, F17 P→S in tested software scope, 16 S/25 P/3 M. All unchecked tasks have remaining original acceptance conditions.

**Blockers/owner/next action:** Developer Run 9: independent source authority, large immutable reader, generic carving, physical map/reconnect and all holders, real mixed job budgets, D+ feasibility. Administrator Run 11: actual target/controller/ACL/quota, disposable USB, no originals. [Updated Run 9](../docs/RUN_9.md).

## [Run 9: D+ and parallel performance](../docs/RUN_9.md)

- [x] Intake: verify current main, preceding evidence, revise task order if needed.
- [ ] **9.0:** Carry 8.0: independent raw-source authority, typed live read-only proof, authenticated IPC and all-holder cleanup.
- [ ] **9.0a:** Carry 8.0a: immutable large saved-image bounded reader and parser/output sandbox, no weakening sealed 128 MiB reader.
- [x] **9.1:** (Feasibility decision; D+ blocked) Re-evaluate official TrueNAS 25.10 supported device/hotplug/service mechanisms, container device policy, helper privilege boundary, and Run 6 probe. Threat model and implementation decision in deployment/dplus. Define authenticated request, identity, RO FD/stream, revocation and cleanup contract.
- [ ] **9.2:** Implement scoped helper/provider and authenticated local IPC, allowlisted host USB ancestry/ports and deny boot/app/pool/internal disks; securely open O_RDONLY and pass seekable access to managed process. Revalidate each lease; terminate all holder processes on revoke/removal and confirm before release; helper failure fails closed.
- [x] Checkpoint after 9.2: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **9.3:** Common scheduler jobs.py and engines: per-medium exclusive leases, independent maps/manifests, queue capacity, recovery/image registration/verification managed; process groups and budget shared across all workers, scheduling and cross-job failure isolation.
- [ ] **9.4:** Actual resource enforcement in performance.py and deployment services: user CPU count, memory limit, max jobs, priorities, supported I/O control, Eco/Balanced/Performance/Intensive/Custom profiles; per-process and aggregate limits across native children. Cap within administrator host/VM/container allowance, protect OS/ZFS memory.
- [x] Checkpoint after 9.4: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **9.5:** Native telemetry and UI: per-job stage, logical/rescued/copied bytes, rate, elapsed, conditional ETA and uncertainty, errors and aggregate throughput; settings persist; avoid busy polling and misleading USB vs cached-read speeds.
- [ ] **9.6:** Build C and D+ separate offline candidate packages with common worker and safety logic; tool and service lifecycle, D+ disabled on unqualified platform, lab proof, review and successor handoff.
- [x] Full available software regression, actual browser screenshots, standalone offline build/reload/engine/lifecycle and applicable integration tests; record exact evidence.
- [x] Open-ended audit, correct defects, retest and update requirement statuses, reports, README, gallery and this checklist.
- [x] Edit ../docs/RUN_10.md with actual results and revised successor plan/decision; commit and verify GitHub.

**Outcome/evidence:** 112 tests, 57 actual browser captures (36 desktop, 21 mobile), all three CI jobs passed. [Exact evidence](../docs/evidence/run9/README.md), [task audit](../docs/RUN_9.md), [CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50394760163). 16 S / 25 P / 3 M, 28 open. Unchecked tasks remain incomplete.

**Blockers/owner/next action:** Developer Run 10: independent C authority, supported D+ decision, general carving, actual install/diagnostics/resource apply, schema 9 migration and archive validation. Administrator Run 11: controller/automount, actual permissions/quotas/ZFS and disposable-media tests only after software complete. Neither physical mode enabled.

## [Run 10: Standalone installation, diagnostics and portability](../docs/RUN_10.md)

- [x] Intake: verify current main, preceding evidence, revise task order if needed.
- [ ] **10.0/10.0a:** Carry independent raw authority, verified large-image / generic recovery qualification, [revised prerequisites](../docs/RUN_10.md#revised-sequence-and-blocking-acceptance-criteria).
- [ ] **10.1:** Verify supported TrueNAS 25.10 install/import and virtual machine mechanisms, build pinned offline runtime and deployable C VM image/bundle plus D+ install package for proven helper, with manifests/checksums/license inventory/SBOM, integrity and dependency review, trust and storage prerequisites. deployment/standalone, deployment/c, deployment/dplus, CI.
- [ ] **10.2:** Setup wizard for method selection, isolated controller/port preflight, trusted HTTPS certificate setup, account/ACL share grant, app/destination capacity, tools, actual CPU/RAM ceilings and safe sample job; beginner instructions with explicit manual administrator actions.
- [x] Checkpoint after 10.2: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **10.3:** Diagnostics and health checks for real provider/helper, device ownership, port/RO gates, native worker/queue, both storage roles, actual limits and disk/share availability; redacted export and actionable remediation in diagnostics.py/UI.
- [ ] **10.4:** Backup/restore and upgrades: state/settings/registry/queue/history/maps/reports/reference manifest, associated archive transfer/validation or deliberate retained dataset references, protected credentials re-provisioned separately, migration schema and rollback. Never overwrite/delete originals. maintenance.py and deployment scripts.
- [x] Checkpoint after 10.4: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **10.5:** Stopped C↔D+ installation migration and rollback: stop intake, checkpoint/release all devices, back up state, shut down old service, prove exclusive ownership, validate new method, recover on failure. No live toggle or simultaneous ownership.
- [ ] **10.6:** Full integrated candidate audit and release packaging, version/tag and version-specific installation manual, screenshots of all screens, end-to-end isolated rehearsal and target qualification kit for Run 11.
- [ ] Full regression, actual browser screenshots, standalone offline build/reload/engine/lifecycle and applicable integration tests; record exact evidence.
- [ ] Open-ended audit, correct defects, retest and update requirement statuses, reports, README, gallery and this checklist.
- [ ] Edit ../docs/RUN_11.md with actual results and revised successor plan/decision; commit and verify GitHub.

**Outcome/evidence:** Pending. **Blockers/owner/next action:** Pending.

## [Run 11: Real hardware qualification and final release decision](../docs/RUN_11.md)

- [x] Intake: verify current main, preceding evidence, revise task order if needed.
- [ ] **11.1:** Review all 44 software evidence entries, verify exact artifact digests, hardware configuration, backup, access and trust, isolated test dataset, known test corpus and disposable media. Install offline on target using Run 10 guide.
- [ ] **11.2:** H01–H04: C controller isolation, D+ restricted hotplug and helper loss, device identity, permission approval/revocation, safe release, actual authorized storage tree and full/selected file import from real USB.
- [ ] Checkpoint after 11.2: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **11.3:** H05/H09: physical disk image, independent geometry/coverage/hash, damaged-range simulation, pause/resume with actual native workers, extract and metadata/signature recovery from saved image with originals unplugged.
- [ ] **11.4:** H06–H08: two or more independent source jobs within validated power/thermal and resource budgets, mixed native jobs, pause/cancel/restart/reconnect, lost share/quota, revoked grants and scheduling. Record combined/per-source throughput, CPU and peak RAM, USB mode and bottlenecks.
- [ ] Checkpoint after 11.4: confirm actual acceptance, safety, dependencies, update remaining work.
- [ ] **11.5:** H10–H12: offline LAN and mobile trusted HTTPS, diagnostics redaction, actual backup/restore and rollback, stopped migration C to D+ and back, retest ownership and permissions after migration. Validate independent backup sample and administrator-authorized ZFS scrub evidence separately from copy-path verification.
- [ ] **11.6:** Independent open-ended audit of all requirements, code/package/repo, fix regressions with tests and new exact candidate when necessary; rerun affected H checks and full software tests. Refresh all screenshots and acceptance matrix; final report and release decision.
- [x] Full available software regression, actual browser screenshots, standalone offline build/reload/engine/lifecycle and applicable integration tests; record exact evidence. Target checks blocked.
- [x] Open-ended software audit, correct defects, retest and update requirement statuses, reports, README, gallery and this checklist. Physical audit blocked.
- [x] Edit ../docs/NEXT_ACTION.md with actual results and revised successor plan/decision; commit and verify GitHub.

**Outcome/evidence:** [0.11.0 tested candidate, 126 tests and 94 captures](../docs/evidence/run11/README.md). All three CI software jobs passed. **Blockers/owner/next action:** 28 software gaps; all 12 target gates not performed. [Prioritized next action](../docs/NEXT_ACTION.md), requires approval. Physical tasks remain unchecked.


## Run 10 checkpoint

0.10.0 [implementation checkpoint](../docs/RUN_10.md), [installation guide](../docs/INSTALL_0_10.md), [gated Run 11](../docs/RUN_11.md). Guest installer, setup workflow, diagnostic fingerprints and archive image/map copy verification implemented within the limited development scope. C metadata-only and D+ disabled; no bootable guest image, full archive transfer/rebind, generic carving or actual physical source authority. Counts unchanged: **16 S / 25 P / 3 M**. [120 tests, 92 browser captures, all three CI jobs including actual offline guest install passed](../docs/evidence/run10/README.md); physical qualification remains blocked. No user testing of originals.


## Run 11 terminal checkpoint

0.11.0 [audit](../docs/RUN_11_AUDIT.md), [test kit](../docs/RUN_11_TEST_KIT.md), [next action](../docs/NEXT_ACTION.md). 16 S / 25 P / 3 M, 28 open; all target checks not performed. Completed tree verification and idle source-worker release lab remediation; no actual target, physical acquisition or D+ helper. No production release. Proposed Run 12 requires explicit approval. [126 regression tests, 94 actual screenshots, all three CI jobs passed](../docs/evidence/run11/README.md). No hardware qualification.

## Run 12 checkpoint

- [x] Independent C authority candidate, root policy, source protection and bounded IPC, registry revocation regression.
- [x] Add standalone guest authority templates, local qualification client, unit and disposable-loop lab tests.
- [x] Verify CI, actual package and screenshot evidence for exact revision.
- [ ] Qualify actual controller, physical devices, safe source acquisition and TrueNAS integration.
- [x] Revise Run 13 and remaining ownership in [plan](plan.md#runs-12-to-18).

[Run 12 checkpoint](../docs/RUN_12.md) · [Exact CI and artifacts](../docs/evidence/run12/README.md) · [Next action](../docs/NEXT_ACTION.md). 144 regression tests, 102 captures, all three CI jobs passed. 16 S / 27 P / 1 M, 28 open. Original-media testing remains blocked.

## Run 13 checkpoint

- [x] Review TrueNAS 25.10 and Docker documented device access; exclude broad privilege.
- [x] Separate non-root static helper, independent port/generation pin and receipts, lifecycle, diagnostics and fail-closed UI.
- [x] Package helper and disabled examples, add unit and isolated OCI loop lab.
- [x] Verify actual CI build, reload, browser gallery and disposable OCI mapping.
- [ ] Qualify arbitrary physical hotplug, pre-mount protection, internal-disk exclusion and target ownership on TrueNAS; do not broaden privilege or enable original-media access.
- [x] Record all-44 status, revised Run 14 and verified evidence.

[Run 13](../docs/RUN_13.md) · [157 tests, 106 actual captures, exact artifacts and all three CI jobs passed](../docs/evidence/run13/README.md) · [Current audit](../docs/RUN_13_AUDIT.md) · [Run 14 plan](../docs/NEXT_ACTION.md#run-14-authorized-native-file-import-f03-f04-f08-f09-f10). 16 S / 28 P / 0 M, 28 open. Target and physical jobs remain blocked.

## Run 14 checkpoint

- [x] Intake Run 13 source, independent reviewed source and writer receipts, exact job binding, deny/revoke/replay and restart controls.
- [x] Private source-to-native parser bridge and managed import, exact reviewed folder, selection, capacity, failure and full inventory checks.
- [x] Add real disposable C loop/CIFS integration lab; equivalent D+ generated transport and separate restricted mappings.
- [ ] Qualify actual TrueNAS writer ACL, quotas and persistent reviewed grants; USB hardware protection/inventory and physical job activation remain blocked.
- [x] Verify exact standalone CI build/reload, regression and browser captures; all-44 audit and revised Run 15.
- [ ] Perform target H01–H12 separately for both methods; do not test originals.

[Run 14 report](../docs/RUN_14.md) · [Exact evidence, all three CI jobs](../docs/evidence/run14/README.md) · [Current audit](../docs/RUN_14_AUDIT.md) · [Run 15 handoff](../docs/NEXT_ACTION.md#run-15-physical-source-imaging-retry-concurrency-and-release-f14-f15-f22-f24-f25-f26-f29). **16 S / 28 P / 0 M, 28 open.**

## Run 15 checkpoint

- [x] Intake Run 14 independent review and retained source identity contracts.
- [x] Private reviewed exact descriptor GNU ddrescue acquisition, map and bounded retry, retained digest review and quarantine.
- [x] Generated sealed-source actual ddrescue lab, same-device queue serialization, actual test-mode error, controlled resume and failed-release tests.
- [ ] Integrate durable production authority, actual source reattachment identity and D+ native imaging, optional mixed native transfer-rate cap and release-review workflow.
- [ ] Perform H01–H12 on actual target only when safe; no original media.
- [x] Verify exact standalone CI build, independent archive reload/offline install, 181 regression tests and 106 real captures.
- [x] Update [all-44 audit](../docs/RUN_15_AUDIT.md) and [Run 16 plan](../docs/NEXT_ACTION.md#run-16-saved-image-recovery-and-image-first-chaining-f18-f19-f20-f21-f40).

[Run 15 report](../docs/RUN_15.md) · [Exact evidence](../docs/evidence/run15/README.md). **16 S / 28 P / 0 M, 28 open.**

## Run 16: upstream component integration and consolidation

- [x] Map all 44, component choices and existing replacement boundaries.
- [x] Verify independent DFTT archive and raw SHA-256 plus historical expected-file checks, test actual native TSK.
- [x] Shared manifest guard with negative cases, current compose versions, bundled offline regression gate.
- [x] Local regressions, FTS5 probe and [revised Runs 17–21](../docs/RUN_16_NEXT_RUNS.md).
- [x] Exact remote CI/package/reload and browser logs/artifact metadata confirmed (all 3 jobs passed); actual target H01–H12 remain separate and unperformed. See [subsequent evidence](../docs/evidence/run16/README.md#exact-github-ci-confirmation-subsequent-verification).
- [ ] Close all 40 remaining whole-F acceptance obligations, beginning with Run 17.

[Run 16](../docs/RUN_16.md) · [evidence](../docs/evidence/run16/README.md).


## Active Run 17 to 24 checkpoints

The detailed tasks, acceptance IDs, component owners, verification and dependency criteria are in [active roadmap](../docs/REMAINING_RUNS.md) and [component execution matrix](../docs/OPEN_SOURCE_INTEGRATION.md). Historical checklists above remain unchanged except verified Run 16 CI. Every milestone has required [Agent Skills protocol](../docs/RUN_EXECUTION_PROTOCOL.md); expand each slice into testable focused changes before coding. All task checks below start open; planning is not completion.

### Run 17: Common publication and safety boundary

- [ ] Intake exact previous accepted commit and CI, load and apply core and specific Agent Skills, record scope/prerequisites and outstanding IDs.
- [ ] 17.1: Reproduce exact audit injection cases on current source.
- [ ] 17.2: Unify importer, recovery, image and map staging/publish and final reachable path verification (existing importer as starting point, Guymager concepts).
- [ ] 17.3: Scoped persisted destination permission and durable service credential; real isolated SMB/CIFS allowed subtree versus denied sibling and actual write/quota/reserve preflight.
- [ ] 17.4: Independent source policy, protected read descriptor, exact controller/physical identity, boot/app/pool exclusion, same-medium lock across connection epochs, quarantine across restart and unconfirmed release.
- [ ] 17.5: Shared native engine dispatch and manifest, reject malformed/missing or changed required tools; correct degraded availability.
- [ ] Verify phase exit, prior regression, exact package/CI and applicable target evidence, strict full F/E/OSS/H ledger.
- [ ] Update successor/run plan with actual results; if unsuccessful propose 17A with corrective tasks and blocking gate before next dependent run.

### Run 18: USB discovery and complete file import (Option C)

- [ ] Intake exact previous accepted commit and CI, load and apply core and specific Agent Skills, record scope/prerequisites and outstanding IDs.
- [ ] 18.1: Qualify exact C guest device API, choose UDisks2 metadata/events and narrow RO open if supported and demonstrably superior, otherwise existing udev/sysfs plus documented fallback.
- [ ] 18.2: Under approved read-only lease, integrate smartctl JSON health/capability query with no write/self-test operations; bridge unsupported, timeout and unknown health must stay unknown.
- [ ] 18.3: Replace repeated tiny TSK reader calls with persistent bounded sandboxed streaming reader, actual allocated FAT/NTFS/exFAT/ext4 and partition-aware trees; include unsupported/locked/damaged volumes.
- [ ] 18.4: Run Rsync against qualified detached read-only trees only, compare actual throughput, CPU/RAM, paths/checksums with TSK/verified Xel writer.
- [ ] 18.5: Full ordinary web connect/review → select source/whole or selected subtree → select exact authorized destination/new folder → copy → verify/report; actual isolated C authority and SMB bytes, unauthorized actor and partial failures.
- [ ] Verify phase exit, prior regression, exact package/CI and applicable target evidence, strict full F/E/OSS/H ledger.
- [ ] Update successor/run plan with actual results; if unsuccessful propose 18A with corrective tasks and blocking gate before next dependent run.

### Run 19: Imaging, damage handling and parallel acquisition

- [x] Verify Run 18 exact implementation and its six hosted jobs, record Run 19 scope and open acceptance in [Run 19](../docs/RUN_19.md).
- [x] Reproduce accepted malformed map headers, validate native geometry, and locally exercise durable retry-stage reservation and legacy retry denial.
- [x] Exact `989ac3b` hosted GNU ddrescue and ddrescuelog evidence and independent offline reload passed (6/6 jobs); 321 regression tests.
- [x] 19.3 actual build measured concurrent native data progress (exact `2d9b2bf`), 2 CPU/4 GiB, dual matching probes 16→33, sampled peak 90,128,384 bytes, 0 OOM; all three virtual jobs passed. I/O counters only, no enforcement claim.
- [x] Exact active measurement `2d9b2bf` all six hosted jobs passed including independent offline reload with matching dual progress and limits.
- [x] Sega approved additive schema migration; local version 13 exact phase/five-state journal, pending/committed publication recovery, old archive backup/rollback, fresh and distinct-model reviews. See Run 19.
- [x] Exact staged `d467355` regression and virtual jobs passed; build failed legacy portability map serialization, offline reload skipped. Reproduced RED, corrected shared committed-map contract; local focused and full scratch pass, both reviews.
- [x] Corrected `bb460a0` actual packaged GNU journal/reviewed restart and archive portability/copy/restore qualified (build job 156380260484). Regression/independent reload still pending.
- [x] Corrected migration exact 6/6 PASS, independent reload 156386171878, checked non-forced promotion.
- [x] Next 19.2 copy-only/domain reservation local candidate: --no-trim --no-scrape, versioned geometry, no free domain re-entry after crash, conservative legacy/incompatible history, explicit lifetime-charged retry for unresolved bytes. RED/GREEN with both independent reviews.
- [x] Exact copy-only 9d202f9 gate: first benchmark timeout, unchanged attempt 2 and all three virtual jobs PASS including actual no-free-replay and independent reload 156404975476; checked promotion.
- [x] 19.1 selected domain RED/GREEN implementation, two reviews; exact domain, policy and retry scope, sparse high-offset package test prepared, local 329 tests incl. 2 environment skips.
- [x] Actual managed selected >4 GiB GNU bundled stage, exact 16,384 selected bytes; 5/6 hosted jobs pass.
- [x] Selected exact 6/6 including independent archive reload 156468137107, non-forced expected-head promotion af64faf.
- [x] 19.3 source-preview admission RED/GREEN, release uncertainty/restart quarantine, shutdown drain, spare-slot exclusion and two reviews.
- [x] Preview admission 07198f8 actual packaged import preflight and native spare-slot exclusion, all three virtual jobs PASS.
- [x] Preview admission exact 6/6 PASS, independent reload 156474510617, active advanced to 07198f8 by non-forced expected-head fast-forward.
- [x] Full >4 GiB candidate RED/GREEN reserved separately versioned 1 GiB whole-domain geometry; selected old policy preserved, live admission/retained checks, positive retry grant correction, reviewed actual full and selected damaged resume test prepared; both reviews.
- [x] Exact full acquisition 25899f3 CI actual dense full >4 GiB, independent reload, selected damage/fresh retry; all six exact jobs passed.
- [x] Actual in-flight copy and charged retry SIGKILL qualification harness, pidfd guard local proof and both reviews.
- [x] Actual in-flight death a31a930 packaged GNU proof and virtual three jobs PASS; actual full 25899f3 build/regression/virtual PASS.
- [x] Exact full independent reload and child exact benchmark retry/reload; both staged commits six jobs passed. Combined policy/candidate promotion pending.
- [x] Registry shared observation key, exact scoped API and independent descriptor pin RED/GREEN; local 342 tests incl. 2 environment skips; both reviews.
- [x] Exact registry API child hosted gate, all six jobs passed.
- [x] Recorded exact combined reporting 12ca8f8 build and virtual PASS, regression FAIL at unchanged 120-second final inventory, independent reload skipped; no promotion.
- [x] Focused RED/GREEN ancestor lookup reduction with fresh per-ancestor snapshots, paired 32-level microbenchmark; critical independent second-model review of renewed image scope and private FD handoff.
- [x] Exact 53c6a2a build PASS; four unchanged benchmark Xel trials ~68.8s; existing four reviewed import-browser cases PASS. New imaging admin refresh and capped guest I/O failed; reload skipped. Evidence recorded.
- [x] Focused cgroup IO-only lookup RED/GREEN and browser stale-request refresh correction; actual parent-death wrapper mechanism local proof and managed abrupt application-worker test prepared; focused 49 pass.
- [x] Actual 3ae88cc bundled app worker SIGKILL/automatic native exit and durable restart quarantine PASS; all virtual jobs PASS including measured guest 2 MiB/s cap and A same RO FD across B unplug/reinsert. Prior benchmark passed all trials. Browser approval race FAIL, reload skipped.
- [x] New focused Node test exact failing parent RED and corrected snapshot rendering GREEN; same hosted C/CIFS/browser gate prioritized before expensive prior benchmark, no checks removed.
- [x] Actual 4af0c6e existing four C browser imports plus reviewed full and selected ordinary HTTPS imaging and independent server-side bytes/report passed; pause/resume failed before acquisition due lab supervisor missing socket import; virtual passed.
- [x] Corrected private lab-only renewal socket and real generated regular RO FD focused packet/receipt/duplicate-FD test passed.
- [ ] Corrected exact integrated milestone: actual pause/fresh reviewed resume/cancel, mixed same-key refusal, full regression and independent offline archive reload; managed raw unplug/reattachment/OS reboot limits retained.
- [ ] 19.1: Use real GNU ddrescue with fixed reviewed options, seekable RO FD, unique staged image and canonical map, exact physical geometry.
- [ ] 19.2: Durable ddrescue map/DB checkpoints and cumulative retry policy across interruption, reboot and attachment review; bounded retries/skipped ranges and gentle first pass.
- [ ] 19.3: Unified queue admission/resource budget across import, verify, imaging, recovery, preview/HTTP work; cgroup effective CPU/RAM, concurrency ceilings, I/O limits, truthful throughput/progress/ETA and unknown state.
- [ ] 19.4: Guided image-source/work-size/destination/review/progress/report UX (Rescuezilla/Guymager patterns, distinct Xel UI), bad-sector map derived from validated ddrescue map, SMART recommendation.
- [ ] Verify phase exit, prior regression, exact package/CI and applicable target evidence, strict full F/E/OSS/H ledger.
- [ ] Update successor/run plan with actual results; if unsuccessful propose 19A with corrective tasks and blocking gate before next dependent run.

### Run 20: Core recovery and image-first chain

- [ ] Intake exact previous accepted commit and CI, load and apply core and specific Agent Skills, record scope/prerequisites and outstanding IDs.
- [x] 20.1 exact eligibility, multi-volume and chunk-verified browse, retained recovered slice.
- [x] 20.2 independent FAT/NTFS 11 exact, three known mismatches, exFAT exact and ext-family limits recorded.
- [x] 20.3 actual confined TestDisk non-writing bounded discovery and TSK writer.
- [x] 20.4 actual confined PhotoRec whole/free, independent DFTT writer and provenance; bounded supported scope.
- [x] 20.5 reviewed saved-image acquisition/release, durable selection/retry and actual C/SMB recovery.
- [ ] Verify phase exit, prior regression, exact package/CI and applicable target evidence, strict full F/E/OSS/H ledger.
- [ ] Update successor/run plan with actual results; if unsuccessful propose 20A with corrective tasks and blocking gate before next dependent run.

### Run 21: Recovery explorer, advanced formats, previews and operator workflow

- [x] Intake exact previous accepted commit and CI, load and apply core and specific Agent Skills, record scope/prerequisites and outstanding IDs.
- [x] 21.1: Introduce parameterized, authorization-scoped SQLite paging, FTS5 catalog search and paged SQL history search with verified pre-migration backup and restore, search/filter/type/date/path, persistent saved sessions.
- [x] 21.2: Evaluate libguestfs/QEMU isolated read-only saved-image access and libyal per-format candidates; adopt or reject each without a false recovery claim.
- [x] 21.3: Qualify bounded LibRaw and FFmpeg/ffprobe derivatives with generated RAW/video, malformed media, confinement and resource limits.
- [x] 21.4: Deliver and test the distinct Xel recovery explorer, saved searches, durable notifications, history and desktop/mobile workflow.
- [x] 21.5: Record the E01 to E10 dispositions. See the current scope decision above.
- [x] Verify phase exit, prior regression, exact package/CI and applicable disposable-lab evidence; retain H and extended-scope limits.
- [x] Update successor/run plan with actual results and keep Run 22 separately authorized.

### Run 22: D+ independent hotplug and parity

- [x] Intake exact consolidated main `14681b3` and prior CI; record scope, prerequisites and outstanding IDs.
- [x] 22.1: Review official TrueNAS 25.10, Docker and Incus interfaces; record the lack of a complete official dynamic raw-block interface.
- [x] Sega selected and authorized the Docker dynamic-device workaround and host rule.
- [x] 22.2: Implement the separate host broker, default-off manager, dynamic helper node, non-root authority, one-button enable/disable, exact revocation and no-write boundary.
- [x] Package the host installer, udev rule, systemd unit and default policy in the standard offline configuration bundle. Fresh installation remains disabled.
- [x] Add static and dynamic disposable OCI tests plus focused policy, installer and API regressions.
- [x] Actual normal packaged D+ full/selected import and imaging, pause/resume, cancel, saved-image recovery after Disable, exact CIFS/source bytes and stopped C/D+ handoff passed on both `0935c21` build runners.
- [x] Both exact shared regressions passed, including C-equivalence, unchanged comparative benchmark and desktop/mobile navigation.
- [x] 22.3 exit: both independent package reloads passed, restricted disposable parity gate complete.
- [x] 22.4: Both package/reload gates passed, documentation and F/E/OSS reassessment recorded, 13/13 hosted jobs. Later strict acceptance remains Run 23/24.
- [ ] Physical TrueNAS/Lenovo H01 to H12 remain Run 24 work. Do not use original media.

### Run 23: Standalone installation, dependency qualification and migration
- [x] Remove the fixed native inventory count and listing byte limits. Verify large directories, scheduling, recovery and release on C and D+.

[Task matrix and acceptance criteria](../docs/RUN_23.md#task-matrix). Link each result once. Check a box only when its dependencies and observations pass.

- [x] T01 Map baseline evidence, gaps, audit findings and required CI steps.
- [x] T02 Verify pinned tools, offline prerequisites, notices, SBOM, source obligations, advisories and failure handling.
- [x] T03 Prove clean C setup, wizard, diagnostics, denied access and a known-byte import.
- [x] T04 Prove clean D+ setup, wizard, diagnostics, helper controls and a known-byte import.
- [x] T05 Prove upgrade, transactional migration, failed backup refusal, restore and rollback. See [disposable state results](../docs/evidence/run23/README.md#t05-migration-and-rollback).
- [x] T06 Prove stopped administrator handover in both directions and reject unsafe switches.
- [x] Run 23F completed the three software journeys per method at the [recorded sizes](../docs/evidence/run23/run23f.md). Retain the strict release checks below.
- [x] T07 [Installed journeys, exact package, regression and offline reload](../docs/evidence/run23/release.md).
- [x] T08 [Consolidated review, original requirements and handover](../docs/evidence/run23/software.md).

### Run 24: Physical Lenovo/TrueNAS qualification

[Physical results by method](../docs/RUN_24.md#physical-checks). Keep each H result in the matrix, with one evidence link per observation. These group checkboxes summarize the rows.

- [ ] Verify authorized target, frozen package, independent backup, isolated destination, exclusions and disposable test kit.
- [ ] C setup, H01 through H03.
- [ ] D+ setup, H01 through H03.
- [ ] C transfer, H04 through H08.
- [ ] D+ transfer, H04 through H08.
- [ ] C recovery and handover, H09 through H12.
- [ ] D+ recovery and handover, H09 through H12.
- [ ] Close the consolidated review and reassess all F, E, OSS and H results. Publish the release decision, limitations and rollback instructions. Keep original media disconnected pending explicit signoff.

## Run 17B infrastructure

- [x] VL01–03: Debian/QEMU isolated guest and real USB event, policy, RO FD and journal tests.
- [x] VL04–05: independent existing CIFS integration and file-backed ZFS quota/ACL (actual hosted jobs passed on befcf16, see docs/evidence/virtual-lab/storage-ci.txt).
- [x] VL06: hosted workflow, evidence, local regression and exact CI.
- [x] Run 17C successor: shared disposable-lab source/destination/restart/browser safety tests carried and passed in 17D; physical H unchanged.

## Run 17B.1: laboratory stabilization

- [x] 17B.1a: exact old guard input, named-state fail-closed regression and lab-only binfmt handling.
- [x] 17B.1b: bounded UDisks2 visibility, typed read-only FD, exact identity/seek/hash/exclusive/release tests.
- [x] 17B.1c: full local regression, exact hosted USB, CIFS/ZFS, standalone package/offline/browser; update 17C without advancing incomplete gates.

Exact all-six-job pass and final evidence: [Run 17B.1](../docs/RUN_17B1.md); no 17B.2 needed. Run 17C remaining safety tasks unchecked.


## Run 17C: shared safety contract
- [x] 17C.1: prior exact laboratory and standalone qualification inspected (see docs/evidence/run17c/intake.txt).
- [x] 17C.2: real app quota failure, two clients, confinement, revoke and fallback (17D pass).
- [x] 17C.3: actual independent source service crash/restart and reviewed release, unchanged sources, UDisks2 retained as candidate (17D pass).
- [x] 17C.4: delayed genuine preflight response, overlapping requests, desktop/mobile (17D pass).
- [x] 17C.5: full regression, exact hosted CI, reviewed evidence and successor (17D final pass).

17C interim result: actual guest termination/restart passed, local browser full pass (100 captures); first real CIFS and ZFS app jobs failed. [Evidence](../docs/RUN_17C.md#interim-qualification-result-partial--no-go). Remaining criteria unchecked; [17D](../docs/RUN_17D.md) corrective gate before Run 18.


## Run 17D (user authorized)
- [x] Intake exact 17C follow-up logs, identify concrete failures.
- [x] 17D.1 and 17D.2 exact new real SMB/ZFS qualification; both previously failing lab jobs passed on 3ccc1e8.
- [x] 17D.3 actual hosted systemd, distinct nonroot writer and preserved crash journal passed on 3ccc1e8.
- [x] 17D.4 focused local archive/terminal and importer durability regressions.
- [x] 17D.5 full exact local/hosted native, browser and offline package evidence, review successor readiness.

- [x] 17D.5 exact native/browser regression and bundled runtime build (256 tests, 114 logged screenshots).
- [x] 17D.5 independent offline reload passed; exact 3ccc1e8 six of six jobs completed. Run 18 next on user instruction, no 17E.

## Run 18.4 measured Rsync candidate

- [x] Generated independent manifest, test-only kernel RO mount recipe, repeated measurement harness and six local safety tests.
- [ ] Exact hosted actual Rsync versus Xel metrics, source unchanged, independent verification and disposition.
- [ ] 18.5 ordinary isolated C/SMB operator workflow after actual 18.4 evidence.

- [x] 18.4 first measured Rsync trial (exact independently verified output), exact Xel timed out; no full comparison or adoption.
- [ ] 18A focused performance correction, on approval, same corpus/deadline and safety, actual repeat full comparison.
- [ ] 18.5 remains blocked until 18.4 gate.

- [x] 18.4 diagnostic harness (fixed labels, timeout snapshot, source recheck, ten focused tests; test-only).
- [ ] Retrieve exact hosted diagnostic phases, locate measured bottleneck, implement minimal reviewed correction, repeat full same-corpus comparison.

- [x] Retrieved exact 1429469 hosted diagnostic phases and unchanged source evidence; final inventory timed out after all 33 files marked verified. No terminal success.
- [x] Minimal reviewed binary fresh fdinfo read implemented in ab18648; 4 new + 57 existing local focused tests passed; test added to independent offline package.
- [ ] Exact candidate hosted four trials each, final inventory/release and full regression/browser/build/independent reload; if timeout persists, narrow measured correction inside 18A.

- [x] Correct exact missing Docker context allowlist entry and add regression for both build/reload, 5 packaging + 4 mount tests green, independently reviewed; 2b9793b.
- [ ] Exact corrected candidate 50602740298 / 50602740293 full hosted gate including all eight benchmark trials, package and independent reload.
- [x] Prepare read-only 18.5 entry acceptance plan and independent gap review (ordinary browser not yet qualified; exact destination before actual inventory, distinct writer OS identity).
- [ ] Execute 18.5-A/B/C/D after 18.4 passes; no Run 19 before separate authorization.

- [x] Prior runtime ab18648 all eight measured trials and regression passed including actual desktop/mobile; source unchanged. Its build failed context, reload skipped. Corrected 2b9793b actual build and all three virtual jobs passed; full local 301 tests (2 skipped).
- [x] Corrected exact regression and independent offline archive reload, finalize OSS05 disposition and 18.4 gate.

- [x] Exact 18.4 corrected candidate 2b9793b: repeated eight trials exact manifests and unchanged image, all four managed queue times under 120 seconds, exact six hosted jobs PASS including independent reload. OSS05 retain verified writer, direct Rsync production adoption rejected. [Final evidence](../docs/RUN_18A.md#final-exact-184-qualification-20-december-2026).
- [ ] 18.5 execute ordinary authorized isolated C and SMB workflow, full/selected import and negatives, browser and package qualification; Run 18 stays open. No Run 19 before separate authorization.

- [x] 18.5-A initial private-only local intent lifetime and exact job lookup, 5 scope/5 packaging tests and independent review, full local 306 total (2 skipped).
- [ ] 18.5-A remaining pre-grant metadata registration, external exact scope bind, actual actor/admin intent, atomic server job admission and strict factory activation; exact hosted qualification of first candidate pending.
- [ ] 18.5-B/C/D genuine HTTPS C+SMB full and selected workflow, negative cases, independent readback/release, screenshot manifest and all ledgers, exact package/reload. No new numbered run.

- [x] Diagnose the first 18.5 hosted candidate benchmark failure. Separate Xel phase instrumentation from comparisons without changing the corpus or deadlines. Focused benchmark suite 11/11.
- [ ] Verify all eight ordinary measured trials, hosted regression and independent offline reload on the corrected candidate.

- [x] Connect the private reviewed import to an existing C observation, exact approved SMB destination, HTTPS operator review and one-use queue admission. Local API regression passed.
- [ ] Qualify the exact desktop whole and mobile subtree workflow against the disposable C authority and independent Samba export, including screenshots and negative-path evidence. Confirm standalone and independent reload before closing Run 18.

## Run 20 repaired Unearth extension (separate candidate, not Run 21)
- [x] Strict detached ext4 artifact validation, pin and fail-closed eligibility (focused local tests).
- [x] TSK-selected volume + Unearth unverified candidate catalog and existing writer (local tests and actual native gate passed).
- [x] Independent actual engines and combined kernel-journal fixture and overwritten-byte controls on exact 55c7377; post-review exact a73a1a8 passed all hosted steps, including existing destination/refused revoked grant.
- [x] Exact focused hosted qualification and final local regression (372 pass, four skip, zero fail). [Evidence](../docs/REPAIRED_UNEARTH_INTEGRATION.md#final-exact-candidate-verification-21-december-2026).
- [ ] Ordinary installed browser, packaging/offline and outstanding strict independent original recovery gate; no promotion until accepted.

- [x] Diagnose missing NIST extent map and test explicit unverified content correlation on original plus duplicate/allocated/erased controls.
- [x] Implement catalog-verified streaming for large Unearth saved images, independent reviews and local 1 GiB direct worker check.
- [x] Exact hosted confined combined 1 GiB NIST catalog/writer, independent TSK, original metadata benchmark (negative exit 2 retained), fork full CI and focused integrated Xel qualification. [Evidence](../docs/REPAIRED_UNEARTH_INTEGRATION.md#exact-hosted-qualification-21-december-2026).
- [ ] Full final installed package/offline/browser and physical qualification, strict metadata-only original gate and multi-TiB performance. Do not promote experimental runtime on focused qualification alone.

- [x] Pin latest qualified Unearth main runtime; preserve safe default, explicit inspection and independent-reference binding; focused adapter tests and independent safety review.
- [x] Exact independent and combined retests of new pin, including default report-only intact/overwritten, explicit inspection, reference-backed full NIST plus negative controls. [Exact hosted PASS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50899741021). Preserve production gates, including original positive metadata-only failure, multi-TiB and installed/offline/browser qualification.

- [x] Implement exact locked fork packaging, provenance, Rust inventory and bounded guest stage; keep explicit experimental opt-in.
- [x] Implement complete current-image pre-publication digest for large cached export, descriptor identity check and cached preview refusal; retain final verification.
- [ ] Verify new exact candidate, independent offline package reload, regression/browser and virtual lab; retain actual negative strict original benchmark and hardware/multi-TiB gates. No production activation.

- [x] Actual installed standalone build and no-network pinned Unearth recovery plus source mutation refusal, runtime `603cc80`; [build workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993626484).
- [x] Exact independent/combined and host-wired HTTPS desktop/mobile Unearth workflow PASS, `86a2077` (runtime-identical test/docs descendant). [Workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50994225419); virtual lab 3/3 PASS.
- [ ] Unchanged broader regression retry after reviewed imaging renewal failure; independent archive load/retest, strict original metadata-only positive and actual physical/multi-TiB qualification remain open.

- [x] Re-pin Xel adapter, OCI build and integration CI to exact Unearth main `eaf4ab743142a1eaf8ec89fc6771d4b51aae9210`; locked Rust 1.89 local build and 12 adapter tests passed (including old provenance refusal).
- [x] Exact new candidate independent/combined TSK/Unearth including actual desktop/mobile and full 1.074 GB NIST: [workflow PASS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257082).
- [x] Exact virtual laboratory 3/3 jobs passed: [workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257036).
- [x] Verify exact new package/offline reload on [unchanged retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257210/attempts/2); preserve original metadata-only and physical/multi-TiB acceptance gates.

- [x] Record exact candidate standalone regression failure after 382 Python tests passed; the independently verified Unearth integration passed separately. [Regression job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257210/job/157688726800).

## Run 20 integration acceptance, 22 December 2026

- [x] Reproduce pause during both local checks and distinguish lost replies.
- [x] Require explicit release confirmation, fresh independent review and unchanged read-only controls.
- [x] Review the correction, run all three workflows and consolidate only the tested revision.

