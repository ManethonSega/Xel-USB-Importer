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
All VL gates pending exact CI; 4 S / 40 P / 0 M and hardware H unchanged.
Run 17C carries original 17B gates, then Run 18 only if accepted.
