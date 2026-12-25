# Run 22.5 evidence

## Intake · 24 December 2026

- Work branch: `feature/run22-5-truenas-import-work`, plan commit `c02fc447790226a88b5c11083097b113a8263d98`, verified baseline `origin/main` `e6b653db989b8f8642d0694bc98f9c6601c05683`.
- The branch initially differed from main only by the seven Run 22.5 planning files. A pre-existing untracked `poetry.lock` was not used or added.
- Exact main workflow `51587565634`, regression job `159444653293`, failed the unchanged Run 18.4 comparison on Xel trial 1 at the 120-second reviewed queue deadline: 30 verified files, 3 pending files and 35 created directories; stage `copying payload`; source image SHA-256 remained `98b38dfd83ae5e0c11ee6717e6374a450f31ed04633df87d1a57a15461ab8789`. Build passed and independent reload was dependency-skipped. This remains the T01 baseline failure; no deadline, corpus or pass criterion changed.
- A local diagnostic first failed before source access because the temporary directory lacked the harness-required `xel-run18-rsync-` prefix. A concurrent scored attempt could not allocate a loop mapping. The corrected sequential diagnostic mounted the disposable generated image read-only and reached application preflight, then failed closed because `xel-fs-reader` was unavailable. These are environment/harness intake failures, not product benchmark results. The existing CI build prerequisites `libtsk-dev` 4.12.1 and `libseccomp-dev` 2.5.5 were then installed in the disposable development environment and the repository's existing `xel-fs-reader` was built; no project dependency or package manifest changed.
- Local default Python was 3.14.2; all repository tests and benchmark commands use `/usr/bin/python3.12` (3.12.3) to match the project contract.

### T01 local reproduction and profile

The corrected diagnostic used the unchanged 33-file/67-entry/33,579,034-byte
corpus, read-only ext4 options and 120-second reviewed queue deadline. It
reproduced the failure at 31 verified files, two pending files and 35 created
directories while still in `copying and verifying`; preflight took 0.970 s.
The independently stored source image remained unchanged at SHA-256
`23783634846612592fcef8a482af18eb216dfb513a3cb336053a9329d3a94e98`.

The diagnostic timings overlap and must not be summed. The final snapshot
recorded: 87 native file/EOF reads in 111.555 inclusive seconds; 57 one-shot
parser calls in 86.920 s; 27,797 local permission calls in 56.706 s; 5,733
authority reads in 53.336 s; 32 stream frames in 26.759 s; 115,651 SQLite
connections in 7.832 s; 357 import checkpoints in 4.715 s; 31 destination
readbacks in 1.176 s; 487 destination-scope entries in 0.597 s; and 167 fsync
calls in 0.076 s. The worker traceback was inside a fresh destination mount-ID
check reached from the authorization callback during a one-shot native read.

This supports profiling T02 but does not by itself authorize fewer checks. The
existing Run 18 dispatch deliberately keeps authority-backed files at or below
1 MiB on one-shot payload reads and performs a separate fresh EOF check; merely
switching those payloads to the existing stream would still require fresh EOF
and can add authorization/process work. T02 remains open for a minimal measured
change that preserves fresh source/destination authorization, bounds, EOF,
verification and release.

The unchanged scored comparison also failed on Xel trial 1 as required for the
baseline: rsync completed the exact manifest in 0.260216 s at 123.065 MiB/s;
Xel timed out after 120 seconds at 29 verified files, four pending files and 35
created directories, still in `copying and verifying`. The harness emitted
`RUN18_RSYNC_WORKER_FAILURE`, rechecked the source in `finally`, emitted no pass
marker and preserved source image SHA-256
`d70e5b3e428857242588826b47bf769b51636894ebf6370d8dbc0c3f48b59316`.
Subsequent trials correctly did not run after the failed first Xel trial.

## Agent Skills availability

The mandatory general Agent Skills plugin content is not exposed in this Cline
session. The installed extension lock registers only the unrelated `cline-sdk`
skill, and no `using-agent-skills`, core workflow skill files or skill CLI were
found. The run can gather evidence and implement independently testable work,
but no affected checkpoint or final gate will be represented as complete until
Sega supplies an approved alternative or the required skills become available.
The actions taken here follow the repository protocol directly: exact intake,
source pinning, RED/failure preservation, focused tests, least privilege,
separate evidence and no unapproved dependency/schema/permission change.

## T03 pristine source intake

- Pinned upstream revision: `15eae93aa50aa8e18944a791b41175121e150522` (`TS-22.12.4.2` context).
- Exact source blob IDs: `import_disk.py` `4bba9e68099a4b50d8a29a2725f057f30615fe7c`; `import_disk_linux.py` `48f3b1dcc0119af79e834b9667e4c3be0dd4e9e9`.
- Exact package records: Debian copyright blob `3af11aad6c24f2560168d088c6c340a4a1ed597e`; setup blob `6bb2de5da5e4eb25777e9f8e6e081141e4352ee7`.
- The package-wide pinned record says `Files: *`, copyright 2016 William Grzybowski, `BSD-2-Clause`; setup metadata declares BSD. The applicable conditions and disclaimer are retained in `third_party/truenas-scale-22.12/LICENSE`.
- Pristine inputs remain outside runtime import paths. `PROVENANCE.json` records Git blob and SHA-256 identities. `README.md` records a function-by-function retained/modified/replaced/omitted ledger. `deployment/standalone/run225_dependencies.json` records that no dependency is adopted by this intake.
- `tests/run225_truenas_harness.py` supplies controlled middleware/process stubs. `tests/test_run225_provenance.py` verifies exact bytes and executes upstream filesystem detection, mount arguments, exact unmount attempt, import orchestration and abort cleanup without a device, mount or destination write outside a temporary directory.

No adapted Xel runtime module, new package dependency, source permission,
schema, broker privilege or release claim is included in this source-intake
slice.

## Focused verification and checkpoint review

- `PYTHONPATH=tests:. python3.12 -m unittest discover -s tests -p 'test_run225_*.py' -v`: 7 passed.
- `PYTHONPATH=. python3.12 -m unittest discover -s tests -p 'test_run18_rsync.py' -v`: 11 passed.
- `PYTHONPATH=. python3.12 -m unittest discover -s tests -p 'test_importer.py' -v`: 22 passed.
- `PYTHONPATH=. python3.12 -m unittest discover -s tests -p 'test_persistent_reader.py' -v`: 24 passed.
- Python compileall, both JSON parses and `git diff --check`: passed.
- Independent `cmp` against the fetched pinned revision and the test-computed Git blob/SHA-256 identities: all four pristine files passed.

