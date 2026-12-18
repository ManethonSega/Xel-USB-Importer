# Run 4: parallel jobs, settings and operator workflow

Version **0.4.0**, development-only. Parent `098d4c34bc21d80702676696150e11bf9d9848ce` (standalone packaging checkpoint). The local starting Git tree matched the prior checkpoint exactly. The original Revision 1.1 specification is unchanged.

## Implementation

- Schema migration 5 adds durable queue ordering, explicit local schedule with UTC offset and IANA zone, action requests, execution timings, job settings, progress, provenance and retry links. Existing job/manifest/image tables and data are preserved.
- One shared dispatcher admits two jobs initially, up to four configured, one deep recovery at most, and one job per physical device. A queued same-device task retains its reservation but cannot acquire the device until the first worker releases its handle. Source inspection/authorization, identity, parent and storage capacity are checked again at execution. Queued and running work after a service restart remains interrupted for explicit review, including future/missed schedules.
- Pause/cancel are cooperative checkpoints; a complete result that wins a race against cancellation remains complete, but interrupted work requested to cancel reports cancelled. Cancellation never removes output. Retry creates a distinct folder and verifies the approved source identity; recovery scans restart instead of pretending there is a dependable checkpoint. One-time approvals are consumed by one lease; a subsequent job needs another approval or a reliable remembered grant.
- Profiles Eco, Balanced, Performance, Intensive and Custom are validated against the observed CPU/memory budget. Queue admissions, one deep scan, priorities and managed-copy aggregate rate are applied in the app. Reductions in slots drain existing jobs, and memory pressure can hold new admissions. CPU and RAM are external cgroup/container ceilings, not thread counts; differing requests are explicitly pending admin action. A cgroup v2 reading includes observed ancestors, but invisible parent limits cannot be claimed. Aggregate memory is charged memory, not just Python RSS. No privileged resize interface is introduced.
- Dashboard/navigation, import/imaging/recovery controls, history, reports and settings use local responsive assets. Progress reports durable verified bytes, processed bytes, stage, rates where measurable, queue reason and errors. ETA stays unknown when work remaining is not reliably predictable. Dashboard includes available capacity above the reserve, approval/removal state and alerts. In-app alerts do not require external service.
- Authorized report endpoints provide JSON, plain text and CSV. CSV cells containing untrusted text are escaped against spreadsheet formula interpretation; reports include source/target, events, coverage, hashes, durations and settings. Duplicate warning is advisory, exact size plus SHA-256, scoped by user's destination grants and limited to 1000 matches. No original paths are merged or deleted.
- Offline container adds timezone data and runs with two CPU and 4 GiB memory ceilings during qualification. A separate three-process load test observes aggregate CPU and charged memory. C and D+ templates set web-service caps, without broad privileges. No runtime network downloads.

## Requirement results

| ID | Evidence and remaining gap |
| :-- | :-- |
| F22 | Two real concurrent fixture worker threads with independent image maps; third same-device file-import partition selection queues, one unplug does not stop the other. Mixed import/recovery also use same manager. Native USB topology and physical transfers remain blocked. |
| F23 | Queue reorder, repeat pause/cancel, safe image checkpoints, resumption and fresh-folder retry checked. Active copy pause occurs at a chunk/file boundary; signature scans restart. Native-engine checkpoint/cancellation requires qualification. |
| F24 | Durable progress/queue and responsive UI, browser reload regression added. Verified/processed bytes are distinct, speed samples accumulate fast chunks over at least 250 ms and ETA intentionally unknown when no reliable estimate exists. True device and pool metrics pending. |
| F27 | Authorized JSON/text/CSV, exact report provenance, retained prior output, escaped formula-like cells and denial for another user. Run 5 restore and migration acceptance pending. |
| F28 | Completion, interrupted/cancelled, low-space and approval alerts; existing partial-image/skipped-import regression prevents false success. Physical alerts remain unqualified. |
| F29 | Persistent preferences, shared copy pacing and concurrent slots; native package test checks cgroup ceilings and measures multi-process load. Actual dynamic CPU/RAM changes require external configuration. Target guest/helper budget and stress qualification pending. |
| F38 | Earlier-import and exact hash duplicates with all paths preserved; report scope, equal-size different-content distinction and no deletion checked. No global pool scan. |
| F39 | Explicit timezone/offset including DST validation; changed source, revoked approval, low space and restart/missed schedule held for review. No automatic catch-up. |
| F41 | Five profiles tested for available and oversized budgets; requested/effective values and pending differences shown. Production host profile qualification remains open. |

## Development test commands

- `python -m unittest discover -s tests -v` (66 tests in the final suite; exact commit CI reruns them).
- `python -m compileall -q xel_importer deployment tests`, `node --check xel_importer/static/app.js`, shell syntax checks, Git diff check.
- `PYTHONPATH=. python deployment/standalone/offline_smoke.py --allow-missing-tools` for explicitly limited source-checkout HTTPS smoke. No native tool or container claim from this flag.
- GitHub Actions standalone workflow is required for actual native tools, browser desktop/mobile, aggregate container resource tests and independent archive verification/reload. The workflow report is the canonical evidence for the exact revision. Local Chromium wrapper lacks its executable; local Docker and recovery binaries are absent.

## Release gate

No real USB access is enabled. C and D+ are still unqualified, including hardware write protection, arbitrary devices, actual native engine integration, full guest installation, SMB ACLs, ZFS storage and hardware acceptance. TestDisk qualification remains startup/version-only; there is no repair operation. Existing fixture recovery loads only small known fixtures and is not suitable for arbitrary multi-terabyte images. No driver safety or physical performance evidence can be implied by container or fixture tests. No production claim until Run 5 software/release checks and applicable server acceptance pass. Do not ask the operator to test before that gate.


## First Run 4 CI result

[Workflow 50338986070](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50338986070), commit `616b5d0a36b0978f8990258b28cfccdfdfda5c4e`: actual runtime build passed, including all six native-tool checks, the cgroup test (1.98 CPU equivalents and approximately 105 MiB additional charged memory across independent workers; 2 CPU / 4 GiB observed ceilings), and offline application smoke. All 65 regression tests and both desktop (1280×900) and mobile (390×844) browser flows passed, with no external requests. A follow-up change fixes rate sampling starvation when every chunk interval is below 250 ms and adds exact equal-size/nonmatching duplicate and cross-engine same-device queue checks. Repeat the entire standalone workflow for the final commit, including independent reload. The independent archive reload also passed (2.02 measured CPU equivalents during the bounded sampling window, 110600192 additional charged bytes). The first run results do not replace final revision evidence.
