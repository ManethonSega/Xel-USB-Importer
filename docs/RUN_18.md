# Run 18: USB discovery and complete file import (Option C)

Status: IN PROGRESS, 19 December 2026. Authorized by Sega. No production activation; no original media, RAIDZ2 members, boot/app SSDs or physical controller access.

## Intake

Exact main: [7e77f9b](https://github.com/ManethonSega/Xel-USB-Importer/commit/7e77f9b07004aa10c6646d9c2679f671dd4755ac), tree dfd2d898194bc63f22f4652f426cf528a796b391. Qualified implementation 3ccc1e8, six of six hosted jobs passed ([Run 17D](RUN_17D.md), [virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984160), [standalone and independent offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984144)). No 17E. Preserve all F/E/OSS/H and previously tested boundary contracts. Strict 4 S / 40 P / 0 M; H 0/12 per method. Run 19 is not yet ready.

Active work isolated on `feature/run18-option-c`; main stays at accepted baseline pending review and qualification. Direct git clone failed certificate verification; authenticated connector fetched text files at exact ref for local diagnostic. No TLS bypass. Binary corpus not restored; local tests are focused only, not a complete checkout or full suite.

## Approved slices and verification

Follow [remaining runs](REMAINING_RUNS.md#run-18-usb-discovery-and-complete-file-import-option-c) and [execution protocol](RUN_EXECUTION_PROTOCOL.md).

| Slice | Work and proof | Status |
| --- | --- | --- |
| 18.1 | Compare UDisks2/udev and sysfs; exact block and partition identity; duplicate serial, stale reinsert, A unaffected by B, internal disk exclusion; real guest test and fail-closed invalidation. | PASS, software qualification at 73b907b |
| 18.2 | Read-only SMART JSON under exact approved lease; timeout/unsupported/unknown remains unknown, no self-tests/writes; safe image-first advisory. | IN PROGRESS, guest-only negative trial; live health blocked |
| 18.3 | Bounded persistent sandboxed TSK stream, FAT/NTFS/exFAT/ext4 actual allocated tree, damaged/locked/unsupported, >4 GiB files, deep hierarchy, exact independent hashes and metadata omissions. | Not started |
| 18.4 | Actual measured Rsync comparison on qualified detached RO trees only; CPU/RAM, throughput, exact checksums/paths, special files, links, delete/overwrite denied. Adopt only if better, no new dependency without approval. | Not started |
| 18.5 | Actual isolated C authority + authorized SMB writer + ordinary web full/selected import/review/verify/report, negatives, desktop/mobile, standalone build and independent offline reload; all F audit. | Not started |

### 18.1 initial RED and design review

`KernelMonitor.changed()` returns a global bool. `Authority.refresh()` and `CAdapter._refresh()` rotate all connection IDs on a block event. Removing B can revoke a still-present A; prior guest lab tested A bytes, not retention of A's original connection ID. Local 18-test baseline: 17 pass, 1 AF_UNIX environment skip; added focused fixture repro, 19 tests: 17 pass, 1 fail (A's original connection absent), 1 skip. [Exact RED reproduction and output](evidence/run18/event-scope-red.txt). The RED fixture intentionally exercises existing boolean monitor contract; not physical hotplug proof.

Proposed event-scope design is **not yet accepted**. Retain kernel/sysfs identity checks, independent scope/grants, read-only/exclusive FD checks, durable journal, full fresh scans, and fail-closed monitor loss. UDisks2 root-only candidate remains experimental. Linux kernel [uevent generation](https://github.com/torvalds/linux/blob/master/lib/kobject_uevent.c) emits DEVPATH, ACTION and SUBSYSTEM; no permission or D-Bus expansion.

Independent adversarial review identified path namespace conversion (kernel /devices vs record /sys/devices), component matching, malformed/ambiguous/unmapped events and duplicate fields, global sentinel dominance across batches, CAdapter grant retention and in-scan race, and inadequate real guest A-ID proof. A second-model review is authorized and requested. No runtime change or new test in standard suite is committed until a corrected candidate is verified. Next: reconcile second review, strengthen baseline tests, implement narrow scope with rollback to conservative invalidation, verify both authority and app, then actual guest and exact hosted gate.

Skills actually used at intake: using-agent-skills for applicable workflows; context-engineering for exact source/roadmap/ledgers; planning-and-task-breakdown for slices; source-driven-development for kernel uevent contract; test-driven-development for baseline/RED; doubt-driven-development for independent review and requested second model; security constraints for preservation of independent boundaries; git-workflow for isolated branch; documentation-and-adrs for evidence; verification-before-completion for exact previous CI and local RED. Full implementation/review/CI/Definition of Done remains outstanding; no claim of completion.

No source access, schema changes, new dependencies, broad privilege or release version change. No new F promotion or H result.

## 18.1 scoped-event candidate (not qualified)

Both independent design reviews completed (one separate context and one distinct GPT-6.3 model, authorized). Findings: strict path mapping and parsing, global uncertainty dominates, no global-to-scoped downgrade, late unmapped event still causes global revocation, actual A ID must be asserted, application grant must also persist. Separate implementation review additionally flagged same-port multi-LUN physical ambiguity and reconciliation exception handling; addressed in candidate. Both actual C authority and application tracker scope only exact disk/direct partition events to the known previous or new physical port, including all LUNs sharing that port. No changes to D+ authorization (truthy any event remains conservative); source FD and journal protection unchanged. On uncertain event, global invalidation remains intentional; a delayed unmapped B event may interrupt A and is not qualified as independent. Socket loss, truncation/flood still deny; repeated events during second scan still block. No unconditional liveness claim.

UDisks2 remains a candidate only; no runtime D-Bus or new dependency. QEMU guest test now requests duplicate USB/SCSI serials and asserts A's exact existing connection after B disappears and returns, stale B rejected, unchanged known bytes. USB serial override documented in [QEMU descriptor implementation](https://qemu.googlesource.com/qemu/+/327ec8d6c2a2223b78d311153a471036e474c5c5/hw/usb/desc.c). Actual guest result is pending; no claim that QEMU exposes the requested identity until hosted test passes. The source-only guest holds no managed import grant; live actual C/SMB browser flow remains 18.5.

Fresh focused checks on candidate: 20 authority tests (19 pass, 1 AF_UNIX skip), 17 registry/inventory tests pass, 13 D+ tests (12 pass, 1 AF_UNIX skip), 9 virtual lab protocol tests pass. Total 59 executed, 57 pass, 2 environment-specific skips, zero failures. [Exact local focused outputs](evidence/run18/event-scope-green.txt). Python compile, Node syntax, standalone shell syntax and pip check passed. The wider local suite started during development, so not exact-candidate evidence; exact hosted regression and native guest, DFTT, package build and independent reload required. No local QEMU/Docker/SMART/Rsync installed and no binary corpus materialized. No physical originals.

Next: inspect exact candidate push jobs, diagnose specific failures within 18.1; then continue 18.2–18.5, not a new numbered run. Strict F/H unchanged; no merge or release authorization inferred.

## 18.1 qualification closure

Exact implementation [73b907b9955ebf9faf20ff5a16a45da77b3ced66](https://github.com/ManethonSega/Xel-USB-Importer/commit/73b907b9955ebf9faf20ff5a16a45da77b3ced66), tree 317d7351ae1ade9ab2371a71582d6ab2cd22043d. Six of six hosted jobs passed on 19 December:

- [Virtual USB](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50546616941/job/155966120509): QMP removal/reinsertion, duplicate serials, preserved A identity, new B diskseq and rejected stale source, unchanged both backing hashes; UDisks2 root-only experimental candidate passed, not adopted as runtime authorization. C, UDISKS, CRASH, SERVICE all PASS.
- [ZFS/SMB](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50546616941/job/155966120775) and [CIFS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50546616941/job/155966120806): passed.
- [Python/native/browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50546616947/job/155966120595): 263 tests, all passed; 114 distinct desktop/mobile PNG captures, [regression artifact](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50546616947/artifacts/17332969654).
- [Standalone build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50546616947/job/155966120988) and [independent offline installation and retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50546616947/job/155968783829): passed; [reload artifact](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50546616947/artifacts/17334045802).

The missing DFTT corpus was restored from exact repository blobs and verified; fresh local complete regression on this implementation ran 263 tests, 261 pass, two AF_UNIX environment skips, zero failures (203.688s). Pip check passed. The previous focused-only limitation is superseded by this specific fresh suite result. No production authorization or hardware F/H claims. Existing udev/sysfs stays the narrow authority route; UDisks root-only experimental open does not establish a superior independently protected runtime. 18.1 closes the planned software slice, not the whole Run 18.

## 18.2 SMART health assessment (in progress)

Sega explicitly approved **guest-only Smartmontools qualification**, conditional on no privilege or writable access expansion, and both independent and distinct-model reviews. No package is added to the standalone bundle, deployment, host or production services. No SMART command against a block device or original media. No automatic wake, self-test, scan, enablement, reset or retry.

Source-based findings: [Debian Bookworm smartctl(8)](https://manpages.debian.org/bookworm/smartmontools/smartctl.8.en.html) defines eight exit bits and caveats of power checking; [Debian smartmontools 7.3-1 Linux backend](https://sources.debian.org/src/smartmontools/7.3-1/os_linux.cpp) reopens a path using O_RDONLY|O_NONBLOCK for the SCSI backend, not the pinned exclusive description, and supports SG_IO plus legacy SCSI_IOCTL_SEND_COMMAND. Passing an FD to a child that can issue passthrough is not safe merely because the block flag is RO. Power-mode handling may not prevent wake; existing native_process rejects nonzero results indiscriminately and is not a security sandbox. Both independent reviewers reject live invocation absent command-level confinement, explicit diagnostic authorization, and release proof. No generic ioctl allowance or additional privilege. Keep actual media health UNKNOWN.

Guest-only experiment: install approved package before any generated USB attaches, after masking both service names and blocking package-triggered services via a guest-only policy-rc.d. Verify daemon absent and masks before attachment and after the C lifecycle; run version and fixed JSON health query only on a private read-only regular test file, as unprivileged worker UID/GID with no supplementary groups, NNP and bounded output/deadline. No inherited source FD. Missing/error JSON must be unknown, never healthy. The new mandatory SMART:LIMIT marker denotes deliberate absence of live diagnostic, not qualification of live SMART. Hosted evidence pending. This does not claim bridge support, real SMART result, wake safety, or a complete SMART integration.

Pure SMART JSON interpretation only: version/schema, exact exit-code agreement, bounds, duplicate fields, type checks, command/transport errors and contradictions fail unknown; explicit successful report is reported-pass (not a guarantee), warning mask or negative report yields alert when consistent; unknown/alert/irreplaceable yields image-first advisory, never starts a job. No app API, persisted status or acquisition adapter. Tests use synthetic inputs, not hardware. RED: absent module prevents test import. Independent implementation review then reproduced a false pass with explicit null support and found contradictory message/daemon-state issues; addressed by strict fields/message checks and successful explicit masked/inactive service property checks. GREEN: 5 synthetic SMART tests and 13 virtual protocol/crash tests locally pass ([RED and GREEN evidence](evidence/run18/smart-interpretation.txt)). Python compilation, Node syntax and pip check passed. Full local/hosted candidate tests pending.

Decision: Keep Run 18.2 open until actual safe live health query can be proven, or Sega explicitly accepts unavailable SMART as a documented limitation and approves continuing with unknown health. Do not invent a separate numbered run or weaken the shared boundary. Strict F 4 S / 40 P / 0 M, H 0/12 per method; main and release remain unchanged.