Consolidated review of this checkpoint: **correctness**—exact upstream bytes,
controlled functions and failure cleanup are tested; **security**—the archive
is outside runtime paths, no raw device or broad destination input is exposed,
and the benchmark retained read-only mounts/source hashes; **architecture**—the
pristine commit is separate from later adaptation and dependencies remain
intake-only; **maintainability**—machine-readable pins and a function ledger
make future diffs explicit; **performance**—the failed scored and instrumented
baseline is preserved without changing deadlines or claiming a fix. No product
data-protection code changed in this checkpoint, so a second-model critical
review is not yet applicable. The unavailable mandatory Agent Skills content
remains a process blocker for claiming the first T01–T03 checkpoint complete.

## T02 continuation: local candidate, qualification open

- GitHub ref lookup confirmed `main` at `e6b653db989b8f8642d0694bc98f9c6601c05683` and the work branch at `874b305f8974f738991952347d71bb837877ff22` at intake. The reader candidate and its tests were already uncommitted in the workspace. The unrelated `poetry.lock` was left alone.
- The candidate reuses the existing partition-scoped TSK subprocess for regular-file payloads, including single-chunk files. EOF/growth still uses a fresh one-shot parser, and an EOF check on a different partition closes the previous stream. The request budget, authorization callbacks, byte bounds and writer are unchanged. No new package dependency, source permission, schema or mount broker is involved.
- Two earlier diagnostics still reached the 120-second timeout: using a new stream per file reported 19 starts in its partial snapshot; the other attempt reached 31 of 33 verified files. In the reusable-stream diagnostic, the queue finished in 67.797 s with one persistent start, 57 stream frames, 35 one-shot calls including inventory, and 3,212 authority reads. The failing baseline recorded 57 one-shot calls and 5,733 authority reads in a partial snapshot. These are overlapping diagnostics at different completion points, not an additive breakdown.
- The prior local uninstrumented log for the working candidate shows all four unchanged Xel queue trials completed in **68.109, 66.419, 66.594 and 66.086 s**. All eight trials matched the independent 67-entry manifest (33 files; 33,579,034 payload bytes), and the generated image hash stayed `60be344602c647e3aa3725e033ae7254fbc66a298583d892f658c0dce36dc819`. Rsync was the detached comparison only. The local log is not tied to an immutable candidate SHA and does not replace the independent-runner gate.
- Fresh in this session: `python -m unittest discover -s tests -p test_persistent_reader.py -v` under the locked Python 3.12 test environment passed **25/25**, including bounded broker reads, revocation, fresh EOF, partition change and close failure. `pip check` also passed. Prior local logs additionally show the native filesystem corpus and generated-transport managed C/D+ regression passing; they are not package or physical results.

### Skills and remaining gates

The earlier plugin availability note describes intake. This session retrieved the official Agent Skills plugin source at `702dac3bb2282d8c88c003acb15070e21331cd08` (0.6.21) and applied the skill files directly, not through a registered IDE plugin. `using-agent-skills`, `context-engineering`, `planning-and-task-breakdown`, `spec-driven-development` and `constraint-driven-development` were used to confirm the branch, existing task order and unchanged acceptance contract. `source-driven-development` traced the existing native frame and child lifecycle; `debugging-and-error-recovery`, `performance-optimization` and `test-driven-development` checked the failure/profile evidence against the focused reader suite. `incremental-implementation`, `code-simplification`, `code-review-and-quality`, `doubt-driven-development` and `security-and-hardening` scoped the review to parser reuse and source release. `git-workflow-and-versioning`, `ci-cd-and-automation` and `documentation-and-adrs` informed the ref and evidence handoff. The shared Definition of Done was checked; exact candidate verification is still missing. The optional `verification-before-completion` skill was not in this revision.

The terminal briefly recovered. A new controlled regression failed on the inherited candidate: failure to reap the retained parser while handling an EOF denial raised a generic `SourceDenied`. The fix preserves the typed `NativeReleaseUnconfirmed` and latches it even if later cleanup can close the source. The regression then passed, and the focused reader suite passed **26/26**. Python compileall, JavaScript syntax and `git diff --check` completed before the full regression was started. The full run reported **446 passed, two skipped, one failed**: the saved-image permission test expected `0644` but the fixture was created as `0646`. A workspace umask difference is suspected, not confirmed; the terminal stalled again before a targeted `umask 022` rerun could be verified. Do not modify application permissions or loosen the test to clear this result.

**T02 remains open.** No commit, push or candidate CI was verified. Recheck the permission-test result with the CI creation mask, and rerun the unchanged benchmark against the exact candidate. A consolidated independent review and second-model review of the changed parser lifetime/source-release boundary have not run. Keep the original 120-second gate, the 90-second headroom target and the two-independent-runner requirement; run the exact hosted regression, virtual lab, standalone build and independent offline reload. Do not infer rsync adoption, T04 completion, F/E/OSS/H uplift or readiness for Run 23.

### Resumption: permission control and scored run

- Recreated the developer environment from `requirements-test.lock` on Python 3.12.3 (`pip check` passed). The exact `874b305` control and the working candidate both failed the permission test under `/tmp` with `umask 022`. A standalone file creation also returned `0646` under `/tmp`, which has a default POSIX ACL, and `0644` under `/var/tmp`, which does not. No workspace ACL was changed. Using a private scratch directory under `/var/tmp` as `TMPDIR` with `umask 022` passed the unmodified permission test and full regression: **447 passed, 2 skipped, 0 failed**. The skips were the local VHDX probe (`qemu-img` unavailable) and the confined FFmpeg test. All 26 reader tests, Python compileall, JavaScript syntax and `git diff --check` passed.
- Reran the unchanged Run 18 four-trial harness with the release-latch fix, in a private mount namespace with a generated read-only ext4 source. Xel queue times: **119.477, 114.280, 72.530, 72.660 s**. All four met the 120-second queue limit; **trials 1 and 2 missed the 90-second headroom target**. A local regression run overlapped the first part of the comparison, so these figures include possible contention; none of the observed trials are discarded. The harness verified all eight outputs against the same 67-entry manifest and confirmed unchanged source SHA-256 `ce4c832428b1fbb452ac17c66d71352f28b22a986bbb844a282961628f25d177`. The reader, harness and native binary hashes matched before and after this run. The tested reader blob is `efd28c0391798350a139407c9de99cf22e86a18a`. Rsync remains a detached control, not a runtime engine.
- The pinned Agent Skills files were reloaded for this resumption. Debugging used a clean baseline and filesystem control; performance verification used the unchanged scored harness and reports the misses; the Git/CI gate keeps the candidate separate from main and any promotion ref. This is one disposable runner only. The source-release boundary still needs independent and second-model review; no automated external reviewer was invoked without approval. Do not advance T02 or promote from local evidence alone.

### Exact hosted candidate

