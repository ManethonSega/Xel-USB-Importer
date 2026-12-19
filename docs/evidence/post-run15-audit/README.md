# Post-Run-15 audit evidence

[Audit](../../POST_RUN_15_OPEN_ENDED_AUDIT.md) · [Historical Run 15 evidence](../run15/README.md)

Audited runtime source is cdf26101a2686038f1a7aadbfb97c230c63a605a, unchanged in GitHub main 95aacc390ebf347e7b440567917596fcb54a57b4 when the audit began. This is diagnostic evidence, not fixes or release approval.

## Current successful CI checks

[Exact main CI run 50510241304](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50510241304): all three jobs completed successfully.
- [Regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50510241304/job/155852709652): retrieved log, 181 tests in 40.750 s, no skips; actual disposable reviewed GNU ddrescue, loop/CIFS lab, peer-checked broker, desktop/mobile browser in simulated/fixture states, both physical gates blocked.
- [Build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50510241304/job/155852709805): success.
- [Independent archive reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50510241304/job/155854284158): success.

Previous exact runtime CI run 50509185167 evidence and four downloaded ZIP hashes were independently matched again. The 106 checked-in captures all matched SHA-256 from the [manifest](../../screenshots/run15/MANIFEST.md). No fresh hardware data, pool, actual USB source or target TrueNAS access. Local Docker absent.

## Fresh local regression and static checks

Run from repository root:

```sh
python -m unittest discover -s tests -v
python -m pip check
python -m compileall -q xel_importer deployment tests
node --check xel_importer/static/app.js
for x in deployment/standalone/*.sh; do sh -n "$x"; done
git diff --check
```

Local test result: Ran 181 tests in 40.513s, OK (skipped=2), 179 passed. Skipped `test_socket_peer_status_bounded_read_and_disconnect` and `test_socket_protocol_and_client_peer_identity` due to executor Unix socket restrictions (both exercised in current CI). Other commands succeeded. Local browser replay attempted with bundled system path, but /usr/bin/chromium wrapper pointed to missing executable; local HTTPS check previously reached browser launch. Current CI explicitly logged desktop 1280x900 and mobile 390x844 passes and no external requests. No new screenshots because runtime did not change; gallery provenance remains the actual Run 15 tested revision.

## New failure injection, current runtime

Run from repo root in developer environment. [reproduce_workflow_defects.py](reproduce_workflow_defects.py) uses existing ArchiveTests setup and only its generated temporary fixtures. It does NOT attach hardware, inspect real disks or require elevated privileges. Intentionally changes disposable destination state while a fixture operation runs. It is an audit reproduction (not a regression pass or a shipping feature), and will need adaptation to assert safe denial after the defects are fixed.

```sh
PYTHONDONTWRITEBYTECODE=1 python docs/evidence/post-run15-audit/reproduce_workflow_defects.py
```

[Observed reproducible output](workflow-observation.txt). Both workflow reviewer and orchestrator ran the tests. Five defects: false verified recovery on changed file; false verified recovery after a directory moved outside its authorized target; false full image completion after output path moved/replaced; retained map/DB inconsistency refuses resume; chain state stale after restart. Exact known synthetic bytes only. No actual source or user files.

Additional reproduced observations, using temporary application state and synthetic authority records:

- Non-admin user with no grant updated global min_free_bytes to zero and activation intent, HTTP 200; production gate still closed. Five invalid usernames each got 401 and then legitimate login got 429. Orchestrator reproduced independently.
- Initial schema 10 opened by current Database automatically migrated to 11, no backup files created. Orchestrator reproduced independently.
- Authority reviewer used controlled synthetic monitor and worker: unrelated block event changed ID of unchanged A; failed release followed by epoch rotation allowed two application-level reservations for same stable identity, not proof of two kernel FD holders.
- Authority reviewer confirmed path request authorized whole administrator-selected root, including sibling folders. Not a bypass of administrator approval, but scope is broader than requested.
- Deployment reviewer used non-writable 0500 disposable directory: import and image preflight reported can_start=true, actual import stopped EACCES; no unauthorized physical write.
- Deployment reviewer created 201 completed temporary jobs: history returned only 200, oldest unavailable in collection, offset query ignored.
- Configuration trace: three shipped Compose defaults 0.14.0-dev vs current 0.15.0, pull disabled; no actual Docker template boot performed locally.
- Source-review findings such as native scale limits, queue delay classification, advisory-only integrity gate, missing physical production composition and release asymmetry are identified as code-confirmed, not runtime reproduction claims.

## Targeted mutation verification

In a fresh temporary copy, removed the prior-range SHA comparison from `reviewed_native_acquisition._checkpoint_rows` only. Ran `test_run15.Tests.test_map_regression_and_changed_bytes_denied`. Result was expected failure: `AssertionError: SourceDenied not raised` at tests/test_run15.py:90. Current unmodified full suite passes that test. This establishes that guard is covered; not an overall mutation score.

## Limits

No available local vulnerability scanner (`pip-audit` absent) or coverage tool, no current advisory pass claim. SBOM and pinned Python package list already present. No full vulnerability/secret history scan, full browser accessibility audit, production performance benchmark, different-model/external CLI review or hardware qualification. No original data used. Do not treat successful fixture CI as deployment authorization.
