# Run 23 software qualification

**Latest assessment.** [Run 23F results, exact package and decision](run23f.md) supersede earlier measurements only where stated. T01 through T06 retain their original evidence.

## Decision on 27 December 2026

**The five actions passed on C and D+ in prepared disposable labs. Software release is on hold.** The [initial installation candidate](https://github.com/ManethonSega/Xel-USB-Importer/tree/addf3178a92f2617f6131840b8cb452362ede82e) updates the recovery and preview programs and corrects two interruption paths. See [installation and handover](installation.md), [advisory assessment](applicability.md) and [setup procedure](../../RUN_23_SETUP.md). Earlier results remain scoped to their respective builds. No server, original drive or physical qualification was used.

| Operator action | C | D+ | Independent reference |
| --- | --- | --- | --- |
| Browse the attached volume and nested folder | [Pass](run23-connected.png) | [Pass](dplus-connected.png) | Second volume, DOCS, OTHER.TXT, 19 bytes, return to root |
| Copy all accessible files to the SMB destination | Pass | Pass | Both file paths, exact bytes and empty directories |
| Create a complete image on the same read-only loop | Pass | Pass | 142,606,336 bytes including the partition table, full coverage, independent whole-image hash, map validation and confirmed release |
| Detach, reopen, browse and extract | [Pass](run23-saved.png) | [Pass](dplus-saved.png) | Complete tree and a separate one-file extraction. No sibling leaked into the selection |
| Recover deleted and unnamed bytes | Pass | Pass | Deleted text from FAT metadata and signature at 134 MiB. Both exports checked independently and saved image hash unchanged |

**Current qualification.** All nine application jobs on [addf317](https://github.com/ManethonSega/Xel-USB-Importer/tree/addf3178a92f2617f6131840b8cb452362ede82e) passed, including [independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52132418938/job/161216342118). The separate [installation matrix](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52136881593) passed eight of eight trials. The [source checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52136881570) verified the dependency corrections. [Exact inputs and results](installation.md#candidate-addf317) supersede earlier application and installation trials. The original software register still requires more than the five operator actions.

**Task register.** 6 of 8 tasks meet every listed dependency and observation. This is separate from the five workflow tests. Strict software assessment remains 4 S, 40 P and 0 M. Run 24 remains unstarted at C 0/12 and D+ 0/12.

| Task | Result | Closure basis or specific missing proof |
| --- | --- | --- |
| T01 | Accepted | [Intake](#t01-intake-27-december-2026) and [scope reconciliation](#software-reassessment) |
| T02 | Accepted | [Exact archive](receipt-addf317.json), verified sources, signed update simulation and [advisory assessment](applicability.md). Retain the distributor records and maintain external platform prerequisites separately. |
| T03 | Accepted | [Installed C](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52136881593/job/161216449143) with the normal guest web entry point, generated USB observations, trusted LAN wizard, missing prerequisites, exact server bytes and confirmed release. |
| T04 | Accepted | [Installed D+](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52136881593/job/161216449037) with disabled helper, administrator changes across restarts and a separate restricted generated peer on the same state. The web service received no device or capabilities. |
| T05 | Accepted | [Disposable migration, recovery and rollback](#t05-migration-and-rollback) |
| T06 | Accepted | [Both installed handovers](installation.md#clean-installation-and-handover). Live state and wrong owner denied. Fresh port and root checks, previous mode refused, state preserved and exact rollback verified. |
| T07 | Open | [Run 23F](run23f.md) adds two-drive, connected-scan and capacity evidence to the five actions. Clean installs and handover passed. The [full software register](#software-reassessment) includes additional functionality beyond the five actions. No waiver of these requirements is assumed. |
| T08 | Open | [Hold decision recorded](run23f.md#t08--release-decision). Consolidated review and corrections completed. The archive identifies the tested development candidate. Release handoff requires T07. |

## T01 intake, 27 December 2026

Accepted for intake. Main 37d922b differs from consolidation 7b46192 and tested f7f6034 only in documentation and planning. [Baseline receipt](../run22-5/offline-automatic.json) is historical. Keep the [failed attempts and qualifications](../run22-5/automatic-continuation.md) with their original revisions. No hardware evidence is inherited.

| Scope and existing evidence | Owner and outstanding proof |
| --- | --- |
| [F01 to F44 individual tests and unresolved criteria](../../REQUIREMENTS.md), [prior audit findings by ID](../../POST_RUN_15_OPEN_ENDED_AUDIT.md) | T07 owns all earlier software rows, including A01 through A12, A15, A16, A18 and A19. Recheck source identity, recovery and release, multiple sources, timing, publication, policy and permission failures on the exact build. T08 owns the final reconciliation. Preserve 4 S, 40 P pending new evidence. |
| F02, F31, F42, F44 | T02 checks A13. Current Compose tags agree at 0.21.0-dev but tag equality alone cannot identify a build. T03 and T04 check A14 and A17. Guest preparation assumes Docker, TLS and a configured mount. Verify actual startup, changed executables, setup sample and redaction. T05 owns A20. Existing backup precedes migration but each schema step commits separately. T06 checks stopped handover. |
| [E01 to E10, OSS01 to OSS16](../../OPEN_SOURCE_INTEGRATION.md) | T02 owns inventory and provenance for each adopted component. T07 owns operational evidence for E01 through E06 and E10 within the current scope. See the E05 and E07 deferrals below. Preserve E08 exclusions, E09 scope decision and excluded portions of E06. T08 reconciles each component decision. |
| [Five actions](../../REQUIREMENTS.md#core-workflow) | T07 compares nested paths, sizes, copy hashes, complete disk coverage and detached extraction, deleted and reconstructed bytes on the same generated multi-volume source for C and D+ separately. Include data beyond 128 MiB, a contiguous candidate over 64 MiB, more than 4096 matches and a sparse read above 4 TiB. Preserve resource containment and image integrity. |

Expected Actions jobs are standalone regression, build and independent reload (including both packaged mounted HTTPS steps), virtual USB, ZFS, CIFS and Run 21 format integration. Check actual job steps, versions, archive inventory, companion files and gallery. At intake the two package steps skip the Run 23 ref and Run 21 only follows main pushes or PRs. No skip counts as proof.

## Method

The task matrix in [Run 23](../../RUN_23.md) governs closure. Use focused tests before candidate qualification, independent known bytes and a consolidated review. Do not mix builds or use original disks.

### Execution record

| Practice | Application and evidence |
| --- | --- |
| using-agent-skills, context-engineering, planning-and-task-breakdown, spec-driven-development, constraint-driven-development | Reconciled the [scope](../../REQUIREMENTS.md#core-workflow) and [task dependencies](../../RUN_23.md) with the operator decisions before evaluating the evidence. Preserved H01 through H12 for each method. |
| source-driven-development, security-and-hardening, doubt-driven-development | Compared [upstream fixes](applicability.md), actual packaged versions, loader evidence, signed upgrade simulation and release hashes. |
| incremental-implementation, test-driven-development, debugging-and-error-recovery, code-simplification | Reproduced the virtual disk and late directory issues in the [guest tests](../../../tests/test_run6.py) and [release tests](../../../tests/test_run225_service_stop.py). Reused shared inventory reconciliation. |
| api-and-interface-design, frontend-ui-engineering, browser-testing-with-devtools, observability-and-instrumentation | Tested the HTTPS API, administrator control, actual setup screens, denied states and redaction in the [browser](../../../tests/lab_operator_browser.py) and [installation](../../../tests/lab_run23_install.py) drivers. |
| performance-optimization, deprecation-and-migration | Repeated the [large scan](#recovery-scale). Checked preserved state on [upgrade and rollback](#t05-migration-and-rollback). |
| code-review-and-quality, git-workflow-and-versioning, documentation-and-adrs, ci-cd-and-automation, shipping-and-launch, verification-before-completion | Used a consolidated review, separate application and test revisions, independent archive checks and a [setup and rollback procedure](../../RUN_23_SETUP.md). |

## Candidate and corrections

The [software under test](https://github.com/ManethonSega/Xel-USB-Importer/tree/435233ca34391e8b2f1cae3c62c0f797469664da) has tree `dbda723338bbb380bedb370bd1b83aa3f8d72d77`. Changes to this evidence record are separate from that runtime.

* [First packaged attempt](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52106657769/job/161119888457) failed because the NIST qualification still expected the old denial of native recovery on large input. The [replacement check](../../../tests/qualify_large_unearth.py) requires a matching PNG and FAT16 geometry beyond 128 MiB plus revalidation of the source.
* [Second attempt](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52107470061/job/161122494539) passed those checks and the six earlier D+ cases. The new D+ wizard check ran before the scoped CIFS grant. Now the test verifies zero accessible roots first and checks the wizard after approval. Independent reload was skipped on both failed candidates.
* [Third attempt](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52108747119/job/161126580482) stopped the extended C test at its original 180-second subprocess deadline. The [previous shorter sequence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52107470061/job/161122494231) took about 181 seconds including startup. Keep all existing source deadlines. The new 480-second test deadline covers post-detachment work including selected and signature exports, with diagnostic checkpoints. The next revision also captures the folder views on both methods.
* [Fourth attempt](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52109903749/job/161130248038) passed detached image verification and folder navigation. At the 60-second browser assertion the first recovery was still running, with 19 of 38 bytes verified. The [small regression](../../../tests/test_run23.py) measured 162 SQLite opens for a single export. Apply the existing worker-local connection pool to signature scanning and recovery. Each transaction still checks the database inode, reads current grants and closes its cursors. No grant decision or source bytes are shared across jobs. The new test requires fewer than ten opens for that export and rejects a revoked user. Both paired browser tests now allow 180 seconds for a separate recovery job. This does not extend an acquisition grant.
* Independent review of the database change included revocation from a second connection during scan and export. Both stopped before publication. 41 focused tests passed with `PYTHONPATH=.:tests python -m unittest test_run23 test_recovery_scan test_run225_worker_scope test_run5 test_run10`.
* The consolidated review identified the need to prove physical loop detachment rather than reuse equal payloads. The revised C supervisor hands off the same generated loop between separate profiles, reopens it exclusively, checks identity, removes only its verified private alias, and detaches it. D+ disables the helper before independently releasing its generated loop. Additional review covered stale preflight receipts, private backups, native scan windows, late catalog pages and the handover regression below. This was code review. Hosted integration tests supply the independent runtime observations.

## T05 migration and rollback

**Accepted on disposable databases.** Sega authorized the additive paged-results table. A failing migration after schema 14 left the database at 14. Retry installed schema 16. The schema 15 backup survived a changed-state retry, and the newer content-addressed backup restored the second state. Existing backup corruption and nonempty restore cases still refuse. The [round trip](../../../tests/test_run23.py) compares device registry, media, settings, job queue order, history, completed report event, IDs, image ranges, chunk hashes, catalog, task records and the inode and digest of the image, map and partial output. It tests repeated initialization, both stopped switches and clean restores of both modes and the earlier schema. Pending work becomes interrupted, attachments and one-time grants expire, and a replacement directory at the old name fails review.

The initial handover accepted a worker without a release. The corrected switch checks the stopped lock, current mode, preflight connection, operator and exact receipt, mounted release, quarantine and running jobs before backing up. A prior test expected the invalid transition. The [revised test](../../../tests/test_importer.py) requires refusal, preserves C, then proves reservation retention on independent backup and restore. The unchanged and mismatched preflight receipts have separate regression cases.

| Local checks on the candidate tree | Result |
| --- | --- |
| `PYTHONPATH=.:tests python -m unittest test_run23.StoppedHandover test_importer test_run5` | 36 passed |
| `python -m unittest discover -s tests` | 806 discovered, 779 passed, 27 skipped, 0 failures. Environment-dependent skips have no acceptance credit. |
| `node --check xel_importer/static/app.js` and `node tests/test_run225_progress.js` | Passed |

## Recovery scale

* [Long candidate experiment](long_candidate.py), run with `PYTHONPATH=.:tests python docs/evidence/run23/long_candidate.py` from the checkout. Queued registration, complete built-in signature scan and verified export from a generated 1 GiB sparse raw file. One signature begins at 96 MiB and crosses 128 MiB, the other starts at byte 1,073,741,312 in the final sector. The exported 84,934,675 bytes matched SHA-256 `adca9574ee4752cbc14a6b63a8c33bbdeca5e55e1b9486f7e4cbbd381c3efd6d`. Source SHA-256 before and after was `b8924fc7581f343d8398c5446ab21ccd68b1c58bae6cadfcd19588808c67badb`. This is a byte-pattern test, not a document decoder test.
* Repeated with `--large`. All 8,589,935,104 logical bytes were scanned, including a match beginning at byte 8,589,934,592. The 84,934,675-byte export matched the same digest. The image retained SHA-256 `999dfa0a76b13169334dfbac062202d231f06c9cc25f64fb1a6fcac4679bd0b2`. Local end-to-end time was 559.8 seconds before worker connection reuse and 376.1 seconds on 435233c including setup, hashing, search and export. These are single observations on a shared runner. The source was sparse local storage. This is neither physical USB capture nor a NAS speed forecast.
* [Paging and address tests](../../../tests/test_run23.py) preserve 5,001 matches and recover the last one after restarting the scan service. Tests deny a different user, reject a chunk with the wrong digest and preserve earlier progress on low space. A sparse read at 5 TiB plus 511 bytes exercises the verified reader with a constructed digest catalog. It does not hash or scan five terabytes. Whole-device size checks now use the signed I/O range. Selected domain policy is unchanged.
* The [operator guide](../../RECOVERY.md#limits-of-this-build) explains remaining worker, output, filesystem and format restrictions. Digest storage grows with image size. A 4 MiB chunk requires a 32-byte digest, about 8 MiB per TiB in a single SQLite value. Large-image turnaround and the host's maximum practical catalog size remain unmeasured. There is no unlimited recovery guarantee.

## Software reassessment

Treat the [original specification](../../Xel_USB_Importer_Functional_Specification.md) as the acceptance criteria. The [historical per-ID audit](../../POST_RUN_15_OPEN_ENDED_AUDIT.md) identifies the original findings. The current [scope](../../REQUIREMENTS.md#core-workflow) overrides comparisons. No additional strict promotions are claimed. **4 S, 40 P, 0 M** measures the breadth of verified obligations, not a percent-complete estimate.

| IDs | Latest evidence and outstanding software proof |
| --- | --- |
| F01, F30, F38, F41 | Retain S for offline assets, retention, duplicate awareness and resource profiles. No automatic cleanup or duplicate merge was introduced. |
| F02, F42 | The installed LAN wizard led to a verified import. Generated peer and port checks cannot prove the wizard provisions and reports every external host service or offers a complete guided hardware test import. |
| F03, F04, F36 | Installed grant requests and post-switch root revalidation passed on both methods. Repeat mid-publication server-side rights withdrawal and moved-folder refusal across installed writers. |
| F05, F06, F07 | Generated device events, kernel read-only checks and releases cannot prove the clean installer supplies the boot, app and pool inventory or owns all automount and port state. |
| F08, F10, F11, F37 | The two-volume reference is FAT16. Other supported formats, hidden names and deep trees have separate tests. The native tree has depth and entry limits. The full and selected workflow still needs a single installation across those layouts. |
| F09, F12, F13 | Compare independent CIFS results and failure tests. Repeat permission withdrawal, exhausted quota and destination-replacement faults across all installed writers including image and recovery output. |
| F14, F15, F16 | Generated loops test whole, selected, interrupted and cancelled captures. A clean user installation still needs large damaged-source acquisition, retry accounting and independent retained map validation across reconnect. |
| F17, F18 | Raw registration and verified extraction are covered. Large directories still rely on a bounded native inventory. There is no complete large-tree identity and extraction qualification across every supported layout. |
| F19, F20, F21 | Run 23F adds direct deleted-record scanning. FAT deleted names, contiguous carving and limited native engines are distinct. No general free-only coverage across filesystems, full native type selection or reliable metadata reconstruction for overwritten entries. |
| F22, F23, F24 | C now has two guest profiles and D+ has separate slots. See the [two-drive walkthrough](run23f.md). Mixed concurrent workloads, independent progress and pause/resume on all routes remain open. |
| F25, F26 | Retain the [22.5 interruption matrix](../run22-5/automatic-continuation.md) for matching unchanged mounted paths only. Confirm release through the installed supervisors across loss of source, worker and service. |
| F27, F28 | Stored reports, progress and notification tests exist. Reconcile all final outcomes, including interrupted recovery and denied publication, with the displayed alerts and exported records on the installed profiles. |
| F29 | Enforced web limits and resource read-back do not establish an aggregate ceiling across separate host, guest, native and mounted workers under concurrent load. |
| F31, F32, F33 | Shared offline image, method-specific companions and stopped switching exist. Clean end-to-end provisioning of both source environments and exclusive transfer of device ownership remain separate from loop tests. |
| F34, F35 | Physical registry confidence, repeated device recognition, remembered authorization and withdrawal on changed slots need a complete installed lifecycle. |
| F39, F40 | Scheduled work and detached manual recovery with parent linkage are separate tests. No proof of the complete scheduled or chained workflow through interrupted acquisition on both methods. |
| F43, F44 | The installed switch refused changed port observations and stale authorization. Rollback restored the application state. The external helper configuration and recovery of an interrupted imaging job after a complete platform rollback still need integration evidence. |

### Components and operating scope

Retain the [upstream register](../../OPEN_SOURCE_INTEGRATION.md) and [format decisions](../../RUN_21.md#candidate-engine-decision-matrix). OSS01 to OSS05 cover ddrescue, TSK, PhotoRec, TestDisk and rsync. The new windows are internal to the broker. OSS06 and OSS07 retain the automount exclusion and restricted SMART policy. Unknown health stays unknown. OSS08 is local FTS5 with paged signature records. OSS09 and OSS10 remain evaluation-only. OSS11 and OSS12 retain confined preview roles. OSS13 through OSS16 remain design references. Approved replacement builds retain the same tool roles. The old NTFS shared library is replaced by a statically linked copy in the recovery tools. Web privileges are unchanged.

E01 and E03 gain explorer navigation and persistent scan pages. Native search still restarts after interruption. E02 and E06 keep the bounded preview and ordinary media evidence. E04 and E05 remain limited by acquisition qualification, damaged media, filesystem support and the native output budget. On 27 December 2026 the owner deferred advanced APFS, HFS+ and ReFS recovery under E05, plus BitLocker unlocking and VHD, VHDX and DMG under E07. Keep the historical evaluations and exclude those deferred items from release scoring. E08 and the excluded portions of E06 and E09 are out of scope. E10 retains local browser and local session evidence, without assuming portability of a running scan. The six excluded capabilities are absent from acceptance scoring.

## Hosted qualification

The results below cover the original 435233c build. See [the corrected package](installation.md#candidate-addf317) for the current checks.

[D+ packaged trial on 52837a9](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52108747119/job/161126580800) passed the two-volume detached round trip and independent extracted and carved byte comparisons. The C timeout prevented the reload for that revision.

### Original candidate

[Standalone qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018650) · [Virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018583) · [Format integration](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018618)

The [independent reference](../../../tests/lab_run23.py) is a 142,606,336-byte MBR disk with two FAT16 volumes. It contains two different 19-byte files under DOCS, empty directories, one deleted text record and a PDF marker starting at 140,509,184. Expected whole-disk SHA-256 is `6b533ff3d4db119cc162294aa419c528ef3dec52c5683bdf7fa41d7e6ebf4f61`. Each method uses one generated read-only loop for import and then capture. They use separate prepared application states for these jobs. Changing a lab profile does not reproduce an ordinary single-installation handoff. The recovered data comes from the acquisition job's image, never from a replacement image.

The browser drives grant requests, folder navigation, full import, capture, allocated extraction and named deletion recovery. Authenticated API requests in that session exercise verification, signature search, preview, catalog lookup and two further selected exports. The server-side test compares the two complete trees, the single selected second-volume file, the deleted bytes and the carved marker. The marker is synthetic. A matching signature does not establish a valid document.

[C regression and browser evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018650/job/161133814171) passed the shared loop, both releases, detached inspection and queue verification, navigation, full and selected extraction and recovered bytes. The browser comparison covered 1280 × 900 and 390 × 844 separately. The unit step ran 806 cases, 804 passed and 2 skipped because qemu-img and confined FFmpeg were unavailable in that step. The dedicated format job runs separately. The selected acquisition over 4 GiB in the regression log is a different fixture.

[Regression capture index](gallery-17977126973.json) covers 142 decoded PNGs. The [connected](run23-connected.png) and [saved](run23-saved.png) views both show volume-02 / DOCS / OTHER.TXT at 19 bytes. The narrow closed source selector shortens its visible text at this width. The full label is available in the menu. Folder navigation does not narrow the default all-files selection.

[D+ build and browser evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018650/job/161133813735) passed the same disk hash, release, detached image, selection and signature assertions. See the [D+ source](dplus-connected.png) and [D+ image](dplus-saved.png). The [build gallery](gallery-17977384418.json) contains 46 mounted-profile captures and 18 dynamic D+ captures, including six added for Run 23. The packaged trials include full and selected GPT FAT16, FAT32, exFAT and NTFS imports, simultaneous D+ operations, mid-job disable, crash recovery, uncertain release and original backing hashes. The ordinary packaged D+ test also denied live switching, then switched D+ to C to D+ offline with separate backups.

[Virtual USB](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018583/job/161133813335), [ZFS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018583/job/161133813700), [CIFS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018583/job/161133813717) and [format integration](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018618/job/161133813737) passed. Keep the virtual USB fault trial separate from the two-volume loopback browser trials.

### Independent reload and continuity

The [independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018650/job/161141853725) matched the receipt and repeated the native and application checks. The C companion denied a non-VM. The installed D+ helper started disabled, retained the enabled preference through restart and stayed off after disable and another restart. Both device-free Compose installations passed trusted HTTPS login, tool fingerprints, CPU and memory read-back, restart and state retention after removal. Their physical setup indicator remained blocked. The separate D+ workflow repeated the complete detached trial and stopped handover. Both packaged GPT routes and the D+ crash and simultaneous-slot tests ran successfully on reload. [Reload gallery](gallery-17979216781.json).

The [supplemental profile job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52113822398/job/161142694855) at [ed8da86](https://github.com/ManethonSega/Xel-USB-Importer/commit/ed8da867f5367e9fd3c0a3da14abbef4d0da4593) changed only the test and workflow trigger. It passed C whole, C selected, D+ whole and D+ selected automatic returns. In each case the test interrupted after the first verified volume, reconnected with a fresh process, and required the original output identities and all four volume checks without a second sign-in or approval. These return cases use authenticated API requests and the ordinary service. They are separate from the Playwright interaction cases and did not load the packaged image.

The [ordinary gallery](gallery-17979191720.json) matches all 64 [earlier filenames](../run22-5/browser/automatic-gallery.json). No view was dropped or added in this comparison. Nineteen captures changed dimensions, including 15 preflight views with the explorer controls and four live progress views. Seven were byte-identical. Dynamic status, layout and timing prevent using PNG identity as a functional pass criterion. The separate packaged gallery skips 18 ordinary profile views by design. The supplemental job includes them.

## Package and dependencies

The [development archive](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018650/artifacts/17977852419) is time-limited. [Receipt](receipt.json) records the source revision, ZIP, raw archive, base and loaded image, manifest, inventory, native reader and three companion digests. The ZIP matched its GitHub digest. The raw archive was 729,704,960 bytes. A separate local [audit](../../../tests/audit_run225_archive.py) used the build's manifest digest. It compared 53 layers, 84 application files, the native reader, rsync and blkid and companion counts of 46, 104 and 100. Exact byte matching does not authenticate a publisher.

The dependency inventory digest matches [the Run 22.5 receipt](../run22-5/offline-automatic.json). The CycloneDX 1.5 inventory has 468 components. The [tool lock](../../../deployment/standalone/run225-tool-lock.json) ties rsync 3.5.0+ds1-0+deb12u1 and util-linux 2.38.1-5+deb12u4 to source and executable digests. The installed inventory includes gddrescue 1.27-1, Sleuth Kit 4.11.1+dfsg-1+b1, TestDisk and PhotoRec 7.1-5+nmu1, FFmpeg 7:5.1.9-0+deb12u1 and libraw20 0.20.2-2.1+deb12u2. Keep the [component and license register](../../RUN_16_COMPONENTS.md), [notice and distribution instructions](../../../deployment/standalone/README.md) and source records with any candidate. No production redistribution was tested.

### Advisory decision

The following was the initial decision on 435233c. See [subsequent corrections](installation.md) and [current exposure review](applicability.md).

[Raw build evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52111018650/artifacts/17977384418) and the [grouped index](advisory-index.json) preserve the public version query. The [build-only check](../../../tests/audit_run23_dependencies.py) submitted 369 public package versions and returned 869 advisory identifiers against 90 package versions, comprising 857 Debian matches and 12 PyPI matches. Versions in build tools and transitive libraries are included. These are potential matches, not a count of confirmed defects in Xel. The check is not a severity or reachability analysis. Private source files, SBOM, images and filenames were not submitted.

Keep release on hold. Prioritize packages used to process source bytes, including the filesystem reader, filesystem detection and preview tools. Distinguish installed binaries from other binaries built from the same Debian source. Check fixed versions and distribution patches against the pinned inventory. Record affected functions, exposure, severity and disposition before making a security decision. Isolation alone does not close an advisory. Also review host kernel, Docker, Compose, CIFS client, emulation tools, helper prerequisites and non-registry native components separately. These are outside the version query.

For a patch, stage a reviewed source revision and hashes, retain licenses and notices, regenerate the inventory, rerun affected tests and repeat the complete build and clean reload. Keep the prior verified archive and matching stopped backup until rollback passes. The OS repository state and prerequisites are not fully frozen by this application archive. Never download an update at application startup. See [installation and rollback](../../RUN_23_SETUP.md).

## Earlier runner evidence

Earlier evidence below belongs to 52837a9. Only results for the latest candidate count toward release.

* [Virtual USB](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52108747198/job/161126580794) passed in an emulated Debian guest. The authority crash quarantined the exact holder and the backing files were unchanged.
* [ZFS and SMB](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52108747198/job/161126581002) and [independent CIFS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52108747198/job/161126581010) passed. Coverage includes server quota loss, competitor, moved parent, denial, revoked access, restart and refusal to write to local storage after unmount.
* [Format integration](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52108747130/job/161126580494) passed, including confined LibRaw and FFmpeg derivatives. This does not turn the evaluated image formats into supported runtime options.
