# Automatic multi-volume continuation, Run 22.5

[Operator steps](../../../README.md#start-and-continue-an-import) · [Source at f7f6034](https://github.com/ManethonSega/Xel-USB-Importer/tree/f7f6034109c93a7ede3f17ac97b2b59a72db71e5) · [Prior 16-task qualification](private-server.md) · [Package receipt](offline-automatic.json)

## Scope and decision

The operator requested automatic continuation in both acquisition modes, with no second approval for the same file import. The preceding implementation at `6ad0ee8` limited in-place continuation to one matching volume after fresh approval. This change applies to new mounted file imports. It retains the deployment defaults, job queue, existing SQLite schema and separate imaging and recovery decisions. No dependency, service capability or production installation was added.

An approval covers the original operator, acquisition method, source, authorized folder and selection. A reconnect uses a new job ID and a fresh supervisor review. The previous worker must have released its lease. Xel does not grant general access to the reconnected source. It does not resume a different job using the same serial number.

1. Record the original inventory and selection, device and partition properties, destination and access decision. Check all selected volumes before the first publication, including partitions the copy loop has not reached. Store content digests in existing job events.
2. On interruption, keep the folder and reports. The background service can admit a new attempt once the original scope matches and the queue has space. The operator does not have to open the browser. History links attempts with `continued-from` and `continued-by`.
3. Recheck partition headers and selected contents. On each volume, compare prior publications against the source, retained file, folder identities, size, modification time and SHA-256. Reject unexpected files and changed or unconfirmed output. Credit previously published files in the space check. Stage unfinished files separately and publish without overwriting.
4. Honor **Stop and keep files**, **Cancel**, revocation and disabling access. For an interrupted job, **Stop automatic continuation** sends `{"action":"stop-auto"}` to `POST /api/jobs/{id}/action`. Only the owner with current destination access can do this. A deliberate restart can qualify for future recovery after revalidation. A restored database cannot silently restart an old import.

The optional `automatic_continuation` flag on an interrupted job exposes its stop control. On a source it indicates an automatic attempt in progress. It does not authorize preview, inventory, imaging or other jobs.

## Verification

The source and package checks below target `f7f6034`. The two focused Linux and private mount jobs ran on `d4f8cb7`. The [only subsequent changes](https://github.com/ManethonSega/Xel-USB-Importer/compare/d4f8cb7c6dd41dcdcea487b32616c496a7cce362...f7f6034109c93a7ede3f17ac97b2b59a72db71e5) corrected on-screen instructions and added a test for that wording.

| Check | Result and boundary |
| --- | --- |
| Local regression | 792 tests, 765 passed and 27 skipped for environment limitations. All 19 continuation tests passed. Node checks covered the approval prompt, revoke control, stale replies and progress. |
| [Focused Linux tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52081965656) | Nine groups ran 403 test cases without skips, including both automatic dispatch paths. |
| [Private mounts](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52081965625) | Each method released the mapping after revocation. Exclusive device reopen and unchanged original bytes were checked. |
| [Ordinary app and browser](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52083734285) | Both four-volume reconnects passed. D+ retained 110 files on deliberate restart and 66 after a web process crash, each out of 322. With release evidence withheld, 62 receipts remained available for inspection and the job stayed on hold. |
| [Virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52083750914) | All three jobs passed, including emulated USB, unchanged backing files, ZFS quotas, CIFS access withdrawal, disconnection and refusal to write to a local fallback. |
| [Hosted regression, build and independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52083750922) | 790 tests passed with two optional media and QEMU cases skipped in this job. Build and clean-runner reload passed. Both package routes passed whole and selected GPT imports. D+ retained 70 of 322 files after operator stop and 42 of 322 after automatic web crash recovery. The build and reload manifest digests matched. |

The [four-partition test](../../../tests/lab_run225_c_browser.py) uses a generated GPT drive containing FAT16, FAT32, exFAT and NTFS. One HTTPS session starts the whole drive for C or selected files on all four volumes for D+. After the first volume publishes, the fixture interrupts the worker, checks the source hash and detaches the loop. A new process with a fresh supervisor profile must finish with no login and only one original approval. An independent SMB check compares the exact names and bytes, verifies excluded siblings stayed out and checks the first volume's file identities. The [D+ restart test](../../../tests/lab_run225_simultaneous.py) separately exercises a live web process loss and a withheld release receipt. The package checks exercise whole and selected GPT imports on both methods and D+ process recovery. The injected four-volume interruption runs from the source checkout.

[Browser artifact](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52083734285/artifacts/17966037678) · [Current screenshot inventory](browser/automatic-gallery.json) · [Earlier browser captures](browser/gallery.json)

The downloaded artifact matched GitHub’s SHA-256. All 64 PNGs decoded. Every scenario from `6345d24` was present, with no added names. Six full-page captures had different heights and all widths matched. The updated [Jobs capture](browser/automatic-jobs.png) shows the correct reconnect instruction, progress and previous attempt. The [mobile release hold](browser/automatic-hold.png) shows the retained report. The older captures remain historical.

## Failures found and corrected

* Review of the [earlier browser output](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52081965579/artifacts/17965134495) caught a stale single-volume instruction on Jobs. A Node assertion failed on that page before the correction. The Jobs page and reports now describe automatic continuation and use the label shown in navigation.
* The first hosted successor was rejected because the worker reused a browser-only inspection path. The worker now validates the job binding and opens its own lease. The browser cannot use an automatic review. A full dispatcher test covers each method.
* Consolidated review found that an untouched partition needed evidence before any file was copied. The new first pass covers it. Reconnect also checks the correct per-volume staging directory if a rename completed before the receipt was recorded.
* Review covered withdrawal during preflight, restore, insufficient capacity, a busy queue and repeated disconnects. Tests replace a target, change same-size bytes with the original timestamp, disconnect twice and stop while detached. The deliberate restart case failed before the new readiness check and passed afterward.
* [Focused tests](../../../tests/test_run225_automatic.py) use disposable files with simulated transport or copy boundaries. The hosted jobs supply real mounts, peer services, rsync and SMB with generated media.

Reproduce the local checks from the repository root with the locked development dependencies.

```sh
PYTHONPATH=tests:. python -m unittest test_run225_automatic test_run225_continuation
python -m unittest discover -s tests -v
python -m pip check
node --check xel_importer/static/app.js
node tests/test_access_refresh.js
node tests/test_run225_progress.js
git diff --check
```

## Remaining limits and rollback

Use the prepared disposable services. C admits one eligible source at a time. D+ remains off by default and admits independently reviewed slots. Reconnect to the same port with the same authorized folder. Incomplete first scans, unresolved releases, ambiguous matches and changed permissions can hold the job. A guest authority that loses its own release evidence cannot confirm a simultaneous web and authority crash. The four-volume test simulates interruption and reconnection, without qualifying a physical plug pull, machine power loss or the Lenovo server.

Reading the selected trees before publication adds I/O. [Earlier timing results](private-server.md#t14-performance-decision) apply to the earlier revision. No throughput guarantee is made for this version or for a 12 TB migration. The [requirements register](../../REQUIREMENTS.md) retains all 44 requirements, E01 through E10 and OSS01 through OSS16. H01 through H12 remain open for both methods.

To roll back, stop pending continuation and active transfers, confirm release and stop the services. Back up the database, journals, reports and partial output. Use the complete [previous matched package](offline-candidate.json) and corresponding pre-upgrade state. Keep newer output separate. The previous version cannot automatically resume these multi-volume jobs.

## Execution record

* using-agent-skills, context-engineering, planning-and-task-breakdown, spec-driven-development and constraint-driven-development established the original approval, scope, exclusions and [task record](../../../tasks/todo.md).
* source-driven-development, incremental-implementation, test-driven-development and debugging-and-error-recovery traced the queue and lease paths, reproduced the worker rejection and added behavioral checks. code-simplification kept readiness checks shared.
* code-review-and-quality, doubt-driven-development and security-and-hardening guided the consolidated independent review and its corrections. api-and-interface-design, frontend-ui-engineering and browser-testing-with-devtools covered scoped flags, withdrawal, mobile and desktop behavior.
* performance-optimization, deprecation-and-migration and observability-and-instrumentation covered space credit, extra reads, existing job history, restore invalidation and linked reports.
* ci-cd-and-automation, git-workflow-and-versioning, documentation-and-adrs, shipping-and-launch and verification-before-completion covered hosted evidence, the [definition of done](https://github.com/addyosmani/agent-skills/blob/702dac3bb2282d8c88c003acb15070e21331cd08/references/definition-of-done.md), package identity, operator steps and fast-forward ancestry. The operator requested consolidation. Feature refs are retained.
