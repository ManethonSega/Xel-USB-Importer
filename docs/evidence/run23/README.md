# Run 23 software qualification

## T01 intake, 27 December 2026

Accepted for intake. Main 37d922b differs from consolidation 7b46192 and tested f7f6034 only in documentation and planning. [Baseline receipt](../run22-5/offline-automatic.json) is historical. Keep the [failed attempts and qualifications](../run22-5/automatic-continuation.md) with their original revisions. No hardware evidence is inherited.

| Scope and existing evidence | Owner and outstanding proof |
| --- | --- |
| [F01 to F44 individual tests and unresolved criteria](../../REQUIREMENTS.md), [prior audit findings by ID](../../POST_RUN_15_OPEN_ENDED_AUDIT.md) | T07 owns all earlier software rows, including A01 through A12, A15, A16, A18 and A19. Recheck source identity, recovery and release, multiple sources, timing, publication, policy and permission failures on the exact build. T08 owns the final reconciliation. Preserve 4 S, 40 P pending new evidence. |
| F02, F31, F42, F44 | T02 checks A13. Current Compose tags agree at 0.21.0-dev but tag equality alone cannot identify a build. T03 and T04 check A14 and A17. Guest preparation assumes Docker, TLS and a configured mount. Verify actual startup, changed executables, setup sample and redaction. T05 owns A20. Existing backup precedes migration but each schema step commits separately. T06 checks stopped handover. |
| [E01 to E10, OSS01 to OSS16](../../OPEN_SOURCE_INTEGRATION.md) | T02 owns inventory and provenance for each adopted component. T07 owns operational evidence for E01 through E07 and E10 within the current scope. Preserve E08 exclusions, E09 scope decision and excluded portions of E06. T08 reconciles each component decision. |
| [Five actions](../../REQUIREMENTS.md#core-workflow) | T07 compares nested paths, sizes, copy hashes, complete disk coverage and detached extraction, deleted and reconstructed bytes on the same generated multi-volume source for C and D+ separately. Include data beyond 128 MiB, a contiguous candidate over 64 MiB, more than 4096 matches and a sparse read above 4 TiB. Preserve resource containment and image integrity. |

Expected Actions jobs are standalone regression, build and independent reload (including both packaged mounted HTTPS steps), virtual USB, ZFS, CIFS and Run 21 format integration. Check actual job steps, versions, archive inventory, companion files and gallery. At intake the two package steps skip the Run 23 ref and Run 21 only follows main pushes or PRs. No skip counts as proof.

## Method

The task matrix in [Run 23](../../RUN_23.md) governs closure. Use focused tests before candidate qualification, independent known bytes and a consolidated review. Do not mix builds or use original disks.
