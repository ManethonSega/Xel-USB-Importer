# Mandatory Development Rules

1. NEVER introduce restrictions, limitations, artificial
   ceilings, approval processes, authentication mechanisms
   or activation requirements without my explicit approval.

2. NEVER remove, hide, simplify or disable existing
   functionality without my explicit approval.

3. Simplicity means reducing user effort while preserving
   functionality and user control.

4. Distinguish genuine technical limitations from engineering
   preferences. Never present preferences as requirements.

5. Resource settings must remain user-configurable within
   actual hardware and operating system capabilities.

6. Development tests, laboratory restrictions and qualification
   procedures must never become production usage requirements.

7. Preserve existing essential data protections. Any additional
   protection that restricts functionality requires approval.

8. Before implementation, disclose any proposed changes that
   affect functionality, accessibility, permissions, resource
   limits or user workflows.

9. Test complete real-world user workflows. Passing individual
   automated tests does not establish functional completion.

10. Never declare a feature complete when its implementation
    remains inaccessible, simulated, disabled or unfinished.

11. Maintain a cumulative requirements register. Every update
    must preserve previously approved functionality unless
    explicitly superseded.

12. When my instructions are clear, implement them faithfully.
    Do not silently substitute your preferred solution.

13. Before delivery, audit the implementation against the
    original requirements and disclose every deviation.

14. Design for a nontechnical end user who must be able to
    install, configure and operate the application independently.

## Run 23H-R5 | 1 January 2027

[32 requirements and evidence](docs/R5_ACCEPTANCE.md) · [Control audit](docs/RUN_23H_R5_CONTROLS.md) · [Setup](docs/TRUENAS.md) · [Screenshots](docs/screenshots/run23hr5/README.md)

Keep scan completion separate from export completion. Save each checkpoint with its candidates and retain per-file export receipts. Preserve named filters and result lists, selection review, sector inspection and the option to retry recovery on an already verified image. Reuse the evidence linked above within its stated scope. Keep jobs on the server across browser closure. Preserve request identity, saved lists, partials and per-job reports. Keep normal copying and destination browsing in File explorer. Keep Fast and Advanced searches, saved image results, selection and recovery together. Preserve manual recovery tools, verified partials, private storage, scoped grants, per-drive access and the R4 continuation rules in C, D+ and Combined. Distinguish VM allocation from app limits. Retain the reduced testing scope and the boundaries of the virtual client, simulated drive and installed package checks. No production deployment or automatic successor.

## Run 23H-R3 | 31 December 2026

[Delivery and evidence](docs/RUN_23H_R3.md) · [Approved scope](docs/RUN_23H_R3_PLAN.md) · [Setup and recovery](docs/TRUENAS.md)

Keep the original [44 product functions and 16 tasks](docs/RUN_23H_RESULTS.md), [repairs F01 to F23](docs/RUN_23H_R.md) and [F24 to F45](docs/RUN_23H_R2.md) distinct. R3 supersedes the earlier deferral of **repair F01**. Retain C, D+ and Combined with one app, one catalog and one owner for each drive. Keep standalone D+ free of a VM. The private C mount follows server encryption policy. Keep source protection, pool exclusions, read-back verification and destination selection. Blank image folder means the displayed folder. Clearing transfer history affects its shared display only. Preserve both imaging engines, direct launch, all workspaces, data-preserving maintenance and user control of resources. Earlier run decisions below are historical where superseded. No mandatory physical qualification.

## Run 23H-R | 31 December 2026

[Repair register and results](docs/RUN_23H_R.md) · [Acceptance criteria](docs/RUN_23H_R_PLAN.md) · [Operator guide](docs/TRUENAS.md)

Keep the 23 repair IDs separate from the [44 product requirements and earlier tasks](docs/RUN_23H_RESULTS.md). Continue to test C and D+ separately. Preserve option 6, saved state, private destinations, direct access, read-only media and the controls for both methods. Track unresolved evidence in the repair register. Hybrid ownership is deferred. Hardware testing is outside the operator workflow.

## Earlier scope | Run 23H revision 2

[Requested behavior, F01 to F44 and two workflows](docs/RUN_23H.md) supersedes older instructions about runtime qualification, sign-in, fixed ceilings and repeated testing. Both C and D+ must work. H01 to H12 remain unperformed, outside the software run. Preserve automatic read-only enforcement, disk exclusions, independent verification and user data. Earlier records follow for provenance.

# Xel USB Importer development instructions

- Use the [current operator scope](docs/REQUIREMENTS.md#core-workflow) for implementation, reporting and acceptance. Historical comparisons do not add requirements. Excluded items are neither gaps nor release blockers.
- Active roadmap: [docs/REMAINING_RUNS.md](docs/REMAINING_RUNS.md). Read it and [docs/NEXT_ACTION.md](docs/NEXT_ACTION.md) before beginning any remaining run. Historical run files and scope are preserved.
- Every run and in-between corrective run must follow [mandatory execution protocol](docs/RUN_EXECUTION_PROTOCOL.md), **actively use the Agent Skills plugin**, record actual skills and evidence, and update the next run and acceptance/task ledgers on GitHub. Start with `using-agent-skills`, load the core and run-specific skills, follow required human approval/verification steps.
- For Runs 23 and 24 and their corrections, use [private server acceptance](docs/RUN_EXECUTION_PROTOCOL.md#private-server-acceptance-after-run-225). Close each task on its own evidence, continue independent work, review once per parent run and qualify the exact release package once. A second model is optional. Preserve separate physical evidence for C and D+. No timer or automatic successor.
- [Open-source execution matrix](docs/OPEN_SOURCE_INTEGRATION.md) assigns all 16 requested upstream projects, safety/acceptance and owner. Prefer actual established engines and independent test corpora; do not copy proprietary UI. No unsupported or redundant dependency, runtime network download, uncontrolled root privileges or silent scope change.
- Use only disposable test images/media and isolated authorized destinations until real hardware qualification. No original media, RAIDZ2 members, boot/app SSDs, unsafe reset or source modification. Both Option C and D+ remain in scope. Never allow broad host device access or weaken read-only protections just to pass a test.
- After Run 18, keep the full planned scope and its verification in the parent run. Split a run only to correct a confirmed error introduced by that parent. Record the error, its evidence, and which original acceptance check it blocks. Complete the rest of the original scope under the parent run.
- On unsuccessful run, record the failure or blocker before the next dependent run; no success claim without full acceptance, no lost F/E/OSS/H obligations. Report CI pending/blocked honestly; seek needed user decisions and do not auto-start the next run.
- Commit verified changes and preserve existing user data, history, tests and scope. No destructive changes or deletions without permission.