Both work and candidate refs were verified at runtime candidate `7db7956a47cbb808ab53c54204f8115ba242bad5`, tree `99cc989dd5a7e1eb3a89f39e2064b59e85b339c1`, after a non-forced push. Its reader and test blobs match the locally tested versions. The [standalone workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51637417278) and [virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51637417250) were both in progress when checked. The standalone regression is an independent runner for the unchanged comparison; it must actually complete the four trials before it counts. No completed CI, confirmed package reload, review signoff or promotion is inferred. Retrieve the exact results, including benchmark timing and source integrity, and reconcile the source-release review before closing T02.

### Hosted results and review blocker

- At the next check, all six jobs on `7db7956a47cbb808ab53c54204f8115ba242bad5` had passed: [regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51637417278/job/159611437376), [bundle build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51637417278/job/159611436934), [independent offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51637417278/job/159618764750), and the three virtual-lab jobs `159611434706` (guest/virtual USB), `159611435091` (ZFS/SMB), and `159611435130` (CIFS). The reload repeated the packaged D+ full/selected TSK import and independently verified bytes and release on disposable loop/CIFS, along with the imaging and stopped handoff checks. The GitHub development bundle artifact `17790585968` had archive digest `sha256:1bdd72083efc87551d84f5bd6d382bcbf7e490e06f0b30cd909a7078628269bb`; this is the Actions artifact digest, not an image digest or a release approval.
- Independent hosted Xel queue times on the unchanged corpus: **46.683, 45.572, 46.948 and 47.548 s**. All eight scored trials matched the independent 67-entry manifest; hosted source SHA-256 stayed `303182d285491d2a20bd485a5f174888ae6a9fe6fa9babcd4374905a3675eb4d`. The workspace and hosted runner both passed all original 120-second queue trials. The two local 90-second headroom misses remain recorded; no integrated rsync performance or physical result is inferred.
- Sega authorized the limited external review of the critical source-release boundary. The scoped packet (SHA-256 `cbff93c36b11e58cd8038ec2985d7837277474a4139c28d31b159bbd1c7b5565`) contains only the reader/test diff, the relevant caller and the review contract. Copilot CLI 1.0.129 first refused a text attachment locally. Sending the same packet as prompt input with the approved model (`claude-sonnet-4.6`) and tool restrictions returned **Access denied by policy settings**. No reviewer verdict was returned, no policy was changed, and no alternate model was invoked.

**T02 status: technical checks passed; review blocked.** Keep `7db7956` on the candidate ref without promotion. Obtain a manual independent review or restore authorized access to the approved reviewer before treating the source-release review as complete. Run 23, the TrueNAS runtime port, and physical work have not started; F/E/OSS/H statuses are unchanged.

### Exact local headroom repeat and manual review handoff

Recreated the Python 3.12 environment from `requirements-test.lock` and repeated the unchanged four-trial comparison from a clean `git archive` of `7db7956a47cbb808ab53c54204f8115ba242bad5`, without a concurrent regression suite. Only a generated read-only ext4 image was mounted, in a private namespace. Xel queue times were **71.673, 70.009, 72.685 and 71.113 s**. All eight outputs matched the same independent 67-entry manifest and the source stayed at SHA-256 `6e5fdc44623d98dfb16d62394467500637f1ec7f1fc96c5a3a1099555eb6eaba`. The harness exited 0 and reader, harness and native executable hashes matched before and after. This is additional evidence from the same local runner, not a third independent runner. It does not erase the two previous local headroom misses or prove their cause. No candidate code changed or CI was rerun for this evidence update.

The review packet is reproducible from Git even if the local scratch directory is removed. Run from the repository checkout to produce the exact previously authorized content on stdout:

```sh
{
  printf 'CONTRACT: Read-only code review. Verify that partition-scoped parser reuse preserves fresh EOF, per-read authorization, byte bounds, and fail-closed release. Report correctness, security, architecture, maintainability and performance findings, or no findings; do not create exploit code, modify files, use tools, or propose weakening protections.\n\nARTIFACT: Candidate diff against 874b305.\n'
  git --no-pager diff 874b305 7db7956 -- xel_importer/native_reader.py tests/test_persistent_reader.py
  printf '\nUNCHANGED CALLER (reviewed_import.py):\n'
  git show 7db7956:xel_importer/reviewed_import.py | sed -n '246,287p'
}
```

On this checkout the regenerated packet matched SHA-256 `cbff93c36b11e58cd8038ec2985d7837277474a4139c28d31b159bbd1c7b5565`. No external call was made during this follow-up. Please identify the reviewed SHA and any findings or limitations when returning a manual verdict.

### T04 prep: generated-image detection feasibility only

T04's source dependency is T03. Without altering either runtime ref, exercised installed util-linux `blkid` 2.39.3 on four regular images from the existing formatter-based corpus, plus independently formatted ext2 and ext3 images. Low-level probing used `--probe --offset ... --size ... --output value --match-tag TYPE` on fixed, generated, mode `0444` regular files. Reported types were `vfat`, `ext4`, `ntfs`, `exfat`, `ext2` and `ext3` respectively. The fixed window containing an ext4 image embedded at 1 MiB reported `ext4`; the zero-filled prefix window reported no signature (exit 2). All inputs retained their SHA-256. Nothing in this probe used a USB device, mount, broker or new runtime dependency.

The archived TrueNAS function collapses ext2/ext3 and treats a `vfat` match as `msdosfs`. T04 must keep ext2/ext3 distinct, obtain FAT width from independent geometry or parser evidence, distinguish ambiguous/unsupported/error from no signature, and keep type separate from cleanliness and access eligibility. The regular-image probe does not prove physical read bounds or an authority-compatible production probe. Preserve existing partition, clean-state and source-identity gates; do not reopen a raw device path or introduce an unapproved dependency. T04 implementation and dirty/ambiguous/overlap and C/D+ acceptance remain open.

The pinned Agent Skills source was reloaded. `using-agent-skills` and the shared Definition of Done kept review separate from testing; `performance-optimization` drove the unchanged scored repeat and retention of earlier misses; `source-driven-development` compared the known formatter corpus and actual utility output with the pinned upstream function; `documentation-and-adrs` and `git-workflow-and-versioning` preserve the evidence on the work branch only.

### T04 classification-only slice

25 December 2026; resumed from work `4be1364`, main `e6b653d` and candidate
`7db7956`. GitHub still reports all six T02 jobs successful on the exact
candidate. No independent reviewer verdict is available. T04 depends on T03,
not T02, so this work does not move or promote the candidate.

