# Run 17A: Finish the shared safety contract

**Required before Run 18.** Parent: 0.17.0 Run 17 [report](RUN_17.md);
candidate is the commit adding this file, with exact test status in
[evidence](evidence/run17/README.md). Ownership remains F03 F04 F06 F07 F09
F12 F13 F26 F36 F43; findings A01 A02 A04 A06 A07 A08 A09 A10 A17.
No further physical activation. Only disposable images and an isolated,
explicitly approved guest/SMB test share, never Xel's originals/pool/SSDs.

| Slice | Target and verifiable exit |
|---|---|
| 17A.1 | Read Run 17 exact CI and reproduce remaining cases against it, not old code. No new feature work before fix. Run independent negative and positive publication tests for importer, image/map and recovery: ancestor moved between check and rename, output replaced or hard-linked, corruption after earlier entry verification, grant revoke, quota/destination disconnect. Require no completed state for changed trees and no out-of-scope write under the qualified exclusive ACL contract. Reuse shared writer primitives, keep distinct engine mechanics. Verify hashes of actual published names with bounded checkpoint reads, accurate error reports, no replacing rename, no accidental delete. |
| 17A.2 | Prove durable least-privilege destination credential in isolated CIFS, exact authorized subtree and denied sibling, service restart/revocation and genuine ACL/quota failures. Probe and reservation need independent tests; test role denial, durable settings event trail, same-client/other-client login and proxy assumptions. No broadening root request. If architecture or credential change is needed ask Sega before implementing; restrict demo and real share paths independently. |
| 17A.3 | Qualify C guest pre-mount controller/volume exclusion with actual disposable sources, stable identity independent of event epoch, uncertain admission/close/restart quarantine on both authority and app sides, reviewed release only. Compare narrow UDisks2 OpenDevice read-only/exclusive against existing udev/sysfs (deny unapproved/in-use/writable/internal). If no qualified guest or independent ACL lab, mark BLOCKED and request resource/permission, do not bypass. D+ contract remains separately required, not broadened. |
| 17A.4 | Review all native invocation and degraded availability, manifest mismatch/missing-tool refusals; run existing DFTT independent corpus and known fixture recovery (no lowering expected checksum). Execute exact revised CLI/web ordinary path where qualified, full unit/API/native/browser and installed build/reload. Inspect screenshot artifacts, 106 historical states including 12 C/D+ log names; audit visual changes where artifacts available. Update docs, all 44 ledger and exact next Run 18 plan and commit. |

**Tests:** RED first on Run 17 for each new reproduced defect; GREEN on corrected
candidate. Existing Run 17 regressions remain independent acceptance targets.
Follow [protocol](RUN_EXECUTION_PROTOCOL.md), `python -m unittest discover -s tests -v`,
compileall, node check, shell syntax, pip check, exact CI three jobs and
offline test_image build/reload. Read all required Agent Skills at start:
using-agent-skills, planning-and-task-breakdown, spec-driven-development,
source-driven-development, test-driven-development, debugging-and-error-recovery,
security-and-hardening, api-and-interface-design, code-review-and-quality,
doubt-driven-development, incremental-implementation, documentation-and-adrs,
git-workflow-and-versioning, browser-testing-with-devtools, ci-cd-and-automation.
Use existing upstream engines and integration decisions; no runtime network.
If the phase still fails, propose 17B naming actual unresolved cases or block
for explicit user/resource decision. Only successful 17A plus documented
dependencies can unblock Run 18. Actual H tests and original-media use remain NO-GO.

## Execution report 0.17.1

