# Run 16 · Open-Source Component Integration and Architectural Consolidation

Candidate **0.16.0-dev** (19 December 2026). Intake: [post-Run-15 audited main](https://github.com/ManethonSega/Xel-USB-Importer/commit/3b1189ed5f1e91e564459bd21eac4a5683107f2d). **NO-GO for physical originals.** Requirements remain those of the [functional specification](Xel_USB_Importer_Functional_Specification.md) and [independent audit](POST_RUN_15_OPEN_ENDED_AUDIT.md). This run changes the strategy, not the scope. Both C and D+ remain required.

## Objectives and implementation decisions

| Objective | Run 16 delivery / remaining condition |
| --- | --- |
| 1. Map all 44 | [Complete F01–F44 component/ownership map](RUN_16_COMPONENTS.md), each with an acceptance obligation. |
| 2. Identify safe replacement | Consolidated duplicated binary-identity logic into one executable-selection contract; native TSK worker and upstream CLI selection enforce it for packaged runtime. Continue reuse of upstream parsing and imaging; do not replace the safety-critical publication writer with an unrestricted copying command. |
| 3. Underused existing components | Actual independent `fls`/`icat` recovery now exercised beyond Xel-generated data. ddrescue, PhotoRec and TestDisk are retained; TestDisk repair is NOT allowed. SQLite FTS5 capability test added without new dependency or changing production schema. |
| 4. Standalone TrueNAS fit | Three compose examples now select the exact 0.16.0-dev default. C primary guest path; D+ remains gated. Real target tests still 0/12. Packaging includes exact DFTT archives and new qualification in both initial build and independent offline reload. |
| 5. Security, licensing and maintenance | [Dependency decision register](RUN_16_COMPONENTS.md#dependency-decisions-and-maintenance-register); packaged checksum manifest required at native invocation; publication and authority defects still open. No new executable engines installed in the production image this run. |
| 6. Independent test datasets | Added original GPL DFTT #6 FAT and #7 NTFS archives with upstream attribution/licensing and archive SHA-256, image SHA-256/author MD5 and expected file MD5/length. Actual verified TSK 4.12.1 lab test. Mandatory 11 exact cases for future package build/reload; three FAT fragmentation cases remain unresolved. |
| 7. Revise remaining runs | [Original closure-first Runs 17–21](RUN_16_NEXT_RUNS.md), now superseded by [active Runs 17–24](REMAINING_RUNS.md), [component matrix](OPEN_SOURCE_INTEGRATION.md) and [mandatory run protocol](RUN_EXECUTION_PROTOCOL.md). Each next run updates its successor based on actual acceptance. |

## Changes implemented

* `xel_importer/engine_identity.py` unifies diagnostic and execution-time identity verification against the immutable packaged manifest. `tool_engines.tool()` refuses unknown/mismatched path and digest, duplicate/corrupt/missing required manifest. `native_reader._run()` also refuses unverified helper before spawn; ordinary unpackaged dev mode can run without manifest, clearly not a package pass. Build sets `XEL_REQUIRE_TOOL_MANIFEST=1`. No privileged device access, source gate, password, authorization model or database migrations changed. The integrity check assumes a read-only executable filesystem; it is not an atomic exec-FD guarantee or a defense against a compromised privileged host. Tool availability and diagnostics use the same policy; application-specific rights remain necessary. A17 improved, not all F43 or H qualified.
* `deployment/standalone/qualify_dftt.py` uses existing read-only `tsk_argv()` and bounded `native_process.run()` on sealed known raw fixture bytes. The two exact ZIPs are in `tests/data/dftt/` including original license notices. No test image mounted, no repair, no output returned to operator or new physical job route. Only published case IDs and exact archive members read, no general ZIP extraction. Expected MD5s from the original author, not derived from engine output. Source SHA-256 compared before and after; results record length, historical MD5 and actual SHA-256. NTFS uses published inode addresses to qualify data extraction, not arbitrary name recovery. The FAT listing resolves unique deleted entries and accepts loss of deleted first character only for exact case matching in this fixed corpus.
* Regression workflow actually invokes the independent corpus; Docker image includes the archives + qualification script + targeted tests; offline `test_image.sh` runs both qualification and targeted tests on build and reload. Build inventory includes corpus ZIP hashes. Runtime remains network-none for qualification, no host devices. `.dockerignore` limits newly included paths. Compose tag regressions tested; no runtime app UI redesign (only version text).

## Independent evidence, not a feature-completion claim

| Case | Exact | Different | Unavailable | Source changed |
| --- | ---: | ---: | ---: | --- |
| DFTT #6 FAT (6 files) | 3 | 3 | 0 | No |
| DFTT #7 NTFS (8 data cases including one ADS) | 8 | 0 | 0 | No |
| Total | 11 | 3 | 0 | No |

Real local upstream Sleuth Kit 4.12.1 (Debian 4.12.1+dfsg-3 packages), verified package SHA-256 from GPG-verified Debian archive index against installed Debian archive keyring; unprivileged extracted packages (not installed system-wide), local shell launchers pointing at exact extracted binaries and library path. It is not the container runtime binary/version. All 11 expected baseline byte checks pass. Three FAT fragmented files generate the exact *incorrect* MD5s documented by the DFTT author. This confirms why size-only validation and original-path claims are inadequate, not that arbitrary NTFS recovery is finished. These cases are a benchmark, never a global recovery rate or proof of recovery chances for Xel's disks. [Exact result JSON](evidence/run16/dftt-recovery.json).

Tool identity regression: four failures on baseline `tool()` with newly defined contract tests (altered bytes, alternate PATH, malformed/missing manifest, duplicate entries), all pass after wiring. Independent parser launch refusal tested. SQLite FTS5 in-memory capability verified locally (3.55.0). No new production search index or schema.

## Current readiness, using unchanged strict rules

**4 S / 40 P / 0 M**, H01–H12 0 performed separately for C and D+. This is not a paperwork-only run: actual independent recovered bytes, executable identity enforcement, corpus-based package gate and exact compose version fix are measurable advances. However, the original 44 are whole operator-level requirements. F02/F31/F43 advance; F20/F21 gain independent corpus evidence or future test coverage; no entire additional original requirement met. The documented output mutation/escape and release defects remain (A01/A02/A06). Do not use originals. See [44-item status/closure obligations](RUN_16_COMPONENTS.md).

The local environment lacks Docker, browser executable and physical TrueNAS. Exact CI build/reload and screenshot regeneration must be reported separately from local unit/qualification evidence. [Run 16 evidence](evidence/run16/README.md). Historical 0.15.0 screenshot gallery remains clearly labelled; no invented new screenshots. Current dependency advisory/complete license compliance assessment and exact target remain outstanding.

**Subsequent evidence and plan revision:** exact Run 16 [CI run 50516882354](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50516882354) completed all three jobs successfully, including 192 regression tests, actual native engine/corpus, bundle and independent offline reload. [Evidence notes](evidence/run16/README.md). New planning-only revision does not close F or H.
