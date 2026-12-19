# Run 17C: Test and close the remaining shared safety contract

Run 17C carries the original [Run 17B safety gates](RUN_17B.md) verbatim in
scope; 17B was resequenced at Sega's request to create the
[permanent virtual laboratory](VIRTUAL_LAB.md). Read the exact lab and
standalone CI results first, correct failed/blocked infrastructure steps
before claiming lab success. [Run 17B.1](RUN_17B1.md) is the approved corrective prerequisite, not a waiver. No production activation; no original media.
Run 17B.1 exact code `bf6c8a7d4a4232d480ddc0040f2aed7236b61322`
passed all three hosted virtual-lab and all three standalone jobs. Inspect the exact
[lab evidence](evidence/run17b1/guest-ci.txt) and
[Run 17B.1 report](RUN_17B1.md) plus exact standalone CI before starting.
The old automount guard was blocked in the reproduced environment by the
active built-in binfmt automount, not by either service's masked/inactive
strings. Lab-only remediation and strict negative tests passed. UDisks2
root-only RO FD/identity/exclusivity experiment passed; no production adoption.
Use the known-good lab code and retain its separate C/UDisks outcomes.

| Gate | Action and acceptance |
|---|---|
| 17C.1 | Check exact virtual laboratory VL01–06 and standalone CI. Fix any infrastructure faults with targeted RED/GREEN tests. If the hosted platform cannot qualify ZFS or guest execution, explicitly block and document a safe alternative; do not lower acceptance. |
| 17C.2 | Execute original 17B destination confinement requirements using VL04/05, including app import/imaging under real quota failure (combine the separately passed CIFS application and ZFS/SMB quota labs), two competing clients, rename/ancestor confinement, revoked grants and no local fallback. Demonstrate that partial work is not published and actual server capacity/revocation is independently enforced. |
| 17C.3 | Use VL01–03 for actual emulated guest integration: independent C reviewed grants, source protection, expected bytes, uncertain actual service process crash/restart and reviewed release (the current journal reopen is not a real service crash), including source generation change, stale-handle refusal and actual unchanged source hashes. Decide whether the qualified root-only UDisks2 experiment supports a separately reviewed candidate integration; do not adopt it as an authority grant or kernel write protection. Keep real dedicated-controller, bridge, host exclusion and actual TrueNAS target evidence separately pending. |
| 17C.4 | Reproduce and correct stale async preflight UI, verify desktop/mobile and prior native browser states. |
| 17C.5 | Repeat all relevant tests, exact package/offline reload, independent native corpus, F/E/OSS/H ledger; update Run 18. If any owned safety requirement remains unresolved, write 17D or request the concrete prerequisite rather than starting dependent work. |

Read and apply Agent Skills and mandatory protocol. No user authority,
permission, source-access or production-architecture expansion. Strict
4 S / 40 P / 0 M remains until whole acceptance criteria are met; both
C/D+ hardware H01–H12 unperformed. Real emulation is not physical H evidence.

## 17C execution, 19 December 2026

Exact baseline and successful predecessor workflows: [intake](evidence/run17c/intake.txt).
Approved scope only: generated disposable sources, separate hosted labs,
no new production dependencies/schema/permissions and no physical devices.
Core Agent Skills applied: using-agent-skills, context-engineering, planning
and task breakdown, source-driven development (reuse existing verified
interfaces), incremental implementation, test-driven development, security,
doubt-driven development, code review, CI/CD, git workflow, documentation;
debugging, frontend/browser, observability and simplification for applicable
slices. Independent adversarial and second-model reviews identified concrete
namespace, revocation ABA, crash consistency and stale-response defects.

### Candidate changes
- 17C.2: extend actual ZFS/CIFS lab with independently authenticated
  second client, positive native file import and GNU ddrescue using generated
  sealed source, actual post-admission payload and image-map allocation
  failure, moved/replaced parent, independent revoke and writable local
  mountpoint fallback denial. Both original server user/dataset quota tests
  retained. New cases require exact hosted native tools; local privilege
  prerequisites unavailable. Explicit limitation: per-account quota during
  app write, not app-specific dataset quota; failed allocation on the image
  map before ddrescue, not ddrescue payload; rename after admission before
  acquisition, not during active write. These require follow-up evidence.
- Namespace: independently rewalk pinned path before handing it to writer;
  deterministic moved-parent regression [RED](evidence/run17c/confinement-red.txt)
  [GREEN](evidence/run17c/confinement-green.txt). This detects a race, not
  atomic containment. Exclusive server namespace ACL remains mandatory.