**PARTIAL/BLOCKED, no live acquisition.** Exact input
[22530624](https://github.com/ManethonSega/Xel-USB-Importer/commit/22530624ce53cf0af5df9e774f90177a8433e7b0),
[Run 17 CI 50523529476](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50523529476).
The native CIFS and bundled jobs passed; browser failed and independent offline
reload was skipped. This is not a successful phase acceptance.

| Slice | Implemented/tested in development | Unclosed |
|---|---|---|
| 17A.1 | RED: three false completed results (post-release corruption, hard-linked file, map changed during final read). GREEN: shared single-link publication stamps, bounded final reads and fresh reachable paths, importer verification after confirmed release, second inventory/metadata recheck, fresh named recovery rename; included packaged regressions. | Cannot prevent an external writer moving the parent during the syscall: exclusive ACL containment and actual adversarial CIFS tests still needed. Hash read-back is logical verification, not physical ZFS scrub. |
| 17A.2 | Administrator's space/performance/activation changes atomically save actor, scope, timestamp and before/after; rollback fault tests; denied write probe leaves grant pending. Browser ordinary operator access checks. Expanded isolated CIFS test of sibling denial, hidden/read-only children, ACL loss after reservation, revoke/restart and unmount fallback. | Updated CIFS lab needs exact CI; real per-user/dataset quota, competing writer and durable credential provisioning remain. One service account at configured mount, not impersonation or arbitrary subfolder access; no credential architecture change. |
| 17A.3 | C authority journal independently writes and syncs holder identity before protection/acquisition, clears only confirmed known release, retains uncertain holds across process restart, refuses missing/corrupt state and cleans partially started worker. Root-owned guest-only state, no new capability. | Actual disposable controller guest absent. UDisks2 read-only FD API evaluated against existing sysfs/udev, not integrated or qualified; no broad D-Bus or production permission. Explicit reviewed recovery procedure still needs guest exercise. |
| 17A.4 | Local full suite, actual desktop/mobile fixture browser, additional packaged publication and offline HTTPS audit check; exact DFTT/real native/package/reload rerun required in Actions. | CI on exact new commit, native and screenshot evidence separate from local fixture results; no target H tests. |

### All-44 status

Strict **4 S / 40 P / 0 M**, H 0/12 performed separately for C and D+.
[All 44 explicit statuses and ownership](RUN_16_COMPONENTS.md) are unchanged;
the 10 owned items have the following additional evidence, not whole closure:

| F | New evidence | Remaining condition |
|---|---|---|
| F03 | Atomic admin changes; real-service write check on approval | Durable isolated account/ACL and restart, target authorization |
| F04 | Exact path grant has write probe | Subtree confinement and no fallback on actual CIFS/target |
| F06 | Durable independent pre-protection marker | Actual guest pre-mount RO/ancestry qualification |
| F07 | Restart uncertain holder blocks all C until review | Actual authoritative controller exclusion/reattachment |
| F09 | Service write probe before approval, late ACL loss lab | Real quotas, aggregate reservations and target |
| F12 | Fresh descriptor-relative rename and stamps | Exclusive ACL and independent concurrency containment |
| F13 | Actual named hashes after release, final inventory/rechecks | Real native/CIFS verification of revised path and throughput |
| F26 | Independent holder journal and child cleanup | Real guest uncertain release/review and D+ parity |
| F36 | Separate exact grant and write probe, role and settings audit | Actual isolated credential/ACL lifecycle and ordinary physical route |
| F43 | Fail-closed journal and browser controls; upstream integrity checks retained | Exact packaged native/degraded workflow and production prerequisites |

### Agent Skills and decisions

Read and applied the required 15 skills listed above; baseline inspection,
spec-driven gates, TDD RED/GREEN, security and source-driven comparison,
incremental changes, API/role review, independent doubt-driven review, actual
browser testing, package CI, documentation and Git handoff. No new upstream
dependency, no weakening of physical access restrictions, no scope changes.
Retention of an unresolved authority marker is conservative: restart may
block every C source until local independent review. This is deliberate,
not a UI override. No original data or target was accessed.

[Evidence](evidence/run17a/README.md) and [Run 17B](RUN_17B.md) carry the open
gates. Run 18 remains blocked; additional nominal runs cannot substitute for
an isolated C guest and actual scoped ACL/quota resources.
