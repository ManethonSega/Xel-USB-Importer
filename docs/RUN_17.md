# Run 17: Common publication and safety boundary

**Candidate 0.17.0, PARTIAL, NO-GO.** Input: GitHub main
[d00c639](https://github.com/ManethonSega/Xel-USB-Importer/commit/d00c63917fded9023facf1c8c04e8d6f26959927)
with successful Run 16 and roadmap CI. This is engineering work on disposable
fixtures only. Original USB media, boot/app SSDs and the RAIDZ2 pool were not accessed.
[Evidence](evidence/run17/) | [Required 17A](RUN_17A.md) | [Active remaining runs](REMAINING_RUNS.md).

## Actual implementation and findings

| Slice/finding | Delivered | Remaining acceptance |
|---|---|---|
| 17.1 A01/A02 | Reproduced false completed recovery after post-rename corruption, moved parent, and image replacement; baseline injected map/chain faults also reproduced. Added red tests. | A16 map/DB tear and chain restart are assigned to later corrected milestones; not silently declared fixed. |
| 17.2 A01 | Recovery verifies the named output after exclusive rename, checks the authorized hierarchy from a fresh descriptor, rechecks identities and expected file hashes, and performs final directory/file inventory after source verification. Import tracked-directory helper verifies each ancestor. | Single truly common publisher, stronger import post-release checks, independent ACL-controlled rename exclusion, quota and mutation tests through real CIFS. |
| 17.2 A02 | Acquisition checks reachable image/map identity and size at checkpoints; final verification opens actual named files, reads image and map, checks names again after release and fails closed on drift. An exception cannot bless a displaced image as a retained digest. | Reconcile interrupted map/DB, bounded native large-file/throughput measurements, immutable snapshots, scoped CIFS and actual physical workflows. |
| 17.3 A07 | All global activation, reserve and performance writes require existing admin role, operator controls disabled in UI; no change to physical activation gate. | Persistent audit trail for settings changes, verify role flows via installed browser and upgrade. Existing installations without admin must use stopped-service local `set-admin`, not an HTTP bypass. |
| 17.3 A08 | 5 failures per server-observed peer/account per minute, all unknown usernames share a bucket per peer; 30 total requests per peer/minute; bounded 1,024 peer and 4,096 failure buckets. No forwarded-header trust in limiter. | Proxy configuration, distributed/account enumeration and broader abuse evaluation. Limits are process-local, reset on restart. A peer using a shared address can exhaust its own quota. |
| 17.3 A09 | Approve only the exact existing registered path requested, never a broader parent. Browser shows only exact options. | Installer-managed separate scoped CIFS share for requested subtree, actual durable service credential/ACL and sibling denial lab. No arbitrary subtree grant or new credentials introduced. |
| 17.3 A10 | Tiny exclusive file creation, write and sync as service account before import/imaging/recovery reservation; only remove same job-created probe identity. Refuses denied-write preflight. | Verify actual SMB ACL/quota, reserve behavior; probe is only point-in-time write evidence, does not prove all future writes, quota or physical durability. |
| 17.4 A06 | C physical observation/port/major-minor remains reserved across connection token rotation and failed uncertain worker start. Unconfirmed image/import close quarantines source; direct prepare/resume/run reject existing quarantine; reviewed running import preserved across app restart. | Durable authority-level uncertain-admission across daemon restart, stable identities across actual reattachment, independent D+ parity, sanctioned quarantine review/release, authoritative boot/app/pool exclusion (A04). |
| 17.5 A17 | Retain Run 16 manifest-checked TSK/ddrescue/PhotoRec/TestDisk dispatch; expanded package regression entrypoint to run publication fault tests in built and reloaded image. | Exact native installed-tool/packaged CI, complete invocation inventory and real shared workflow proof. |

### Boundaries and upstream strategy

Separate accidental wrong source/destination, corrupt/hostile filesystem and USB,
unprivileged authenticated operator, competing NAS writer, compromised runtime,
and interrupted I/O. Source authorization is separate from target authorization.
Existing guarded native tools and no-overwrite descriptor-relative IO are retained.
Linux rename leaves open descriptors valid ([renameat2 manual](https://man7.org/linux/man-pages/man2/renameat.2.html));
checking reachability can detect escape but cannot prevent an external writer moving
a directory during a rename syscall. The fault test intentionally demonstrates
that data can remain in the moved directory; never remove that output automatically.
Only appropriate exclusive destination ACLs/namespace containment plus tests can
close containment. File read-back verifies the logical copy path and may use cache;
it is not physical disk or ZFS scrub proof.

UDisks2 candidate: official [Block interface](https://storaged.org/doc/udisks2-api/latest/gdbus-org.freedesktop.UDisks2.Block.html)
has OpenDevice (read-only + exclusive and close-on-exec flags are the candidate);
legacy OpenForBackup deprecated. No isolated C D-Bus guest available here, no new
host D-Bus permissions, automount or device access. Actual guest comparison is
blocked and stays in 17A/18 with current guarded sysfs/udev kept. No new dependency
or license change. Guymager verification and FileBrowser Quantum scoped roots
remain workflow/design principles, not copied applications.

### Evidence and strict status

Original publication and auth/authority cases failed before implementation
([red publication](evidence/run17/red-publication.txt),
[red security](evidence/run17/red-security.txt)); existing happy paths and new
regressions are retested. Logs and exact CI status in [evidence](evidence/run17/README.md).
Run 16's 94 logged captures compared against 106 gallery files; six paired C/D+
states were captured by calls without a log statement. Added explicit logs;
[comparison](evidence/run17/screenshot-coverage.txt). This does not establish
the actual previous artifact count or a new visual inspection. Current CI must
provide screenshot evidence. No Docker or native reader/ddrescue available locally;
the existing CI must independently build/reload and execute the native labs.

**4 S / 40 P / 0 M**, H01–H12 0/12 performed per method. None of the ten owned
F criteria is yet entirely accepted. F03/F04/F06/F07/F09/F12/F13/F26/F36/F43 remain P
for the exact remaining acceptance in the table; all other 34 retain their
[Run 16 statuses](RUN_16_COMPONENTS.md). No extended recovery feature credited.
No live access enabled. The app remains a development candidate.
The corrected phase gate requires [Run 17A](RUN_17A.md), not Run 18.

### Agent Skills applied

Using Agent Skills and Context Engineering: reviewed plan, prior source, exact
repository state and historical CI. Planning/Spec/Constraint-driven Development:
retained scope and assigned A/F acceptance; no new privileges or schema.
Test-driven/Incremental Implementation and Debugging: ran baseline reproductions
and red regressions, implemented and reran focused and full checks. Source-driven,
Doubt-driven, Security and Hardening, API and Interface Design: official UDisks
and rename guidance; separate auth roles, scope, physical reservations; explicit
limits. Code Review and Quality and Code Simplification: reuse existing guarded
descriptor paths, examine new failure paths, avoid duplicated subtree parser
or unbounded rate buckets. Browser Testing: inspected browser fixture role
and screenshot logging, added CI coverage; actual local browser not qualified.
CI/CD and Automation: installed image tests extend the common build/reload gate.
Git Workflow and Documentation: report precise baseline, preserve history,
correct successor and acceptance ledger. No claim that a skill itself is a test.
