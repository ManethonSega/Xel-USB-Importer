# Run 17D: remaining shared safety boundaries (before Run 18)

Do not start automatically. This is the explicitly bounded corrective gate
for residual Run 17C coverage and review findings; do not lower or remove
any original F/E/OSS/H criterion. Exact 17C candidate and hosted outcomes
must be read before implementation. Continue Agent Skills and required
independent reviews. Only generated disposable sources, separate hosted labs,
no physical controller/production system/device or original-media access.

| Slice | Work and exit evidence |
| --- | --- |
| 17D.1 | Intake exact 17C workflow evidence and any failed job/step, preserve its actual logs, RED/GREEN repair only demonstrated defects. Reuse 17C positive source/destination and browser regressions. |
| 17D.2 | Real independently scoped server ACL/namespace: isolate registered subtree from broader competing client permission; prove denied ancestor/sibling move and no out-of-scope writes during actual import/imaging. Exercise competing same-name writers, server-side user and dataset quota exhausting actual native import and ddrescue payload after admission, mid-write revoke/disconnect. Retained partial work must be explicit, not marked complete. Verify independent server bytes, no truncated final verified file, unchanged sources and no local fallback. |
| 17D.3 | Source authority production-shaped disposable service restart (actual process admission/release and systemd service lifecycle, private runtime directory and durable state), independent writer authorization checked under writer identity, real C source plus scoped destination together; review deliberately stopped-service uncertain holder remediation, no auto-clear. Preserve UDisks2 candidate separate from kernel write protection; no production adoption or elevated permissions without approval. |
| 17D.4 | Grant lifetime and terminal consistency: test cross-root saved-image source revoke/regrant during active recovery; verify terminal image/catalog/recovery/import state and grants inside atomic DB transaction, resync interrupted rename metadata/file before verification and prevent false completion. Do not silently rebind or lose verified prior archive access after independent reauthorization. Preserve durable partial files. |
| 17D.5 | Repeat all prior exact local and hosted tests, standalone package/offline reload, independent DFTT corpus, browser and screenshots, F/E/OSS/H cross-check. Record actual acceptance, update Run 18; if an external prerequisite remains unavailable, explicitly block rather than creating nominal runs. |

No new dependencies, schema, permission or scope expansion without an explicit
decision. Strict 4 S / 40 P / 0 M, 0/12 H per method until complete criteria
are met. This proposed corrective run does not mean prior implemented changes
failed; it names the remaining uncovered or unresolved safety conditions.

## Execution report, 19 December 2026 (candidate, not release)

User authorized 17D. Exact parent d3928e5bba9c3ea428cc50ab0d70f8ffa847d503,
tree 582dc97e2ebd6047fe06c9333809da06b2b5ccca. [Previous exact virtual
laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50542929001):
guest PASS, CIFS FAIL (image.mtime/image.ctime on one of two concurrent
reviewed acquisitions), ZFS FAIL (after positive import and ddrescue,
real import/map quota denials, rename job interrupted; unexpected
replacement directory inventory, then cleanup ownership check failed).
[Previous standalone](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50542928969):
build and regression passed; independent offline reload was still running
at intake. [Exact failure excerpts](evidence/run17d/intake-ci.txt).
No source or production permission changes.

### Implemented and tested slices

