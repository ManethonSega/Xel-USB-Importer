# Run 17B.1: Virtual Laboratory Stabilization and UDisks2 Qualification

Approved by Sega after the separate diagnosis; corrective run of 17B, gates
17C.1 and thus Run 18. Baseline main `e0605245ee0beb80760ad1059ffd75135c126151`
(doc-only), code `806b4a6f0379676f3138bfcd5fa502301352bf35`.
[Exact virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50532130712):
VL04/VL05 pass, guest provision and hotplug metadata succeed, guard fails;
[standalone](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50532130578)
all three jobs pass. [Baseline guest evidence](evidence/run17b1/baseline-guest.txt).
The earlier serial log establishes UDisks2 started during provisioning and
an active binfmt automount was created at boot, not exact states at the guard
failure. UnknownMethod does not identify which call failed. Both synthetic
source hashes unchanged. No F or physical H closure, 4 S / 40 P / 0 M;
OSS06 candidate only, F05/06/07/32/34/36 remain P, D+ independently pending.

## Approved contract and slices

- 17B.1a: log each old guard input at the failure stage; use named, unique
  systemd properties and fail closed on missing, unmasked, active, uncertain
  or query failure. Preserve permanent masking and no automount requirement.
  The *disposable VM only* can explicitly stop the exact kernel binfmt
  automount after verifying its identity/path; do not make a production
  exception or change a production OS. Unknown automounts remain blocked.
- 17B.1b: separate bounded UDisks2 object registration and real read-only
  exclusive FD trial. Match exact `Block` object/size/dev number, explicit
  D-Bus types, check independent generation/geometry/access and exclusivity,
  compare bytes, verify release. Distinguish readiness, method and safety
  failure. A successful candidate is not whole-device kernel protection or
  permission to access originals; no adoption, no runtime dependency.
- 17B.1c: test all relevant negative and positive cases against the disposable
  QEMU environment and generated images only; preserve existing C raw source
  protection, real kernel events, stale-handle denial, journal and source
  hashes. Test suite and package/offline reload; exact VL01–06 CI and prior
  browser states, independent storage labs. Repaired implementation must not
  erase failed evidence. If either candidate/guard is not qualified, identify
  precise remaining work before 17C; do not count absence of evidence as a pass.

No new dependencies, permissions, production configuration, schema, hardware
activation or source modifications. Version remains 0.17.1 development
candidate (no release). Local tests simulate systemctl and D-Bus responses,
not real host privileges; exact hosted guest is authoritative.

Commands: `PYTHONPATH=. python -m unittest discover -s tests -p test_virtual_lab.py -v`,
`PYTHONPATH=. python -m unittest discover -s tests -p test_c_authority.py -v`,
full `python -m unittest discover -s tests -v`, `python -m pip check`,
`python -m compileall -q xel_importer deployment tests`, `node --check xel_importer/static/app.js`,
`git diff --check`; standalone shell syntax and DFTT corpus, exact CI.

Official contract sources:
- https://manpages.debian.org/bookworm/systemd/systemctl.1.en.html
- https://www.freedesktop.org/software/systemd/man/org.freedesktop.systemd1.html
- https://github.com/systemd/systemd/blob/main/units/proc-sys-fs-binfmt_misc.automount
- https://dbus.freedesktop.org/doc/dbus-specification.html#standard-interfaces-objectmanager
- https://storaged.org/doc/udisks2-api/2.9.2/gdbus-org.freedesktop.UDisks2.Block.html

Execution report and exact evidence to follow below. No automatic successor.

## Candidate implementation and local evidence

Applied the core Agent Skills and the debugging, security, source-driven,
incremental, TDD, CI, review, documentation and verification checklists.
Independent review and separate second-model review completed (user requested
both). Findings incorporated: named permanent-mask states, exact service
identity before lab remediation, explicit D-Bus types and pinned unique
owner, independently validated device identity, kernel-level exclusive claim
(EBUSY from the actual open, not another call), separate qualification
outcomes and checksums even if QEMU spawn fails. Negative tmpfs check must
isolate the target automount. No production exemptions.

