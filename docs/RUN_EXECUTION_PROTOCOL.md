## Run 23H-R | 31 December 2026

[Repair register and results](RUN_23H_R.md) · [Acceptance criteria](RUN_23H_R_PLAN.md) · [Operator guide](TRUENAS.md)

Keep the 23 repair IDs separate from the [44 product requirements and earlier tasks](RUN_23H_RESULTS.md). Continue to test C and D+ separately. Preserve option 6, saved state, private destinations, direct access, read-only media and the controls for both methods. Track unresolved evidence in the repair register. Hybrid ownership is deferred. Hardware testing is outside the operator workflow.

## Earlier scope | Run 23H revision 2

[Run 23H delivery audit, tasks 01 to 16, F01 to F44 and open points](../docs/RUN_23H_RESULTS.md). This register supersedes earlier completion statements for the two managed TrueNAS methods. No Run 24 work was started.

[Requested behavior, F01 to F44 and two workflows](../docs/RUN_23H.md) supersedes older instructions about runtime qualification, sign-in, fixed ceilings and repeated testing. Both C and D+ must work. H01 to H12 remain unperformed, outside the software run. Preserve automatic read-only enforcement, disk exclusions, independent verification and user data. Earlier records follow for provenance.

# Mandatory execution protocol for every remaining Xel run

Applies to Runs 17-24 **and every inserted corrective run**. Requested by Sega on 19 December 2026. [Active plan](REMAINING_RUNS.md) · [Component matrix](OPEN_SOURCE_INTEGRATION.md) · [strict acceptance](REQUIREMENTS.md) · [hardware H checks](ACCEPTANCE.md).

## Private server acceptance after Run 22.5

