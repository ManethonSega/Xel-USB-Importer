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