- [Guard RED](evidence/run17b1/guard-red.txt) and [GREEN](evidence/run17b1/guard-green.txt).
- [Trial RED](evidence/run17b1/trial-red.txt) and [GREEN](evidence/run17b1/trial-green.txt).
- [Initial full regression](evidence/run17b1/regression-initial.txt): 231 tests,
  2 environment-specific skips, before final review changes. Final 9 focused
  virtual-lab tests passed; final full regression running at candidate commit.
- pip dependency check, Python compilation, JavaScript and shell syntax,
  whitespace checks passed locally. DFTT requires native fls identity, absent
  here; exact hosted standalone/offline qualification is still mandatory.
- No UI change; prior screenshot gallery retained. No release or F/H closure.

**Candidate at first commit: pending exact GitHub Actions guest and standalone evidence.**
See final exact result below. No safety criteria waived.

## Exact candidate evidence

Code commit [bf6c8a7](https://github.com/ManethonSega/Xel-USB-Importer/commit/bf6c8a7d4a4232d480ddc0040f2aed7236b61322),
tree `f3bf73b3761fe7c16654e2d318f1f68c1802c5ab`.
[Virtual laboratory 50539404643](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50539404643)
passed all three jobs. [Guest serial extracts](evidence/run17b1/guest-ci.txt),
[backing checksums](evidence/run17b1/source-checksums.json), [storage lab evidence](evidence/run17b1/storage-ci.txt).
Final exact local full regression: [233 tests, 2 environment-specific skips](evidence/run17b1/regression-final.txt).

- The actual old commands in the reproduced guard environment returned
  both services masked (exit 1) and inactive (exit 3). The old automount
  list contained active `proc-sys-fs-binfmt_misc.automount`: independently
  sufficient to explain the earlier guard failure (historical exact
  predicates were unavailable). After verifying its identity, stopping and
  masking this one built-in unit in the disposable guest cleared the guard.
  No general automount exemption. Both real negative tests denied as intended
  and positive guard restored. No need to install autofs or treat missing
  service as safe. No failed-state reset was necessary in this guest run.
- UDisks2 exact Block registration, explicit direct method and independent
  exclusive read-only FD/seek/bytes/EBADF/release trial passed. Historical
  UnknownMethod's exact failing call remains unproven; the new tested sequence
  works. OSS06 is a qualified **root-only emulated guest candidate**, not
  selected for production discovery/authorization/protection. C remains the
  independent sysfs/udev, kernel read-only, scoped authority mechanism.
- Actual C protection of both initially writable virtual sources, FD access,
  kernel hotplug, reconnect generation and stale handle refusal, unresolved
  journal reopen/denial passed. Both backing SHA-256 values exactly matched.
  Actual service crash/restart and integrated source grants still belong to
  17C.3.
- Separate CIFS application and ZFS/SMB jobs: real scoped ACLs, peer-checked
  import, ddrescue parallel actual loop jobs, verification, saved image
  recovery, grant loss and unmount fallback refusal; independent real
  user/dataset quota denial while pool has free space. Integrated app under
  real quota failure, concurrent writer contention and rename confinement
  still belong to 17C.2.

## Final result: PASS (infrastructure qualification only)

[Standalone workflow 50539404563](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50539404563)
passed all three jobs: regression (155943570712), build/offline runtime
(155943570869), and independent clean archive reload (155945229698).
Regression includes DFTT independent ground truth, native actual filesystem
and mixed image jobs, CIFS, desktop/mobile browser and Linux loop read-only
ABI. Exact development bundle artifact 17330815582. Build evidence 17329804533,
regression evidence 17330264411, reload evidence 17331290138.
[Standalone evidence extracts](evidence/run17b1/standalone-ci.txt).
The clean reload verified archive identity, offline native/app tests,
guest-shaped offline install/TLS/login/resource checks and D+ static loop
only. Not a TrueNAS installation or physical USB pass.

VL01–06 accepted in the tested virtual lab. 17B.1a–c complete. No 17B.2
required. 17C is next, only on explicit user instruction. 17C.1 intake can
reuse this exact accepted evidence; 17C.2–5 remain open. No original media,
no production activation, no expanded privileges or dependencies. No UI
change; existing screenshot gallery retained. 4 S / 40 P / 0 M unchanged;
0/12 H per method. Neither laboratory nor development package qualifies
actual TrueNAS/Lenovo controllers, drives or ACLs. Development remains
NO-GO for production originals. Audit register and successor updated.