- Destination grant snapshots now include latest revoke audit ID, if present,
  without a schema migration. Regrant does not renew an old active job;
  fresh reviewed jobs are permitted. Physical identity comparison for
  already saved/re-authorized archives is distinct. Final import and image
  transactions verify the grant snapshot under a SQLite write transaction.
  [RED](evidence/run17c/regrant-red.txt) [GREEN](evidence/run17c/regrant-green.txt).
  Cross-root saved-source revocation ABA and pre-publication race windows
  still require separate review. An invalidated job retains partial files;
  no deletion or unauthorized resume.
- Image and job completion now commit in one transaction so interruption
  before the job event cannot leave a protected completed image attached to
  an interrupted job. [RED](evidence/run17c/atomic-red.txt)
  [GREEN](evidence/run17c/atomic-green.txt); synthetic transaction interruption
  and database restart, not physical process kill.
- 17C.3: QEMU guest runs actual authority process, independently scoped
  local writer/peer, two review sets, actual protected worker FD/read,
  exclusive hold, reviewed release, clean restart/stale token, SIGKILL while
  live lease held and journal persists across blocked restart, no automatic
  clear. Host requires CRASH:PASS separately from C and UDisks.
  [RED](evidence/run17c/crash-red.txt) [GREEN](evidence/run17c/crash-green.txt).
  Local SIGKILL journal test uses synthetic observation only;
  real emulated guest actual FD proof must come from hosted CI.
  Local writer fixture is not real CIFS or production systemd service.
  UDisks2 remains a root-only experimental candidate; no adoption or new
  runtime privileges. No source hardware acceptance.
- 17C.4: independent import/image request epochs, real delayed genuine
  preflight results after source block/revoke, same-body settings change
  and overlapping requests. [Import RED](evidence/run17c/ui-import-red.txt)
  [Image RED](evidence/run17c/ui-image-red.txt). Backend authorization retained.
- 17C.5: exact standalone test-image packaging extends both fresh build
  and independent reload to new confinement/revocation/transaction tests.
  No version release.

Full phase acceptance remains separate from individual software regressions.
Neither per-client ACL evidence alone nor client-side rewalk guarantees
server-side exclusive namespace permissions. Retain the unresolved real
during-write ancestor/competing-client cases, app-specific dataset quota,
ddrescue payload quota, actual production-like service restart and reviewed
uncertain-release procedure, cross-root source read regrant and terminal
publication gaps in any corrective successor. Never call this physical H
qualification or mark F rows complete on partial evidence.

## Interim qualification result: PARTIAL / NO-GO

Candidate [38b0f75](https://github.com/ManethonSega/Xel-USB-Importer/commit/38b0f7585afa79e55b649c23605a9adfe813ff53), exact [virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50542430658) and [standalone CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50542430682).

| Evidence | Actual outcome |
|---|---|
| Local regression | 238 tests, 2 environment-specific skips, exit 0; additional queued regrant and terminal atomicity targeted tests passed. |
| Local Chromium | Full desktop/mobile suite exit 0, 100 captures, no app page errors or external requests. Native conditional captures unavailable locally; Playwright internal teardown warnings were nonfatal. |
| Hosted Debian guest | PASS, including actual live-holder SIGKILL, durable quarantine after restart, stale token denial, explicit clean release and unchanged sources. [Extract](evidence/run17c/guest-ci.txt). |
| Hosted real CIFS | FAIL: actual native import and ACL/source tests passed, then both reviewed ddrescue outputs were conservatively interrupted by changed publication metadata. |
| Hosted ZFS/SMB | FAIL: real quota witnesses passed; non-root app failed before admission because generated lab ancestor was execute-only, while secure traversal uses O_RDONLY directory opens. |
| Standalone | Still running at report cutoff. Do not infer success. |

[Actual failed job excerpts](evidence/run17c/hosted-failure-excerpts.txt),
[local regression extract](evidence/run17c/regression-local.txt).
A narrow follow-up candidate fixes the generated lab ancestor mode (root-owned,
client group read/traverse; credentials/private directories unchanged) and
adds diagnostic field names to the existing fail-closed image metadata test.
The latter is instrumentation, **not a resolved CIFS defect**. The targeted
metadata-change and tampered-map tests passed (2/2); no safety checks removed.
Inspect the follow-up exact workflows rather than treating this correction as
qualification. Investigate CIFS metadata observation and writeback behavior
with independent server witness before any semantic change.

**Next: [Run 17D](RUN_17D.md)** on user authorization if these residuals remain.
Run 18 remains blocked. Strict 4 S / 40 P / 0 M, 0/12 H per method. No new
production permissions, no source writes, no original media, no release.
