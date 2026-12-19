# Run 18: USB discovery and complete file import (Option C)

Status: IN PROGRESS, 19 December 2026. Authorized by Sega. No production activation; no original media, RAIDZ2 members, boot/app SSDs or physical controller access.

## Intake

Exact main: [7e77f9b](https://github.com/ManethonSega/Xel-USB-Importer/commit/7e77f9b07004aa10c6646d9c2679f671dd4755ac), tree dfd2d898194bc63f22f4652f426cf528a796b391. Qualified implementation 3ccc1e8, six of six hosted jobs passed ([Run 17D](RUN_17D.md), [virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984160), [standalone and independent offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50543984144)). No 17E. Preserve all F/E/OSS/H and previously tested boundary contracts. Strict 4 S / 40 P / 0 M; H 0/12 per method. Run 19 is not yet ready.

Active work isolated on `feature/run18-option-c`; main stays at accepted baseline pending review and qualification. Direct git clone failed certificate verification; authenticated connector fetched text files at exact ref for local diagnostic. No TLS bypass. Binary corpus not restored; local tests are focused only, not a complete checkout or full suite.

## Approved slices and verification

Follow [remaining runs](REMAINING_RUNS.md#run-18-usb-discovery-and-complete-file-import-option-c) and [execution protocol](RUN_EXECUTION_PROTOCOL.md).

| Slice | Work and proof | Status |
| --- | --- | --- |
| 18.1 | Compare UDisks2/udev and sysfs; exact block and partition identity; duplicate serial, stale reinsert, A unaffected by B, internal disk exclusion; real guest test and fail-closed invalidation. | Intake and RED reproduced; review ongoing |
| 18.2 | Read-only SMART JSON under exact approved lease; timeout/unsupported/unknown remains unknown, no self-tests/writes; safe image-first advisory. | Not started |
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