`classify_probe` adapts the pinned TrueNAS type normalization without opening a
path, spawning a worker, or choosing a mount driver. It takes structured
evidence for one validated scope. FAT width comes from `VERSION`; ext2 and
ext3 stay distinct and unsupported for the proposed fast path. Low-level
`blkid` exit 8 is ambiguous; exit 2 without tags is inconclusive, not proof
of a blank disk. A disagreement with independent same-scope type evidence
does not produce a selectable type. Sources: [pinned blkid
manual](https://github.com/util-linux/util-linux/blob/v2.39.3/misc-utils/blkid.8.adoc#exit-status)
and [VFAT probe](https://github.com/util-linux/util-linux/blob/v2.39.3/libblkid/src/superblocks/vfat.c).

The new suite was RED before the classifier existed. On Python 3.12 with
`TMPDIR=/var/tmp`, 12 Run 22.5 tests passed (five new and seven provenance).
Existing focused suites passed: importer 22, persistent reader 26 and benchmark
unit tests 11. The generated regular-file matrix used FAT16, FAT32, exFAT,
NTFS and ext2/3/4 formatters, an MBR window and zero-filled prefix, MBR overlap
refusal, and a dirty ext4 control. The existing guard still flagged dirty ext4
even though its signature was correctly identified. Probed images retained
their hashes. Locks, probe errors, exit 8 and cross-probe disagreement were
tested with structured inputs. Two exploratory combined FAT/ext4 signature
images returned exit 2 rather than 8; neither establishes an actual ambiguous
probe fixture. Neither trial selected a type.

The official pinned Agent Skills files were loaded directly because the plugin
is not registered in this IDE session. The task, spec and constraint workflows
kept type evidence separate from authorization. Source-driven development used
the pinned TrueNAS and util-linux sources; TDD used RED/GREEN and generated
images; security, simplicity and quality checks kept the adapter pure, scoped
and unconnected to mount or copy policy. The shared Definition of Done and CI
cadence keep this focused verification separate from checkpoint qualification.

**T04 remains open:** acquire evidence within the authority read boundary,
test same-scope geometry and actual conflicting/locked/dirty/hibernated/error
cases, and prove the decisions on C and D+. No runtime dependency or existing
route was changed. No new full CI or package reload was requested for this
in-progress slice, and no F/E/OSS/H result was advanced.


## T02 independent review by Copilot Fusion (25 December 2026)

- Reviewer: GitHub Copilot Fusion, the available Copilot Free model selected with Sega's authorization after Claude Sonnet 5.6 was unavailable on the account. The underlying routed model is not disclosed; no Claude model or separate named second-model review is claimed.
- Reviewed candidate: `7db7956a47cbb808ab53c54204f8115ba242bad5`; base: `874b305f8974f738991952347d71bb837877ff22`. The first submission used the two exact GitHub changed-file diff hunks (`native_reader.py`, `test_persistent_reader.py`) and the unchanged `reviewed_import.py` caller excerpt. Formatting and file labels differ from the previously archived shell-generated packet, so its earlier SHA-256 is not attributed to this submission. No unrelated repository context or credentials were supplied.
- First verdict: **INCONCLUSIVE**. The shown fresh EOF, partition scope and fail-closed release paths were supported, but the omitted `PersistentReadSession.read` implementation prevented verification of per-read authorization, frame/byte limits and rotation enforcement.
- With further explicit authorization, a follow-up supplied exact candidate excerpts of `AuthorityStream`, `ReadChannel`, `_run`, `PersistentReadSession`, `ImageReader`, the qualification-client authorization/range/close functions, `MAX_READ`, the reviewed-import callback and source release/quarantine path, and relevant existing controlled-child tests. The review was performed in the same standalone Copilot chat, without attaching the repository or requesting edits, execution or tooling.

### Final reviewer verdict: CHANGES REQUIRED

| Severity | Finding and evidence | Disposition |
| --- | --- | --- |
| Medium | `native_reader.py` `_run` (lines 267–315, particularly 295) invokes `ReadChannel.ready` without `reserve`. `ReadChannel.ready` (lines 244–265) bounds individual requests to the partition and 1 MiB, but not cumulative source traffic for the one-shot parser. The `_run` output limit (line 299) does not bound total broker reads. | Open. Review and qualify an appropriate cumulative broker budget for each parser lifetime, including one-shot fresh EOF/listing workloads; preserve existing authorization, partition and output protections. |
| Medium finding, related observation | `PersistentReadSession.read` (lines 367–415) reserves up to 64 MiB/4096 broker calls per exchange, reset for each of the 64 frames allowed per session. This implies a finite theoretical maximum of 4 GiB of broker-read traffic per full session, not a measured transfer or an unbounded session. The reviewer requests a lifetime-level budget and tests. The existing `test_broker_budget_denies_before_source_read` (lines 218–226) verifies reservation denial precedes the source read, not one-shot or cumulative lifetime enforcement. | Open. Establish workload-appropriate total budget and test cumulative behavior without weakening verified restrictions or falsely claiming this bound was measured. |

The reviewer supported these existing paths after the additional context:

- Fresh EOF: a separate one-shot parser remains in use; the idle persistent parser is retained only for an authority-backed zero-expected operation in the same slice.
- Per-read authorization: checks surround persistent exchanges and authority source requests, and one-shot operations check before, during and after their operation.
- Fail-closed release: release uncertainty is latched, subsequent reader reuse fails closed, the adapter retains the lease on a close error, and the importer quarantines the affected source on unconfirmed release.

This was a static independent AI review of specific excerpts, not a native binary inspection or a new integration test. The candidate's existing six successful hosted jobs and earlier performance results remain valid for their exact revision and scope. No candidate code was changed, no corrective test or CI was run, and the reviewer did not approve the candidate. **T02 remains open due to the medium-severity review finding, rather than solely the previous Copilot access restriction.** The next work is to investigate that finding against the performance and scope contract, develop focused regression tests and an appropriate correction if confirmed, then requalify and obtain a fresh review. Keep the candidate ref, main, Run 23 and physical acceptance unchanged. The T04 slice remains independent and open.


## T02 corrective candidate and re-review (25 December 2026)

- Exact runtime correction [`9da8f02`](https://github.com/ManethonSega/Xel-USB-Importer/commit/9da8f02ec946ae692a805279ac6092fadfbba22f), parent `91f4c20e7137b4dd9d4178b9c9d329ea724e9fa8`. Five new controlled broker/process tests initially failed and then passed (31 focused tests, including the 26 prior controls). One-shot payload and EOF operations reserve a 64 MiB/4096-call budget; list/deleted inventory operations use a separate 1 GiB/131072-call budget. Persistent authority-backed parser lifetime is bounded at 256 MiB/16384 calls, plus the 64 MiB/4096-call frame bound; rotate before a full next frame cannot fit or 64 frames are completed. All charges precede a source read. These are engineering limits on logical requests per parser, not physical storage throughput or global import limits. No retry on failure; previous partition, independent authorization, output, EOF and quarantine gates remain.
- Fresh isolated full local run with a real, non-symlink workspace TMPDIR: 459 tests (444 passed, 15 environment-specific skips). The first run with `/var/tmp` resolving through `/tmp` failed in this environment's destination path checks; a representative test then passed with the real workspace path before the full repeat. Python syntax, JavaScript syntax, UI access-refresh and diff checks passed. Local scored mount/native/rsync qualification is not available in this restricted environment.
- The user-approved Copilot Fusion re-review in the [same scoped review session](https://github.com/copilot/tasks/35a7459d-a0fa-4d42-8091-9007a2795f7d) returned **PASS, no blocking findings**. It confirmed cumulative reservation and rotation, retained earlier protection findings and observed the generous but finite list allowance. Its static review of exact diff and previously supplied excerpts does not establish native binary or integration qualification. A fresh-context independent local code review also passed the scoped diff and focused tests. No named underlying routed model is claimed.
- [Corrected regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51765554949/job/160030526521) completed the unit suite (459 tests, 2 skips), real CIFS and native filesystem/large logical file tests. Unchanged four-trial TSK queue timings: **42.175, 42.384, 42.879, 42.110 s**. All eight scored outputs match 67-entry manifest `f87170e0e01f0a3d6c7187019d2517f652a68f23aa6ed1c6eb4c74b755a03adf`; source SHA-256 remained `f8ab2b6864129d11cb8311c442f9723f91ec1bc65acc8e6b3565b035961f2e3e`. All three [virtual lab jobs](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51765554985) passed. However, both regression and [package build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51765554949/job/160030527129) failed at the existing `qualify_run9.py` actual mixed-native overlap gate (`Actual native jobs did not overlap`); independent reload was skipped. The new one-shot callback argument was not forwarded by the old three-argument test wrapper. Verified the old actual wrapper signature rejects the fourth argument; the corrected wrapper forwards it in a real socketpair test and a refusing reservation runs before any source read. The 25-second gate and actual native test remain unchanged.
- Exact test-only correction [`20eed52`](https://github.com/ManethonSega/Xel-USB-Importer/commit/20eed526461350152e41a5c89a4a9cf0288852d2) changes only `deployment/standalone/qualify_run9.py`, blob `2feb699f1301d700ca2ffbf34c43079813cb0196`. Runtime and previously reviewed regression tests are unchanged. Copilot Fusion returned a further **PASS** for this harness correction and confirmed its earlier static PASS still applies. [Standalone/package qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51766641157) and [virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51766641209) triggered on the exact candidate. T02 remains open pending results, including the second independent four-trial run; do not promote or erase failed results. These are software/disposable qualification only.

## T04 scoped header evidence

Work-only commit [`d42f6df`](https://github.com/ManethonSega/Xel-USB-Importer/commit/d42f6dfd76d77e0f21b806babd8f0156c3fe9c42) adds an opt-in diagnostic through `ImageReader.probe_evidence` using the existing partition map and authorized pinned read handle. At most one 2048-byte logical read per scope is made beyond the existing partition map. Validate aligned geometry, exact read length, authorization before/after, known header clues, and type reconciliation; conflicting clues or independent types cannot confer a positive decision. Header-only geometry, dirty flags and an independent type are separate from proven cleanliness/health. No mount, device path reopen, new binary, or import route is enabled. This supplemental parser is deliberately conservative, not a fully validated filesystem parser or a replacement for bounded low-level blkid acquisition. NTFS hibernation and FAT allocation table state need independent traversal; clean/health remain unknown here.

References: [Microsoft exFAT specification](https://learn.microsoft.com/en-us/windows/win32/fileio/exfat-specification), [Linux ext4 superblock layout](https://www.kernel.org/doc/html/v4.20/filesystems/ext4/globals.html), [util-linux VFAT](https://github.com/util-linux/util-linux/blob/v2.39.3/libblkid/src/superblocks/vfat.c) and [NTFS](https://github.com/util-linux/util-linux/blob/v2.39.3/libblkid/src/superblocks/ntfs.c). The seven new tests passed, including synthetic FAT16/32, exFAT, NTFS and ext geometry, locked/conflicting signatures, invalid scope, short reads, revocation and the preserved DFTT archives. Independent test-only blkid reported FAT16 for the FAT DFTT image, but its declared 12033 sectors exceed the 12032 sectors present: diagnostic returns inconclusive, not positive. NTFS DFTT type and scoped geometry agree. Both raw reference SHA-256s remained equal to their pinned values. No existing historical recovery eligibility changes. The expanded Run 22.5 focused suite ran 19 test methods, with 9 skip events for unavailable formatters/debugfs. Actual formatter cross-checks are present but were not executed here. The 31 focused T02 tests still passed. No full CI triggered for work-only development.

T04 remains open: prove independent bounded low-level type evidence on real authority-backed C and D+ volumes, actual dirty/hibernated/encrypted/ambiguous states and method-specific decisions. Do not adopt a detector dependency until approved and qualified with the offline package. T05-T16 remain open. No promotion or automatic continuation timer.

### Focused T04 authority fixture lab and decision table

Added a work-only [focused hosted probe lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51767571956) on `0794fa6` without scheduling or additional full package CI. The test-only independent blkid invocation receives a fully populated sealed snapshot of the exact 4 MiB generated partition, not a source path or sparse synthetic substitute. The independent probe test passed locally; the actual C/D+ Unix transport test was skipped because local AF_UNIX creation is denied. On the first hosted attempt, the real FAT16/32, exFAT, NTFS and ext2/3/4 formatter matrix, dirty ext4, MBR scope/overlap, DFTT references, synthetic checks and independent sealed probe passed. Both actual C/D+ peer-checked fixture transport subtests failed only at the expected-read assertion: observed `[(0, 0), (0, 512), (16384, 2048)]` instead of `[(0, 512), (16384, 2048)]`. The existing worker acquisition validation calls `read(0,0)` before granting the lease (`c_authority.py`); it did not read extra source bytes. Corrected the test expectation to explicitly require that handshake and both exact positive reads. Do not remove the validation or skip failed subtests. The lab remains test-only and does not establish a scalable whole-volume snapshot solution or real block/host access.

Added the pure proposed volume decision table in `filesystems.py` and FAT16's fixed read-only vfat profile (same as FAT32, with physical qualification still required). Independent clean state, authorization, read-only proof, read eligibility, type agreement and driver qualification are required; dirty, hibernated, unknown cleanliness or drive health alert cannot yield a positive decision. SMART unknown stays explicit rather than becoming a new automatic prohibition for ordinary USB devices; malformed health evidence remains inconclusive. The three new policy tests and all 22 importer regression tests passed locally. No new caller uses the proposed decision table for a physical mount or copy. Local 24-test focused run completed with 10 environment-specific skip events; hosted rerun required. Runtime low-level blkid acquisition for arbitrary partition sizes remains open, as do method-specific physical-read and mount qualifications.

The corrected focused probe [job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51768008962/job/160038447604) for `e099bb9` passed **24/24 tests, no skips**, including the exact real peer-checked C and D+ generated transport cases, complete bounded 4 MiB sealed test snapshot, real seven-filesystem formatter matrix and decision table. This verifies small synthetic sources and exact scopes only. It does not adopt blkid into the product or support arbitrary-size runtime volumes.

### Exploratory T05 slice mapping (independent feasibility only)

[Exact `40741c5` focused kernel test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51768292043/job/160039364662) passed the Linux `LOOP_CONFIGURE` experiment with **512 and 4096-byte logical sectors**, using newly generated regular sources mapped to loops on an ephemeral GitHub-hosted private namespace. The inner mapping used the actual retained read-only exclusive source descriptor, exact offset, size limit and validated read-only/autoclear flags. Both edges matched, out-of-range and cross-boundary reads exposed no outside bytes, write attempts were refused, the second exclusive source open failed, and map release was confirmed before source release; original hashes unchanged. The product and host deployment were not modified. This is a feasibility checkpoint, not a C/D+ mount or broker qualification. Source: [Linux loop(4)](https://man7.org/linux/man-pages/man4/loop.4.html), fixed Linux AMD64 `loop_config`/`loop_info64` ABI. Next: independently identify and mount a generated ext4 volume via the scoped mapping in a private namespace, verify actual flags, byte read, initial namespace visibility and explicit cleanup. Crash release and D+ host-visible mapping isolation remain unproved.

[Private ext4 test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51768646598/job/160040480114) for `ca84c89` passed both logical sectors with actual generated ext4 volume and independent low-level blkid on the exact mapped FD. Verified read-only mount flags, exact backing identity/root, unprivileged byte read, write denial and mount absence from initial namespace. Explicit mount release, inner autoclear, retained source exclusivity, reacquisition and backing SHA-256 all passed. This establishes kernel feasibility for a private mount in the hosted disposable VM, not production authority integration. The mapping is still visible as a device to host observers; namespace isolation alone does not qualify D+ or automounter exclusion. Crash injection with independent parent observation is next.

[Crash cleanup test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51768958849/job/160041472590) on `f200339` passed actual forced `SIGKILL` of the verified private ext4 mount child at both sector sizes. An independent parent observed the correct mapped generation and mount, did not hold an inner descriptor, reaped the child, confirmed inner autoclear and retained the original exclusive source descriptor. The source could subsequently be reacquired and its generated backing bytes remained unchanged. This tests cleanup after the isolated mount process dies, not all D+ host/authority/service failure modes. The next filesystem lab extends the same independently scoped mount test to FAT16/32, exFAT and NTFS on 512-byte logical sectors, using only new generated regular fixtures and fixed driver profiles. Do not equate any unproven driver or host isolation with acceptance.


[Filesystem matrix](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51769312179/job/160042609543) on `79f68e8`: actual FAT16, FAT32, exFAT and NTFS (ntfs3) private read-only mount tests passed at 512-byte logical sectors, and ext4 normal and SIGKILL tests passed again at 512 and 4096 bytes. Exact mapped-descriptor blkid, read-only flags, unprivileged byte read, initial namespace visibility denial, write refusal, mapping cleanup, source reacquisition and SHA-256 preservation all passed. Filesystem population was restricted to new generated disposable regular fixtures before read-only acquisition. Kernel feasibility only; no actual C/D+ grant issuance, D+ host automounter exclusion, cross-method or production acceptance.

### T08 preparatory name evidence

Three focused tests first failed because the name evidence module did not exist, then passed after adding it. Adapt the upstream UTF-8 mount option and replace dynamic kernel locale enumeration with a fixed explicit OEM code-page candidate list. Preserve actual POSIX name bytes in hex, strictly decode UTF-8, report undecodable names for review and allow reversible explicit-codec previews (including Arabic CP864 examples). No guessing, normalization or destination-name authorization. The future DirectoryReader path records this evidence and refuses to copy unreadable raw names; portable destination validation rejects surrogate code points. Actual invalid-byte temporary-file fixture passed. The 22 importer and six Run 17D focused regression tests passed. No paged inventory, database migration, actual FAT codec/mount qualification, TSK raw-name persistence or timestamp contract is established. This is preparatory work, not T08 completion.


### Exploratory T09 NUL-delimited rsync staging

[Exact focused lab `7019022`](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51770130657/job/160045245548) passed on both 512- and 4096-byte logical-sector ext4 fixtures. A fixed local rsync command ran as unprivileged UID/GID 65534 with no supplementary groups and a clean environment from the verified private read-only mount into a newly generated stage. Explicit regular-file and directory lists were NUL-delimited, without recursive parent expansion. Whole fixture: five hashes and three directories; selected: two hashes and two directories. Both manifest comparisons included empty-directory preservation, a newline-bearing name, excluded sibling and outside files, and no symlink or FIFO leakage. The complete filesystem/mapping matrix and source reacquisition and byte-preservation gates passed again. This is a fixed test command using the existing comparison dependency, not an adopted runtime binary, sandbox, operator-granted mount, scalable inventory, verified destination publication or T09 completion. Ground truth came from the fixed pre-format fixture, not from rsync progress.


### Exact corrected T02 candidate: current hosted results

Candidate `20eed526461350152e41a5c89a4a9cf0288852d2`: [regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51766641157/job/160034061045) passed 459 tests with two environment-specific skips, the real mixed native queue/overlap control, browser and independent reference checks. The unchanged repeated four-trial times were 60.204, 60.441, 59.930 and 60.487 s. Both methods' eight total output manifests match the independent 67-entry manifest SHA-256 `f87170e0e01f0a3d6c7187019d2517f652a68f23aa6ed1c6eb4c74b755a03adf`; runner-generated source stayed unchanged at `a0d2a4c28927a0450f38e79aa7c7335b088ae6121fb8eff3875a28ab95d55726`. [Build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51766641157/job/160034061377) and [three virtual jobs](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51766641209) passed. The archive transfer artifact `17841638547` digest (GitHub artifact wrapper) is `sha256:baf0c58b5f231c04bbb53fa265f702613a99d2ce2456cd73128cea8c345910e4`. Independent clean-runner offline reload [job 160042393954](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51766641157/job/160042393954) has not completed. No final T02 acceptance or promotion at this checkpoint.

### T06 exact singleton baseline and architecture decision pending

The existing `deployment/dplus/xel_dplus_host.py:add()` checks one ACTIVE record, refuses another generation before protecting it, and writes one policy/request. `DynamicMapper` has one current generation; deliberately stops and removes A before creating B. `DynamicInventory`, `DplusReviewedRegistry`, `DeploymentReview` and the release acknowledgement each also assume one attachment. A controlled test using the real host add function and the existing fake backend (no device operations) reproduced the planned feature gap: two differently identified fixtures with the same model/serial, different ports, device numbers and diskseqs had different generations; adding B with A active returned "Another D+ device generation is still active" before any protection or journal write. Direct mapper application emitted create A, start A, stop A, remove A, create B, start B. This is correct for Run 22's singleton contract, but fails the planned T06 independence requirement. No runtime change or new authority was made.

Proposed versioned per-generation journal, aliases, workers, policy and release receipts must retain existing boot/pool/app disk exclusions and initial/current read-only checks. Identity is boot ID plus kernel generation and exact device/geometry/port evidence, never serial alone. The root-owned host broker, not browser input, selects unique allowed aliases and synchronizes admission/removal. A stale event, failure or release for A must not invalidate B; an uncertain A release blocks only reuse of A's slot and source, not a separately validated B. Global Disable must first revoke every worker and preserve durable disabled intent even if any release is uncertain. Enabled restart revalidates each attachment independently; no pre-restart live grant survives. Old singleton state cannot be silently interpreted as new grants. Migration, serialized host-journal writes, duplicate-serial and swapped-slot tests, independent per-generation denial and actual two-source hosted execution are necessary before claiming T06. No broader host permission is inherent in this proposed journal/worker refactor; exact broker/mapping privileges for T07 are a separate security decision. Approval for this security-sensitive architecture, the additive reviewed manifest schema and the planned offline runtime dependencies has been requested; do not treat test-only tools as adopted or an unapproved proposal as implementation.

Combined local focused work checkout: 27 Run 22.5 test methods completed (10 environment skip events, including unavailable local formatters and AF_UNIX); 31 persistent-reader tests passed. Python compile and Git whitespace checks passed. The independent hosted formatter tests and the scoped RSYNC laboratory are separate evidence above.

### T08 preparatory timestamp evidence

Three timestamp tests began RED (new module absent) and passed GREEN after adding the pure `source_times.py` policy. A native unzoned wall timestamp stays unknown unless an explicit IANA zone is supplied; a DST fold returns both reversible UTC instants and a nonexistent wall time returns none. The ordinary Berlin winter fixture was independently checked with GNU date. Integer nanosecond readback distinguishes exact equality, a difference within an explicitly measured epoch-aligned destination time quantum, and an unexplained difference. The tolerance describes metadata only and never verifies file content. No timezone is automatically selected, no source metadata is written, and no mounted-filesystem-specific precision, durable schema or SMB timestamp qualification is implied.

### Additional independent GPT and timestamp/name qualification

The [exact focused hosted job on `4b534fe`](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51770915006/job/160047807424) passed **31/31** focused tests, no skips. New sfdisk-generated regular GPT fixture contained independent ext4 and exFAT volumes at separately determined offsets; exact scopes, independent bounded type matches and header geometry passed. A changed backup header CRC on a separate fixture was refused and the valid input SHA-256 stayed unchanged. Earlier MBR overlap, partitionless formatters, independent C/D+ fixture transports, sealed-image probes, explicit name and timezone policy tests all passed on the same hosted run. No runtime detector grant, new bundled tool or actual physical-device permission is established. The existing D+ host and hotplug regressions also passed locally, eight and 26 tests respectively, retaining the singleton baseline and safety checks.

### Additional real ext4 staged timestamp evidence

The [exact `d99d13c` focused hosted job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51771135648/job/160048513730) passed. Distinct fixed whole-second times were assigned to known generated files and directories after children were populated. Verified these values independently on the private read-only source after formatting; both whole and selected rsync stages matched every included file and directory modification timestamp exactly at 512-byte and 4096-byte logical sectors, in addition to the prior independent hash/tree and no-leakage gates. The complete mapping, filesystem and source-byte checks passed again. This proves only the actual ext4 fixture whole-second timestamp case, not raw filesystem time/precision, nanosecond fidelity, FAT/exFAT/NTFS local-time semantics, SMB or durable publication.


## T02 final acceptance and active checkpoint, 25 December 2026

**PASS (disposable software scope).** Exact candidate `20eed526461350152e41a5c89a4a9cf0288852d2` passed all six required hosted jobs (459-test hosted regression with two skips, bundled build, independent archive reload and three virtual labs). [Independent reload job 160042393954](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51766641157/job/160042393954) confirmed archive checksum, repeated actual offline native/application qualification, offline guest-shaped installation/uninstall retention, static mapped-loop lifecycle, dynamic full/selected TSK and ddrescue, all six normal packaged HTTPS browser scenarios with independent CIFS/source oracles, automatic fresh enabled restart and source release. Reload evidence artifact `17842482925`, SHA-256 of GitHub artifact wrapper `a8a7352aebf732a450d25d78771011e6f3809e3336da9e61feca06752de5234a`. All original and corrective benchmark failures remain recorded; two later independent hosted four-trial runs passed the original 120-second and 90-second headroom criteria. The constrained local full regression, both independent review PASS results and earlier harness correction remain applicable.

Created `feature/run22-5-truenas-import-active` at the exact tested candidate, not later experimental port work. No main merge, physical qualification or strict F/E/H uplift. T01/T02/T03 complete, 3/16. Work branch continues separately.

Sega approved the next exact scopes: offline-bundled blkid and rsync with version/hash/license checks; generation-bound multiple D+ records and dedicated workers without wider host privilege or production installation; additive versioned SQLite manifest schema for staged/verified/published states with backup/restore and rollback on disposable databases. The T07 mount broker's concrete additional privilege, if necessary, remains a separate decision.

### Approved T08 additive schema slice

New version 15 migration adds generation/scope-bound plan revisions and paged ordinal entries, raw/destination path separation, source name/time evidence, byte count, identity fields and explicit planned/skipped/transferring/staged/verified/publishing/published state storage. Database checks refuse duplicate paths, negative bytes, verified files without matching independent hashes and published rows without a destination identity. The two focused tests originally failed on missing schema and version mismatch, then passed. Actual v14 backup and clean-state rollback preserved user/history and invalidated old sessions/queued jobs. Five Run 21 catalog tests and six Run 5 migration/backup tests passed; the historical v13 rollback test is now pinned to its original version rather than accidentally testing only the new migration. No existing table is deleted or rewritten, and no new grant, route, runtime state transition or publication is wired. State-transition CAS, cursor API, restart revalidation and full operator workflow still need implementation and qualification.

### Approved T06 independent-generation control-plane slice

New `dplus_generations.py` has a strict v2 outer journal around the existing validated observation record, a finite broker-selected slot/alias and separate candidate worker UID/GID per slot, and a default-off generation lifecycle model with injected independent backends. It rejects duplicate physical identities/ports/slots, stale boot data, backend reuse and occupied/uncertain slots, permits two same-serial distinct-generation fixtures simultaneously, ignores stale removal, revokes all workers before waiting on any shutdown, and preserves uncertain A without canceling B. Initial missing-module RED, five focused tests GREEN; two supplemental denial tests first expected the wrong exception class and then passed on the actual `SourceDenied` contract. All 26 existing hotplug regression tests passed. This is not a real host journal, node mapping, credential/socket isolation, worker implementation, grant or multi-device kernel qualification. Candidate UIDs/GIDs, finite aliases and existing mapper capabilities must be independently tested for actual access isolation before any deployment. No broader host privilege adopted.

### Approved blkid and rsync dependency intake

[Exact signed APT intake job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51772127295/job/160051748801) PASS on the exact T02 Debian AMD64 Python base. Debian package versions util-linux `2.38.1-5+deb12u4` (blkid SHA-256 `74741a0f13530b81b21d6c834ac8d5ca3b08487aa6c943b61f5d3be47c04e436`) and rsync `3.5.0+ds1-0+deb12u1` (SHA-256 `1611710224a308eb2debca6d89c52b627fd90b5814f63b8a129fc1dba3587c41`), copyright notices, exact corresponding Debian source archive hashes and resolved libraries recorded. [Debian util-linux](https://packages.debian.org/en/bookworm/util-linux), [Debian rsync](https://packages.debian.org/en/bookworm/rsync). The approved exact-pinned candidate Docker stage verifies package versions, binary bytes, notice copies and corresponding source contents, retains all six source files in the offline image, adds the two tools to the executable manifest, and extends the common independent offline package test. A focused exact-stage Docker test is required first; no adopted runtime route, full package, source authority or release acceptance yet. This is dependency provenance, not a complete legal or vulnerability assessment.

[Exact locked stage `b5b8ad5`](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51772764139/job/160053836186) **PASS**: Docker build pinned versions/binary and all corresponding source bytes; the networkless, read-only, cap-drop-all nonroot smoke reverified the full lock and executed exact blkid on the pinned DFTT NTFS reference and selected rsync staging with independent byte hash, empty directory, no excluded sibling/link. The prior qualified active image is unchanged. The full new standalone package and method-specific integrated route still need their own gate.

### Actual T06 separate slot feasibility

[Exact hosted `5339634`](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51772947555/job/160054442080) passed two distinct generated read-only loop sources and two fixed root-owned aliases created with separate candidate groups. Distinct nonroot workers with separate UID/GID and common peer supplementary group actually held both exclusive kernel leases simultaneously; cross-slot opens and writable opens were denied. Independent observer confirmed each exclusivity, released A, reacquired A while B remained held, read B again, then released and reacquired B; both backing hashes unchanged and exact owned loops removed. Existing mapping/filesystem/staged timestamp lab also passed. This establishes DAC/lease feasibility, not actual Docker per-slot authority, host USB event dispatch, journal or browser integration.

### Approved manifest paging and phase records

Work-only scoped manifest repository provides bounded append pages and keyset cursor, owner/job/generation/scope checks plus caller live authorization, reversible hex paths and exact/normalized destination collision refusal, transaction rollback on collision, rolling manifest digest and explicit total-count/byte seal, and compare-and-set attempt transitions. Before recording verified regular files two supplied independent hashes must agree; published regular files must retain the exact verified stage identity (same-filesystem no-replace design). Two tests first failed for the missing repository, then passed; a supplemental mismatched output identity control initially failed and then passed after adding both repository and schema checks. The two v15 migration/rollback tests passed with the extended pre-qualification schema. No copy/read authority, worker, actual no-replace publication or resume is asserted. Unselected sibling collision policy, independent enumeration totals, filesystem-specific metadata, live revocation and end-to-end staging still need integration evidence.

### Approved T06 durable journal primitive

Private versioned journal store now serializes updates with a private file lock, bounds reads/writes, rejects duplicate JSON keys, validates the complete current-boot journal, and writes via exclusive temporary file, fsync, atomic replace and directory fsync. Separate reservations persist after restart, removal retains the slot, and only the exact current-boot generation acknowledgement removes that record; other slots remain present. Invalid permissions, duplicate sources and mismatched receipts are refused. Two focused tests originally failed for the missing journal, then passed; supplementary boolean-slot test exposed an inconsistent exception, corrected to fail closed. No actual host USB rule or manager acknowledgement authentication is connected: the trusted future broker must independently prove release, not feed a browser claim to this method.

### T06 exact partition round-trip and scoped event model

Tests using partition-bearing journal entries exposed a direct serialization mismatch (tuple device numbers in the request row, strict parser expects JSON arrays). Corrected the row, preserving JSON generation digest compatibility. Known exact disk or listed partition events now revoke and release only the matching slot; malformed/unknown batches invalidate all, all affected readers revoke before sequential release, and old retired generations cannot be readmitted by this model. Eight focused local tests and all 26 original D+ hotplug tests passed. Actual authenticated event dispatch, new-attachment classification, worker/host journal integration and mapping-specific kernel events remain open. No privilege changed.

### T10 and T11 verified publication and interrupted acknowledgement cores

Work commit `ab16cfa` adds a file publication core for trusted already-reviewed callers. It requires a sealed exact staged attempt, read-only distinct regular source descriptor, private same-mount stage, matching independent bounded SHA-256/size/identity checks, fresh directory identities, durable publishing intent, no-replace rename, sync and final readback before recording published. Nine focused local tests: missing-module RED, then GREEN, including same-size corruption, preexisting output, destination replacement, revocation, replaced stage inode, source mutation, nonprivate stage and interruption after rename. The latter preserves exact output and publishing state without reporting success.

Work commit `0b96a47` supplies fresh-review acknowledgement recovery without rename or deletion: exact same staged inode now at destination, absent retained stage, matching re-read source/output hashes and fresh parent/authorization checks. Six local tests passed after initial missing-function RED. Changed source, changed output, matching content on different inode, extra stage or revocation all retain uncertain state. Neither core grants source access or reserves a destination; both require caller serialization, trusted descriptor providers and exclusive stage writers. Real copy jobs, SMB durability/fault tests, integrated resume/cleanup, directory publication and comprehensive release remain open. No new active promotion or deployment.

### Combined focused regression

The first local combined 60-test collection failed one historical pristine-intake assertion because approved pinned tools now change the candidate image; no new runtime route or promotion occurred. Preserve that failure. Restored a typed boolean candidate runtime-change flag, added explicit false route/promotion flags, and updated the test to verify the approved exact tool lock and six corresponding source archive digest entries separately. Repeated local 60-test collection passed (49 executed, 11 environment-dependent skips). Extended the work-only focused workflow path filters to cover later Run 22.5 modules/tests. [Exact hosted combined regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51774624334/job/160059814126) on work revision `01abc73`: **60/60 passed, no skips**. Includes all later generation, journal, manifest, publication/recovery, upstream provenance, actual formatted partition and peer-checked fixture transport tests. Work-only evidence, not full runtime or independent checkpoint review.
