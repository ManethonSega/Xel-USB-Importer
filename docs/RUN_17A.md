# Run 17A: Finish the shared safety contract

**Required before Run 18.** Parent: 0.17.0 Run 17 [report](RUN_17.md);
candidate is the commit adding this file, with exact test status in
[evidence](evidence/run17/README.md). Ownership remains F03 F04 F06 F07 F09
F12 F13 F26 F36 F43; findings A01 A02 A04 A06 A07 A08 A09 A10 A17.
No further physical activation. Only disposable images and an isolated,
explicitly approved guest/SMB test share, never Xel's originals/pool/SSDs.

| Slice | Target and verifiable exit |
|---|---|
| 17A.1 | Read Run 17 exact CI and reproduce remaining cases against it, not old code. No new feature work before fix. Run independent negative and positive publication tests for importer, image/map and recovery: ancestor moved between check and rename, output replaced or hard-linked, corruption after earlier entry verification, grant revoke, quota/destination disconnect. Require no completed state for changed trees and no out-of-scope write under the qualified exclusive ACL contract. Reuse shared writer primitives, keep distinct engine mechanics. Verify hashes of actual published names with bounded checkpoint reads, accurate error reports, no replacing rename, no accidental delete. |
| 17A.2 | Prove durable least-privilege destination credential in isolated CIFS, exact authorized subtree and denied sibling, service restart/revocation and genuine ACL/quota failures. Probe and reservation need independent tests; test role denial, durable settings event trail, same-client/other-client login and proxy assumptions. No broadening root request. If architecture or credential change is needed ask Sega before implementing; restrict demo and real share paths independently. |
| 17A.3 | Qualify C guest pre-mount controller/volume exclusion with actual disposable sources, stable identity independent of event epoch, uncertain admission/close/restart quarantine on both authority and app sides, reviewed release only. Compare narrow UDisks2 OpenDevice read-only/exclusive against existing udev/sysfs (deny unapproved/in-use/writable/internal). If no qualified guest or independent ACL lab, mark BLOCKED and request resource/permission, do not bypass. D+ contract remains separately required, not broadened. |
| 17A.4 | Review all native invocation and degraded availability, manifest mismatch/missing-tool refusals; run existing DFTT independent corpus and known fixture recovery (no lowering expected checksum). Execute exact revised CLI/web ordinary path where qualified, full unit/API/native/browser and installed build/reload. Inspect screenshot artifacts, 106 historical states including 12 C/D+ log names; audit visual changes where artifacts available. Update docs, all 44 ledger and exact next Run 18 plan and commit. |

**Tests:** RED first on Run 17 for each new reproduced defect; GREEN on corrected
candidate. Existing Run 17 regressions remain independent acceptance targets.
Follow [protocol](RUN_EXECUTION_PROTOCOL.md), `python -m unittest discover -s tests -v`,
compileall, node check, shell syntax, pip check, exact CI three jobs and
offline test_image build/reload. Read all required Agent Skills at start:
using-agent-skills, planning-and-task-breakdown, spec-driven-development,
source-driven-development, test-driven-development, debugging-and-error-recovery,
security-and-hardening, api-and-interface-design, code-review-and-quality,
doubt-driven-development, incremental-implementation, documentation-and-adrs,
git-workflow-and-versioning, browser-testing-with-devtools, ci-cd-and-automation.
Use existing upstream engines and integration decisions; no runtime network.
If the phase still fails, propose 17B naming actual unresolved cases or block
for explicit user/resource decision. Only successful 17A plus documented
dependencies can unblock Run 18. Actual H tests and original-media use remain NO-GO.
