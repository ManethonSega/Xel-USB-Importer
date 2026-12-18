# Run 10: Standalone installation, diagnostics and portability

**Status:** Planned, not implemented by this document.

**Owns:** F02, F31, F42, F44

[Master plan](../tasks/plan.md) | [Tasks](../tasks/todo.md) | [Previous: Run 9](RUN_9.md) | [Next: Run 11](RUN_11.md)

## Objective and dependencies

Produce actual installable offline candidates, not example Compose files alone. C deployment uses a prepared Linux VM appliance/offline installation bundle and documented isolated controller assignment; D+ uses a supported TrueNAS-native app/package and restricted helper only if proved in Run 9. Keep apps/state on designated SSD storage and archive output on selected authorized RAIDZ2 dataset; never place app state on TrueNAS boot SSD by silently modifying host OS. Setup wizard guides necessary administrator and operator steps. No target-user testing until candidate complete.

## Work breakdown

| Task | Work and likely locations | Dependency / size | Acceptance and planned evidence |
| --- | --- | --- | --- |
| 10.1 | Verify supported TrueNAS 25.10 install/import and virtual machine mechanisms, build pinned offline runtime and deployable C VM image/bundle plus D+ install package for proven helper, with manifests/checksums/license inventory/SBOM, integrity and dependency review, trust and storage prerequisites. deployment/standalone, deployment/c, deployment/dplus, CI. | 9.6 / L | Rebuild, validate, transfer to fresh compatible isolated lab environment; start/install with internet disabled, all required binaries/assets available; no unsafe unsupported host modifications. If deployment platform unavailable, label actual artifact and blocked qualification. |
| 10.2 | Setup wizard for method selection, isolated controller/port preflight, trusted HTTPS certificate setup, account/ACL share grant, app/destination capacity, tools, actual CPU/RAM ceilings and safe sample job; beginner instructions with explicit manual administrator actions. | 10.1, 7.1 / L | Walk through clean install and safe blocked states; absent tool, wrong controller, denied share, missing trust and insufficient capacity diagnosed. A sample is never treated as proof of hardware protection. |
| 10.3 | Diagnostics and health checks for real provider/helper, device ownership, port/RO gates, native worker/queue, both storage roles, actual limits and disk/share availability; redacted export and actionable remediation in diagnostics.py/UI. | 10.1, 10.2 / M | Fault-inject lost helper/controller/share, wrong tool/version and resource cap; unrelated saved-image work available as appropriate; no secrets, private paths or identifiers exported. |
| 10.4 | Backup/restore and upgrades: state/settings/registry/queue/history/maps/reports/reference manifest, associated archive transfer/validation or deliberate retained dataset references, protected credentials re-provisioned separately, migration schema and rollback. Never overwrite/delete originals. maintenance.py and deployment scripts. | 10.1, 8.2 / L | Clean install restore, prior runtime upgrade, interrupted migration, missing maps/images, mismatched digest, permission recheck and no auto-resume before approval. Test actual archive copy/reference reconciliation across lab instances, not metadata alone. |
| 10.5 | Stopped C↔D+ installation migration and rollback: stop intake, checkpoint/release all devices, back up state, shut down old service, prove exclusive ownership, validate new method, recover on failure. No live toggle or simultaneous ownership. | 9.2, 10.1, 10.4 / L | Offline clean migration both ways and injected failure, verify map associations/permissions/history, no two owners. If D+ unproved, method migration remains blocked and no dual-mode claim. |
| 10.6 | Full integrated candidate audit and release packaging, version/tag and version-specific installation manual, screenshots of all screens, end-to-end isolated rehearsal and target qualification kit for Run 11. | 10.1–10.5 / M | All executable offline dependencies, actual install/upgrade/uninstall retention behavior, exact artifact tested; clean start without internet, regression tests across all 44, known limits listed, no original data. |

## Test matrix and exit gate

- F02/F31/F42/F44: complete wizard, supported offline actual install candidates, diagnostics, fresh upgrade/restore and cross-install state/archive integrity, stopped migration both ways where available.
- F01/F03/F30/F43: offline assets and local TLS, scoped account, fail closed, retention, no disk data destroyed by uninstall/rollback. Protect originals, output and maps; independent backup/snapshot are not interchangeable.
- H10/H11/H12 rehearsal: clean installs in developer environment, offline restart, browser reconnect, restoration and rollback. Document target-only checks with precise prerequisites.
- Run general packaged tests, actual browser screenshots across desktop/mobile, fixture and controlled native workflows. Produce installer hashes, dependencies/license/SBOM, test bundle and versioned beginner guide. No automatic source access on installation.

Checkpoints after 10.2 and 10.4. Execute [common contract](../tasks/plan.md#mandatory-execution-contract-for-every-run). Only call software-complete if all 29 gaps plus original 15 S integration tests meet software acceptance; otherwise report blockers. This is the intended point to prepare Xel's test kit, not to expose irreplaceable media. No hardware qualification claim.

## Incoming handoff

Pending actual Run 9 outcome. Run 9 must revise the deployment/worker/budget/privilege constraints and acceptance criteria here.

## Mandatory successor update

Edit [RUN_11.md](RUN_11.md) with exact release candidate commit/tag, artifact locations/hashes, supported setup prerequisites, installation and rollback instructions, complete 44-item software evidence, actual C/D+ status, required disposable drives/isolated test dataset, target-only risks and test parameters. Tailor H01–H12 to verified artifacts; list blocked requirements and owner without skipping any. If software not complete, mark acceptance blocked and propose prerequisite remediation rather than asking Xel to test incomplete or unsafe software. Update master plan/checklist.
