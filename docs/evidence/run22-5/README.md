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