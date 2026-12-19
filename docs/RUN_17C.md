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
