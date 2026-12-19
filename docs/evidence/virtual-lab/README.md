# Virtual laboratory evidence

Input: Run 17A [3cee12c](https://github.com/ManethonSega/Xel-USB-Importer/commit/3cee12c0547a81fbb4f7a569db940edbe8d549d3)
and [exact Actions 50527725009](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50527725009): all three jobs passed, 218 regression
tests, scoped real CIFS lab passed (quota LIMIT), 106 browser capture log
entries, bundled runtime and clean reloaded offline tests passed. No new
visual audit of those historical captures needed for infra-only changes.

## 17B local evidence

- [RED: protocol implementation absent](red-protocol.txt). Three new
  contract tests prove exact unique SHA512 member, QMP greeting/result
  identity and events, malformed/missing/error response rejection.
- [Full regression](local-regression.txt): 221 tests, 219 passed, 2 original
  AF_UNIX executor skips. Local protocol tests 3/3 passed.
- Python compileall, Node syntax, shell syntax, pip check and diff checks
  passed. No app runtime changes; version 0.17.1 retained.
- Real QEMU, Samba/CIFS and OpenZFS tools/privileges absent locally;
  new exact Actions workflow must run. This does not constitute a green
  laboratory. Check [Actions](https://github.com/ManethonSega/Xel-USB-Importer/actions).

## Design and second-model review

User explicitly approved both independent and cross-model review. A fresh
reviewer and a different OpenAI model (GPT-6.3-astra) separately reviewed
the design/host orchestration, not repository credentials or personal data.
Findings reconciled: kernel ZFS availability must be proven, deny missing
prereqs; QMP events plus guest sysfs/netlink evidence; use writable generated
backings and hash even after unsuccessful runs; no filesystem mounts on USB
source; UDisks2 trial separate from masked C guard; checksum exact cloud
image, reject external backing, explicit boot order, bounded cloud-init
completion; disconnect network at hypervisor then guest confirmation; exact
ordered serial markers, final shell marker and full final log check; actual
quota allocation, fsync, pool sync, two credentials, verify sibling accessible
by positive control, independent SMB sessions and server-side ownership.
No external vendor invocation; different model review on platform.
Remaining risk: QEMU emulated device, hosted runner kernel availability,
cloud-image provisioning and Samba quota mappings need exact runtime tests.

## Skills and gate

Using Agent Skills, context/spec/planning/constraints, source-driven
development (official references in contract), independent doubt-driven plus
second-model review, RED/GREEN incremental implementation, security safety
boundaries, five-axis code review/simplification, CI automation and observable
artifacts, debugging/error recovery, Git/documentation and handoff. No new
runtime dependency or physical access. Contract in [VIRTUAL_LAB](../../VIRTUAL_LAB.md).
## Exact hosted evidence

Code commit [befcf16](https://github.com/ManethonSega/Xel-USB-Importer/commit/befcf16d3e15f2f54a7d309e1f5e114e57ec23fb).
[Virtual laboratory 50530882488](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50530882488):

- VL04 passed: independent actual CIFS application laboratory, including
  native verified copy, parallel ddrescue, image extraction and revoked ACL.
- VL05 passed: separate real file-backed OpenZFS pool with actual per-user
  and dataset quota enforcement over two authenticated CIFS sessions and
  positive sibling ACL control. See [selected log lines](storage-ci.txt).
  This is server-side quota evidence, not yet app import/recovery quota evidence.
- VL01–03 guest job failed at the 600-second provisioning timeout;
  Debian booted, installed UDisks2 and stalled while rebuilding initramfs.
  Both generated writable source backing hashes remained exact. See
  [guest failure artifact](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50530882488/artifacts/17326779299)
  and [selected diagnostics](guest-provisioning.txt). USB had not yet been attached.
  Targeted correction: exclude optional apt recommendations in the disposable
  guest, retain needed dependencies/polkit, retain normal dpkg triggers, and
  print bounded serial diagnostics on failure. New local contract test passes;
  exact corrected hosted guest qualification remains required.
  Correction [806b4a6](https://github.com/ManethonSega/Xel-USB-Importer/commit/806b4a6f0379676f3138bfcd5fa502301352bf35):
  [laboratory 50532130712](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50532130712)
  and [standalone 50532130578](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50532130578).
  Corrected local suite: 222 tests, 220 passed and 2 original AF_UNIX skips;
  [local correction regression](correction-regression.txt). Both new hosted
  workflows started; final result pending at evidence publication.
- VL06 workflow executed on exact first code commit; first guest attempt failed, corrected hosted workflow must pass.

[Standalone 50530882466](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50530882466):
bundled runtime build and hosted Python/browser regression passed (221 tests);
independent archive load/offline retest passed. All three jobs SUCCESS.

4 S / 40 P / 0 M and hardware H unchanged.
Run 17C carries original 17B gates, then Run 18 only if accepted.

**Subsequent exact correction outcome:** 50532130712 guest failed after real Debian boot and USB enumeration, two storage jobs passed again; standalone 50532130578 all three jobs passed. [New corrective gate and baseline evidence](../../RUN_17B1.md). Earlier pending lines above are historical.

## Run 17B.1 exact qualification

Code `bf6c8a7d4a4232d480ddc0040f2aed7236b61322`, [lab workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50539404643),
all three jobs passed. Guest artifact 17330726160, CIFS artifact 17329744313,
ZFS artifact 17330685415. Permanent repository evidence:
[guest](../run17b1/guest-ci.txt), [hashes](../run17b1/source-checksums.json),
[storage](../run17b1/storage-ci.txt). See [full report](../../RUN_17B1.md).
No physical qualification.