On 27 December 2026 Sega extended the [T01 through T16 method](#private-server-verification-for-run-225) to [Run 23](RUN_23.md), [Run 24](RUN_24.md) and their corrections. This section takes precedence over conflicting review, retest and scheduling language below. Keep all original acceptance criteria. The private server scope retains local permissions and ACL failures. Enterprise federation and multi-tenant administration stay deferred.

| When | Work required | Decision |
| --- | --- | --- |
| Starting a task | Identify its dependencies, the behavior being proved, the expected result and the check that should fail. Link previous evidence for the same behavior and scope. | Start every ready task. Do not request another approval for work already authorized. |
| During changes | Batch related edits. Run the affected positive case, failure case and nearby regressions. Use independent expected bytes or state where applicable. | Close the task as soon as its deliverable and dependencies pass. Continue to the next ready item without a separate review, full build or user checkpoint. |
| Failure or missing evidence | Keep the failed result. Fix the cause in the parent and rerun the failed case plus affected checks. Record unavailable prerequisites and proceed with unrelated tasks. | Use FAIL for a demonstrated defect, PENDING for missing results and BLOCKED for an unavailable prerequisite. Reopen only affected results and their dependents. A missing resource alone never creates another run. |
| Parent decision | Conduct **one consolidated independent review per parent run**. Review the cumulative implementation and evidence in Run 23, then the physical results and release decision in Run 24. Verify fixes in the same review. | A second model is optional, including for critical changes. Review cannot substitute for a test. Keep permissions for new privileges, dependencies, schema changes, destructive actions and scope changes separate. |
| Release qualification | Run full CI, build and independently reload the exact Run 23 candidate on a clean runner. Repeat that gate after a material candidate correction. | Reuse the same verified package for Run 24. A documentation edit or unchanged hardware trial needs no rebuild. Keep automatic repository checks intact. |

**Evidence reuse.** Record each result once with task and requirement IDs, method, exact revision or archive digest, relevant configuration, fixture, expected and actual outcome, evidence link and any limitation. One scenario can satisfy several rows if every expected result was observed. State why an earlier result still applies. A change to a tool, service, authorization path, schema, package contents or relevant environment invalidates affected proof. A rebuilt archive needs its own verification. Configuration-only changes on the target require affected physical retests. Never substitute a development archive for an installed test, a lab for a physical check, C for D+ or a fresh copy for continuation.

**Non-negotiable checks.** Keep read-only enforcement, boot/app/pool exclusions, source identity, scoped destination rights, ACL withdrawal, space and quota checks, independent verification, no overwrite, interruption, cancellation and exact release. For eligible mounted imports, the initial operator decision covers the unchanged job after fresh validation. Never restart after an explicit stop or revocation. Test both a matching multi-volume return and a changed source. Imaging and recovery retain their separate controls.

Report task counts separately from the parent decision, strict F status and hardware results. Pending, skipped and blocked checks cannot count as passed. Use the [exit decisions](#3-exit-decision-and-in-between-run-control) below. Only a confirmed parent-introduced error can justify a separate correction. No timer, automatic successor, production deployment or original-media access follows from a task or run passing.

## Private server verification for Run 22.5

Approved on 26 December 2026. This section takes precedence over older cadence and approval wording for Run 22.5. Keep all sixteen tasks. Work continuously through integration, transfer, recovery, measurement and release. A task may close when its own deliverables and dependencies pass. Count earlier matching evidence once. Do not equate development archive success with an installed feature.

* Use focused behavioral tests as changes land. Batch related work. Rebuild and independently reload the full offline package at release qualification or after a material correction to the candidate. A documentation change alone needs no package rebuild.
* Keep one consolidated independent review, including the fixes for its findings. A distinct second model is optional, even on critical changes. User permission for a material new privilege, dependency or destructive action remains separate.
* Optimize around a job-specific grant. Permit automatic renewal of an unchanged live scope after fresh validation. Never extend a lost or revoked grant. Monitor withdrawal, stop on a changed device or destination, and recheck before publication. No handwritten per-job configuration in the ordinary workflow.
* Mandatory checks cover read-only source access, boot, pool and app disk exclusions, authenticated destination access, space, no overwrite, independent content verification, safe cancellation, exact release and identity on reconnect. Keep failure evidence and test interruptions on disposable media. A fresh copy cannot count as a resumed transfer.
* Defer enterprise directory federation and multi-tenant administration to later deployment planning. Ordinary local user permissions, changed ACLs, revoked access, blocked shares and server-side write failures remain in scope. No unsupported production or hardware claims.

## Verification cadence from Run 19 onward

<details>
<summary>Earlier rules for Runs 19 through 22. See the private server rules above for 22.5 and later.</summary>

Sega approved the earlier cadence on 21 December 2026. For Run 22.5 and later the private server rules above override conflicting details. All original acceptance criteria, release restrictions and F/E/OSS/H evidence remain required.

- During development, run focused tests for the changed behavior, its negative cases and directly affected regressions. Keep small edits local or on `feature/run<N>-<topic>-work`. Record the result and any limits. Batch related edits.
- At completion of each numbered sub-run (for example 19.2), conduct **one consolidated independent code review** covering its cumulative diff and findings. Keep fixes and focused retests in that review. Use a second model **only for critical data-protection changes** such as read-only enforcement, authority and release, preventing destination overwrite, or preserving image/map integrity across failure. Record the risk and outcome or unavailability. Tests, independent ground truth and archive reload are separate evidence.
- Run full CI on a meaningful implementation milestone: a completed sub-run, an integrated change requiring hosted evidence, or the final release candidate. Push the exact candidate once on `feature/run<N>-<topic>-candidate`. Check the expected jobs for that SHA including standalone build, independent offline reload and virtual lab. Resolve real failures in scope. Missing, skipped or pending checks cannot qualify a milestone. One qualified SHA can satisfy multiple milestones.
- Promote only qualified implementation commits by non-forced fast-forward with the expected active head. Reuse the exact candidate results. The active branch for Run 19 is `feature/run19-imaging`; use `feature/run<N>-<topic>-active` for later promotions. Work and promotion refs suppress redundant push workflows. PRs, tags, main and manual dispatch keep their checks. Never develop product code directly on a promotion ref.
- No recurring timer for Run 19. Once Sega explicitly resumes the run, continue in the active session, work on independent tasks while CI runs and retrieve outstanding results when needed. For later runs, avoid routine polling. Only schedule continuation if separately authorized, at most daily by default while unfinished. Stop on completion or a genuine blocker. No automatic successor.

</details>

## 1. Agent Skills, actually applied on every run

At start, load the available Agent Skills plugin's `using-agent-skills` and the relevant skills below, using the actual skill contents and following their verification steps. Do not merely print skill names. Record skill names, what action/test each drove and evidence in the run report. If the plugin or a necessary skill cannot be accessed, identify the unavailable skill and ask for resolution/alternative before calling the affected gate complete. No silent substitution. Human approval gates specified by skills apply; explicit request to implement an already approved run allows its agreed scope, not unapproved changes to permissions, dependencies, schemas, destructive behavior or scope. Surface assumptions/risks, stop for conflicts, request approval for material unresolved decisions; read exact upstream docs before introducing APIs.

**Core all runs (including corrections):** using-agent-skills, context-engineering, planning-and-task-breakdown, source-driven-development, incremental-implementation (if implementing), test-driven-development, code-review-and-quality, doubt-driven-development, security-and-hardening, git-workflow-and-versioning, documentation-and-adrs, ci-cd-and-automation. Also use spec-driven-development and constraint-driven-development for changed/new contracts (record spec and approved acceptance before coding), code-simplification on changed code (don't delete user work), debugging-and-error-recovery for every failed gate. Additional skills by run are listed in [active roadmap](REMAINING_RUNS.md): api-and-interface-design, frontend-ui-engineering, browser-testing-with-devtools, performance-optimization, deprecation-and-migration, observability-and-instrumentation, shipping-and-launch as relevant. Actual project-wide Definition of Done and skill references must be read when applying these workflows. Use verification-before-completion if available to cross-check claims against fresh results. No code change means no false RED/GREEN test claim; hardware qualification uses actual acceptance evidence, not simulated implementation changes.

## 2. Intake and focused execution

1. Read exact GitHub default branch, last commit, previous run report, CI artifact status, active plan and F/E/H ledgers. Verify no unseen changes, historical status not mistaken for current. Read `AGENTS.md`, original requirements, component register and relevant implementation/tests. Log intake commit, allowed scope, prerequisites, approved changes and unresolved decisions. For each F list exact acceptance and concrete failing cases, not "implement Fxx".
2. Update the run's explicit plan and `tasks/todo.md`. Break each slice into focused 1-5-file testable vertical changes, with actual commands, expected result and integration path (UI/API → independent source authority → upstream engine → scoped verified writer → report). Use a separate branch or safe small verified commits; keep failing or experimental code isolated and gated. No hardware/destructive access in software runs. Verify exact source and safety before choosing an upstream API, prefer safe adapter reuse to reimplementing. For each selected candidate document adoption/alternative, license and provenance, version, runtime dependencies, scope, threat model, independent data and integration/failure tests. Obtain necessary approval before new dependency/security-sensitive or schema changes.
3. Reproduce relevant audit/bug/negative tests against baseline (RED), implement minimal fix, rerun (GREEN), and prove ordinary path with actual accepted source/engine and known bytes in isolated disposable lab. Run accurate independent ground truth tests separate from fabricated fixture-only checks; preserve failures, compare previous gate. No loosening tests or arbitrary baseline changes to turn green. Reassess every affected previous green requirement. Secure intermediate commits, no secrets/source paths/personal data in Git; no force push, no unreviewed privilege elevation, no deleting previous work or automatically overwriting original/output.
4. Actual resource/read-only/authorization and no-write/error-state tests for new engine, cancellation/restart and limits; ordinary browser operator flow and distinct responsive UI where affected. At software release qualification, run the full suite and syntax checks, standalone build and independent reload including all adopted engines and independent datasets. For unchanged hardware trials use the verified package and the relevant target checks. For UI capture all pages/states both desktop/mobile, compare current screenshot manifest with previous and explain missing/added coverage; mark previous screenshots historical, commit appropriate actual gallery or link validated artifact, never pretend current preview without output. Preserve current version tags/manifest/dependency evidence. Check secure dependency/license requirements before adoption and release (advisory scans may require online build environment, app itself offline).
5. In the consolidated review for the applicable run, cover five axes (correctness, security, architecture, maintainability, performance); trace every F criterion and E item to exact evidence; record adverse results plus mitigation and hardware limits. Commit with descriptive scope and verify remote contents and source/tree identity, then inspect exact commit CI at milestones. If CI not yet finished, report PENDING/WAITING, not success. Do not force advance. On final completion update README, REQUIREMENTS, RECOVERY/support matrix when applicable, task list, next action, exact evidence, and active roadmap and next run (not only final chat). Preserve history. Add report `docs/RUN_17.md` etc., and `docs/evidence/run17/`; corrective run naming `docs/RUN_17A.md`, `docs/evidence/run17a/`.

### Reusable milestone verification commands (select relevant checks for routine work)

From checkout:

```sh
python -m pip check
python -m unittest discover -s tests -v
python -m compileall -q xel_importer deployment tests
node --check xel_importer/static/app.js
for script in deployment/standalone/*.sh; do sh -n "$script" || exit; done
PYTHONPATH=. python deployment/standalone/qualify_dftt.py tests/data/dftt
git diff --check
```

Actual native/browser/OCI execution requires tools; run current `.github/workflows/standalone.yml` jobs on exact candidate, not an earlier commit. Adopted engine tests extend `deployment/standalone/test_image.sh`, `Dockerfile`, package provenance lock/inventory and offline bundle checks, test packaging and independent reload. Local command when Docker is available: `sh deployment/standalone/build_bundle.sh dist/xel-dev-linux-amd64.tar`, then independent clean offline runner `sh deployment/standalone/verify_bundle.sh dist/xel-dev-linux-amd64.tar`. CI and lab facts are separate from physical target. If a necessary environment is unavailable, state what cannot be run, use approved isolated CI/lab fallback if possible, otherwise block. Do not treat skipped tests as passed.

## 3. Exit decision and in-between run control

After Run 18, keep the full planned scope and its verification in the parent run. Split a run only to correct a confirmed error introduced by that parent. Record the error, its evidence, and which original acceptance check it blocks. Complete the rest of the original scope under the parent run.

| Status | Meaning | Required next action |
| --- | --- | --- |
| PASS (phase gate) | All required slice acceptance tests and safety/CI gates pass with exact evidence. Explicit predeclared future cross-mode/physical dependencies stay pending in ledger, not green | Update successor with commit, actual F closure IDs, remaining dependencies, tested interfaces, resources, component decisions, new regressions and tests. Recommend starting successor |
| PENDING CI / evidence | Exact job still running or result not retrieved | Wait/retrieve evidence, no successor declared ready; failure triggers correction |
| PARTIAL | One or more agreed slices or a required acceptance target fail/incomplete (not previously declared future dependency) | Carry the exact incomplete criteria in the parent and block dependent work. A corrective run requires a confirmed parent-introduced error |
| FAIL | Regression, critical security/data-integrity defect, broken package or invalid evidence | Preserve last verified safe candidate, record incident, block unsafe path, correct the error before the successor under the run-splitting rule |
| BLOCKED | Platform/permissions/hardware, license, skill, external prerequisite or user decision prevents proof | Explain prerequisite and consequence, continue authorized work in the parent, and report any prerequisite that still blocks it. No repeated invented tests, no scope waiver by agent |

The corrective run is named after its parent, e.g. **17A**, then 17B if necessary, not Run 18. It must state:
- Parent and blocked successor, exact candidate commit, failed F/E/OSS/H IDs and A finding where applicable.
- Root-cause evidence/repro or unresolved hypothesis, actual failed/omitted/skipped tests and their limits; specific expected result and safety/rollback constraints.
- Focused corrective slices, relevant Agent Skills including debugging-and-error-recovery, prerequisites/approval, test datasets and exact commands, RED on parent candidate, GREEN on correction, independent relevant prior regression and release verification under the applicable cadence.
- Gate: close original failed criteria without scope reduction, new regressions or bypass; remaining planned external dependency named, ledger updated. If it passes, revise successor once more with actual contracts/evidence; if it fails, continue the correction within the same scope or record the decision or resource needed. Never promote F to green for merely running more tests.
- Do not auto-execute additional unrequested runs; publish concrete corrective plan and ask Sega to start it (or confirm necessary external input), not the dependent successor. Only explicitly agreed independent work may be resequenced after documenting dependency graph and blocked scope; no silent skip or move of acceptance.

Example: Run 19 succeeds in healthy disk imaging but fails restart retry-budget reconciliation. Mark PARTIAL; in-between 19A repairs map/DB checkpoint and cumulative retry under known injected failures, repeats image coverage, source protection, release and concurrency tests. Update Run 20 entry to require 19A exact verified image/map/release contract; Run 20 cannot begin chain implementation until that gate passes.

## 4. Handoff template (copy into each run's report and update successor)

```text
Run / candidate commit / prior baseline commit:
Scope / approved explicit decisions and unresolved assumptions:
Agent skills actually used / concrete action and evidence:
F: previous S/P/M; final S/P/M; IDs changed and exact full-criterion reasons:
Remaining F and predeclared later dependencies (one owner; no lost ID):
E: tested/partial/blocked/approved scope decisions:
OSS: version/role/decision/license/provenance/security/actual tests and limitations:
A findings / negative baseline RED / corrected GREEN / remaining defects:
Local tests ran/passed/failed/skipped; native independent input hashes/expected vs actual:
Browser states/capture counts and gallery/manifest/links:
Parent review reference / fixes and retests / optional second-model input if used:
Exact milestone CI run/job outcomes, container artifact/image checksum, offline reload:
C H01-H12 statuses / D+ H01-H12 statuses (actual target only):
Gate decision: PASS | PENDING | PARTIAL | FAIL | BLOCKED
If not PASS: affected tasks, reproduction, retests, unmet prerequisite and correction ID only if justified:
Next run: updated link and changed prerequisites, tasks, component selections, exact remaining IDs:
Release disposition and risk/limitations:
```

Strict audit: S = complete tested software acceptance without known unmet software criteria; P = relevant implementation exists but incomplete or outstanding defect; M = central implementation missing. Record hardware unperformed/blocked/fail/pass separately. A narrow or fixture test, source diff, CI green, component installation or planned work alone is not S. The goal is 44/44 accepted software requirements plus agreed extended capability scope and real target acceptance, not a cosmetic green number. No safety gate can be overridden by manual intent or user impatience.
