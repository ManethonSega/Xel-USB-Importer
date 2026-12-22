# Run 20 integration decision

22 December 2026 · [Xel implementation c9fc252](https://github.com/ManethonSega/Xel-USB-Importer/commit/c9fc2520f6d950cad3997efdfcb6e7009aa80e0b) · [Unearth eaf4ab7](https://github.com/ManethonSega/Unearth/commit/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210) · [Operating procedure](RECOVERY.md#experimental-repaired-unearth-extension-run-20)

## Decision

**Accepted for development on validated saved images.** All seven GitHub Actions jobs passed on the first attempt for the corrected implementation. Both engine integrations and their combined workflow are included in the offline development package. Original media and production deployment remain blocked.

The Sleuth Kit validates the volume and handles allocated files. The packaged Unearth fork provides optional named ext4 searches on eligible saved images. GNU ddrescue handles disk imaging. The extension requires explicit enablement, a verified tool manifest and private staging. It cannot authorize raw device access.

The work branch at `683734e` contained candidate `0fa54cd` plus two documentation commits. The correction descends from both. The promotion path uses fast-forward updates from the Run 19 main baseline `556837e`, preserving all commits. The work and candidate names are retained for history and the branch-specific integration workflow. Use `main` for subsequent development.

## Consolidated history

[All five branch tips](REPOSITORY_STATUS.md#run-20-branch-consolidation) are included in `main`. The original [upstream experiment](UNEARTH_EVALUATION.md) remains test-only. Its negative findings explain the distinction between identifying a candidate and verifying original bytes. No runtime or packaging code changed during consolidation.

## Pause and Resume

[The original failure](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257210/job/157688726800) followed 382 passing Python tests. The browser attempted to renew an interrupted image. The combined renewal guard rejected it. [The same revision passed on retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257210/attempts/2). The old log does not identify which predicate failed.

The regression test reproduced a specific race. A pause can invalidate permission immediately before a control request or after its reply. Previously, a local denial disconnected the channel and lost the opportunity to prove release. The reader now blocks subsequent reads and checks under its lock, even if permission returns. It keeps the synchronized channel solely for owner cleanup. The native process stops and the application closes the source descriptor before requesting release. Only an explicit positive acknowledgement can confirm release. A broken exchange disconnects immediately so that a late response cannot count as confirmation. Unconfirmed release or uncertain native shutdown still quarantines the source.

Resume still needs fresh operator intent, a new independent receipt, unchanged source and destination, and verified retained image and map digests. Preserve interrupted files if any of these checks fail. Never bypass quarantine.

## Verification

- The baseline failed ten pre/post denial cases. The final regression tests cover successful release, negative, missing, truncated and lost acknowledgements, denial after permission returns, deferred cleanup and ambiguous control responses.
- Local focused suite ran 95 tests, 93 passed and two socket tests were skipped due to executor restrictions. The hosted runner provides the real socket and CIFS checks.
- Independent review caught an early-release ordering risk before commit. The revised implementation passed both independent and second-model review. A disposable descriptor check confirmed the owner controls release. No change to privileges, dependencies, storage format, source permissions or retry bounds.
- Reproduce the deterministic cases with `PYTHONPATH=tests python -m unittest test_persistent_reader.PauseReleaseTests`. The real HTTPS pause, revoke, reauthorize, renew and resume sequence runs in the isolated loopback CIFS step of the standalone workflow.

| Workflow | Result | Evidence |
| --- | --- | --- |
| [Standalone](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445446) | 3/3 passed. All 384 Python tests, including both socket tests, passed. The HTTPS browser resumed capture, validated the map and passed independent server byte comparison. The fresh runner loaded the package and verified the offline installation. | [Regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445446/artifacts/17559396141) · [Build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445446/artifacts/17557856698) · [Reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445446/artifacts/17560536338) |
| [Virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445467) | 3/3 passed on disposable sources. | [USB](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445467/artifacts/17556144673) · [CIFS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445467/artifacts/17558080557) · [ZFS and SMB](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445467/artifacts/17555289424) |
| [Unearth and TSK](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445481) | 1/1 passed. 576 Rust tests, 12 adapter tests, independent TSK and journal checks, four combined intact and overwritten cases, full NIST image and desktop/mobile search. | [Reports and screenshots](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445481/artifacts/17558106538) |

The 1,073,742,336-byte NIST image remained unchanged. Content correlation found the exact 712-byte `Botein.txt` against the supplied reference (SHA-256 `ff736588517912e854040ac0616ffe966f6cb915fc1fce5247579ac3e6f7d2db`). The independent metadata-only benchmark returned exit 2, which the workflow explicitly records as a negative result.

The [development bundle artifact](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51082445446/artifacts/17558525490) has GitHub archive SHA-256 `d2f7476973e5f8f90de1a6825ce465e8d17f80e42582274f836ec79708f82c89`. The runtime image ID is `sha256:c6453f4d049a4a0e57691dcc0c36fb18e7b24a27b91b4edaae2dcb1088808dea`. Downloadable artifacts can expire.

## Remaining scope

The named NIST result relies on an independent path, length and SHA-256. The strict metadata-only positive benchmark remains open. Overwritten bytes stay unavailable for verified export. Explicit inspection may expose unverified bytes. The 4 TiB design ceiling does not establish multi-TiB performance. The content-correlation search retains its 512 MiB selected-volume limit.

No change to the [44 software classifications](REQUIREMENTS.md) (4 complete, 40 partial, 0 missing), extended obligations, or [H01 through H12](ACCEPTANCE.md) for either method. Physical Option C and D+ are untested. Original media and production remain blocked. [Run 21](REMAINING_RUNS.md#run-21-recovery-explorer-advanced-formats-previews-and-operator-workflow) inherits search provenance, preview restrictions and the open metadata benchmark. It has not started.

## Engineering record

- using-agent-skills, context-engineering, planning-and-task-breakdown, source-driven-development and git-workflow-and-versioning guided branch ancestry, isolated worktree and protocol tracing.
- debugging-and-error-recovery, incremental-implementation, test-driven-development and code-simplification isolated the control change and the failing cases.
- api-and-interface-design, deprecation-and-migration, security-and-hardening, doubt-driven-development and code-review-and-quality guided protocol compatibility, invalid receipt tests and review of release ordering.
- frontend-ui-engineering, browser-testing-with-devtools, ci-cd-and-automation, documentation-and-adrs and verification-before-completion guided the existing hosted browser checks, evidence review and operator handoff.
