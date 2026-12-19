# Run 17B: Close or explicitly block the remaining common safety tests

Do not start this corrective run until the exact Run 17A CI results are read.
Run 18 is gated on accepted safety contracts. Do not count mocks or the
presence of upstream tools as full F acceptance. The 44 original requirements
and both methods remain in scope. Use Agent Skills per the execution protocol.

| Gate | Remaining evidence and owner |
|---|---|
| 17B.1 Exact candidate | Developer: inspect all three Run 17A jobs, artifacts, DFTT exact checksums and screenshots; repair any failure with a RED/GREEN regression, repeat full package and independent offline reload. |
| 17B.2 Destination confinement | Developer/admin: qualify a separate authorized CIFS account and share, server-side exclusive namespace permissions, sibling denial and real per-account/dataset quota with two isolated clients. Demonstrate moved ancestor, competing writer, grant revoke and disconnect during actual writes, no false completion or silent fallback. A capacity exhaustion simulation is not an ACL/quota proof. |
| 17B.3 Independent C guest safety | Admin: provide isolated Linux VM with a dedicated disposable/test USB controller, no originals/boot/app/pool devices, and authorize its independent guest-only lab. Developer: compare official UDisks2 read-only/exclusive FD interface with existing sysfs/udev, test real pre-mount exclusion, restart after admission/close interruption and reviewed release; inspect persistent journal and document deliberate stopped-service recovery, never auto-clear uncertain holds. No broad D-Bus or device permission. |
| 17B.4 Browser invalidation | Developer: reproduce and fix stale import/imaging preflight responses after blocking/revoking source; backend remains enforcing. See [browser review](evidence/run17a/browser-review.md). |
| 17B.5 Acceptance | Developer: rerun original negative and positive cases on the exact candidate, verify actual supported source/destination route, cross-check all 44, record any remaining physical-only gates separately, update Run 18 and commit. |

If actual guest or ACL resources are unavailable, mark the phase BLOCKED and
request them rather than running another nominal development phase with no
new evidence. No hardware activation, target testing or original data access
is authorized by this corrective plan alone. Keep D+ independently required.

## Infrastructure resequencing (approved)

Sega requested establishment of a permanent automated virtual laboratory.
[VL01–06 contract](VIRTUAL_LAB.md) is the implemented infrastructure slice
of Run 17B; **all** above original acceptance gates carry to
[Run 17C](RUN_17C.md). Run 18 remains gated. The exact Run 17A CI has passed
all three jobs; that does not establish real independent guest USB or quota
coverage. See [actual lab evidence](evidence/virtual-lab/README.md).