- **17D.1:** keep full unchanged image/map stamp and SHA checks. Qualify
  CIFS mount with cache=none, actimeo=0, closetimeo=0, avoiding deferred
  metadata/close observations before the comparison. Default caching is a
  plausible cause, not proof; do not silently retry a mismatch or ignore
  timestamps. This is a stricter *lab* mount profile, not automatic
  production adoption. Reference [mount.cifs(8)](https://man7.org/linux/man-pages/man8/mount.cifs.8.html),
  [kernel CIFS usage](https://docs.kernel.org/6.8/admin-guide/cifs/usage.html).
  Await exact concurrent native acquisition and independent server hashes.
- **17D.2:** real ZFS/SMB disposable harness adds native ddrescue payload
  denial (native run, not initial map allocation), dataset-quota app import,
  independently authenticated same-name competitor, separate scoped root
  with broad sibling account denied ancestor/root movement during admitted
  native import/image, revoke at payload boundary and detached local mount
  during active import. The latter is a lab mount detach, not physical
  network-link loss. Preserve exact rename inventories before/after;
  diagnostic names rather than weakened assertion. Fix lab backing
  ownership verification with original regular-file inode, exact pool GUID,
  single active vdev GUID and label checks. Do not destroy ambiguous pool.
  Focused parser tests 2/2; hosted actual writes still unverified.
- **17D.3:** retain direct real-process test; derive actual ephemeral
  systemd unit from shipped hardened template, no enable, explicit private
  durable/runtime paths. Independent nonroot writer check including actual
  O_RDONLY ancestor denial, real reviewed bytes written and fsynced.
  Actual service SIGKILL, inactive empty cgroup/runtime removed, persistent
  unresolved journal, blocked restart, stopped-service lab-only review with
  archived original journal and fresh qualification. No production reset
  mechanism or auto-clear. Local 13 tests passed; QEMU service proof
  pending. The writer is a local scoped guest fixture, not TrueNAS/CIFS.
  [systemd.exec](https://www.freedesktop.org/software/systemd/man/255/systemd.exec.html).
- **17D.4:** pin source and destination grant lifetimes independently for
  newly queued recovery in existing selection JSON (no schema change);
  fail closed for old unreviewed recovery jobs; fresh explicitly reviewed
  archive read can use the same physical original image/map after regrant.
  Check both grants under terminal DB transaction, catalog status/hash and
  job completion atomic, full stamp across catalog hash and final reopen,
  final output inventory after reader close, chain state atomic and restart
  reconciliation, honor late cancel/pause. Import resume reopens reachable
  file, syncs file and both directories before manifest; final metadata
  writes and sync before hash baseline, no app writes afterward.
  [fsync(2)](https://man7.org/linux/man-pages/man2/fsync.2.html).
  [Five RED cases](evidence/run17d/archive-red.txt), [catalog same-inode RED](evidence/run17d/catalog-red.txt),
  [28 GREEN tests](evidence/run17d/archive-green.txt);
  [import RED](evidence/run17d/import-red.txt), [terminal RED](evidence/run17d/import-terminal-red.txt),
  [import GREEN](evidence/run17d/import-green.txt) and [fsync GREEN](evidence/run17d/import-fsync-green.txt).
- **17D.5:** exact standalone build/reload now includes archive and importer
  safety test files and dependencies. Packaging contract tests pass locally;
  exact native, full browser and offline evidence must be verified.

### Review and acceptance

Agent Skills actually applied: using-agent-skills, context-engineering,
planning/task breakdown, source-driven development (documented SMB/fsync/
systemd contracts), incremental and test-driven implementation (RED/GREEN),
code review/doubt-driven development (two independent reviews, including
cross-model reviewer), security/constraints/specification (disposable
boundaries, fail-closed grants), simplification (reuse existing transaction,
selection and writer code), debugging (exact hosted log diagnosis),
observability (safe metadata field/inventory evidence), git workflow,
documentation and CI automation (exact code qualification); browser
regression and Definition of Done retain full gate. No new dependencies,
schema, release version, source enablement or privileges on real servers.

Strict 4 S / 40 P / 0 M, all H unperformed; retain all F/E/OSS/H obligations.
Run 18 remains blocked until exact CI and remaining safety conditions
qualify. In particular client-side checks are not atomic against a server
administrator with unrestricted write rights; server-side namespace
confinement remains necessary. The candidate does not qualify network-link
loss or actual TrueNAS credentials/controllers. Do not access originals.

## Continuation and bounded exit decision (19 December 2026)

Exact implementation candidate: [3ccc1e8](https://github.com/ManethonSega/Xel-USB-Importer/commit/3ccc1e8827e9c4311294f276a5a1027fd8166d76),
tree `4224454c340e259d7c7701d180c707d0a3b6790f`.
The previous 17C correction's standalone workflow 50542928969 subsequently
completed all three jobs successfully. Do not substitute that result for 17D.
The following is fresh evidence for the 17D implementation, not a new run.

| Exact hosted job | Evidence / result |
| --- | --- |
| [Real ZFS/SMB quotas](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984160/job/155957910631) | PASS: both native import and ddrescue, actual user and dataset quota denial, payload interruption, separate competing writer, scoped ancestor/root rename and write denial, revoke, rename and detached mount, no false completion or fallback. |
| [Real CIFS application](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984160/job/155957910723) | PASS: both concurrent reviewed acquisitions verified with unchanged sources and independent server hashes; actual native import, saved-image recovery, ACL, revoke/regrant, fallback denial. |
| [Python/native/browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984144/job/155957910645) | PASS: 256 tests, no failures or skips reported; independent DFTT step, native, genuine delayed preflight, desktop/mobile and kernel read-only ABI. 114 named screenshots (57 each), all 106 previous Run 15 filenames retained plus eight stale-preflight states; capture logs reviewed, not a new visual inspection. |
| [Bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984144/job/155957910507) | PASS: exact build, bundled tools and network-disabled verification, separately restricted static D+ loop mapping (not USB). |
| [Virtual Debian USB guest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984160/job/155957910470) | PASS: actual USB ancestry/hotplug, protection and unchanged sources; UDisks2 candidate; service SIGKILL, empty cgroup/runtime removal, durable quarantine, distinct writer UID and deliberate stopped-service lab review. |
| [Independent offline archive reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984144/job/155959822732) | PENDING: exact archive checksum, clean-runner offline reload, native and restricted loop checks. |

[Exact hosted log excerpts](evidence/run17d/hosted-qualification.txt).
[Regression evidence and screenshots artifact](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984144/artifacts/17332582246)
(expected retention 14 days; historical repository gallery unchanged).

Fresh local verification: `python -m pip check` passed; `python -m unittest
discover -s tests -v` ran 256 tests, 254 passed and two environment-specific
skips; Python compileall, Node syntax and shell syntax checks passed.
The hosted DFTT baseline retained 11 exact byte checks, three known FAT
fragmented-file mismatches and both source images unchanged; the recovery
limitation remains assigned to Run 20. No new RED/GREEN is claimed in this
qualification-only continuation.

Independent read-only review of the exact current candidate and hosted jobs
found no new shared-safety blocker. It confirmed the transaction grant checks,
final inventory verification and import sync ordering; CIFS timestamp checks
remain intact. This is not a new cross-model review or a release security audit.
The exact hosted guest subsequently passed all C, CRASH and UDISKS markers.
Agent Skills applied on continuation: context and planning (exact predecessor
intake and scoped exit), source-driven development (reuse existing proven
code, no new API), test-driven verification (existing regression), doubt and
code review (separate review), security (scoped authority threat boundary),
CI/CD and verification-before-completion (exact job logs and artifacts), git
workflow and documentation (evidence-only follow-up). No implementation
changes were warranted by the passing jobs.

An unrestricted server administrator is outside the demonstrated scoped account
boundary. Lab mount detach is not physical network loss. D+ static loop access
is not dynamic USB support. No hardware evidence, new production privileges,
dependencies or schema changes.

**Decision:** PENDING qualification, not FAIL. Do not create a Run 17E merely
because CI is pending. Finish the one remaining exact offline reload job; inspect its actual result.
If it passes and required evidence is present, close Run 17D as the shared
disposable-lab development gate and recommend Run 18 directly, on Sega's
instruction. If a concrete new safety failure occurs, name its exact test,
root cause or hypothesis and remedy within 17D first. If an external resource
is genuinely unavailable, report the specific blocker to Sega, rather than
repeat nominal runs. Do not weaken any acceptance criterion or silently
resequence dependent work.

Run 18 is about qualifying discovery, read-only lease-based health and
ordinary file import with the existing isolated lab boundary. Physical
Lenovo/TrueNAS controller ownership, real target ACL and transport loss
(H08), D+ dynamic hotplug and production installation belong to their already
assigned Runs 22–24; not additional preconditions for disposable C development.
Keep the strict 4 S / 40 P / 0 M and 0/12 H per method until whole criteria
are met. No production activation or original media. No automatic start of
Run 18 even if the CI finishes.

## Final decision: PASS (shared disposable-lab gate), Run 18 next

At 22:00 UTC on 19 December 2026 both exact implementation workflows
completed successfully: [virtual lab 50543984160](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984160)
and [standalone 50543984144](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984144),
six of six jobs, zero failures. The last independent archive job verified
the checksum, clean-runner load, repeated offline native/app tests,
isolated guest-shaped installation and separate restricted D+ static loop
checks. See [final exact excerpts](evidence/run17d/hosted-qualification.txt)
and [reload artifact](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984144/artifacts/17331944568).
The GitHub development bundle artifact 17332441771 has artifact digest
`sha256:b8a27486088a0beaa78dedf62fa71d729a019486a443f45caf94f80b5fb2fafd`
(not an independent local tar or image digest); the clean runner checked
the actual bundle manifest/checksum before loading. No release artifact
qualification is implied.

17D.1–17D.5, including the carried 17C shared-safety lab conditions, are
accepted within the explicitly disposable environment. The two real
storage failures are corrected in the tested scenarios, no weakened
source/verification criteria. Browser screenshots cover the earlier
106 filenames plus eight stale-preflight states; local two socket skips
were exercised in hosted jobs. The final gate is evidence-based and does
not depend on further nominal 17-series work.

**Run 18 can start on Sega's instruction. No Run 17E required.**
Keep exact 3ccc1e8 as the qualified implementation (subsequent evidence
commits do not change app code). Use the existing guest and scoped SMB
contracts; select UDisks2 metadata/access only if appropriate, retain
independent kernel protection and writer authority. Carry SMART and
streaming TSK/Rsync evaluation to 18, imaging/retry to 19, known fragmented
DFTT mismatch and recovery to 20, D+ dynamic USB to 22, standalone release
qualification to 23, actual target H to 24. An unrestricted server admin,
real physical controller, NAS/network/target ACL are not qualified by
this lab; continue to block original-media and production use. Strict
4 S / 40 P / 0 M, H 0/12 per method; no whole requirement is promoted
without its complete applicable acceptance. The independent review and
earlier 17D cross-model review are retained; no new model review claimed.
