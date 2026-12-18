# Run 3 checkpoint: whole-disk images and recovery

**Version:** 0.3.0. **Parent:** `d652890d02cefae19dd6c0271cf0960b4ca2de37` (Run 2). The repo's complete original functional specification remains unchanged. This checkpoint includes runtime code, tests, and an updated plan for the owner's standalone-package requirement.

## Delivered

- Whole-disk fixture acquisition independent of the earlier logical file-tree fixtures. The deterministic ~4 MiB test disk includes an MBR, actual FAT16 boot and allocation structures, nested and empty directories, a deleted root entry with retained bytes, free-space signature samples and nonpartition trailing bytes. This is not a general FAT16 reader or a physical-media test.
- Authenticated acquisition preview including logical capacity, free-space floor, sector geometry, unique image/map identities and source identity. The same SQLite transaction and worker used by file imports prevent simultaneous ownership of the same device, reserve capacity and reject overlapping output folders.
- Private regular image and map files in a new job-owned directory. Durable range map records readable, untried and failed ranges separately, limits retry passes to two, records range checksums, and supports a deliberate stop and identity-checked resume. An initially failed chunk can include readable sectors until an explicitly selected retry subdivides it. Interrupted outputs are retained; mismatched maps or previously verified bytes are refused, not repaired or overwritten.
- Saved SHA-256 separate from coverage. A complete image has full coverage and a matching fixture digest; a partial image's digest is not a claim of full recovery. Completed image and map permissions are set to read-only; these are not immutable storage holds. Optional explicitly approved second source comparison is limited to known healthy fixtures. No automatic extra source pass.
- Searchable image library with tags, name, device/medium, date, location, status, checksum, coverage and linked recovery runs. Existing authorized sector-aligned raw regular files can be indexed read-only; their acquisition coverage is unknown. A bounded primary MBR listing is available for existing images. Unknown image formats and filesystems remain visibly unsupported. No actual old media or personal files have been inspected.
- Saved-image browse, subtree/file selection, extraction preserving the known fixture tree, and two independent recovery modes: deleted directory entries and selected PDF/PNG signatures (free-space or whole fixture). Lost names are clearly flagged; recovered files may not be valid complete documents. Output directories are separate from the image and exclusive; the source image is opened read-only and its digest checked before and after the extraction.
- Image-first recovery chain links acquisition and recovery jobs. A partial map, missing space or other failed gate stops for review. Only fully covered known images may enter the fixture recovery worker. Direct physical scans of healthy drives and recovery from incomplete real images remain disabled.
- Image, library and recovery web panels with stop/resume, verify and optional compare, coverage and linked reports. Signed-in sessions and CSRF checks apply. The SQLite schema migrates to version 4 without deleting old Run 1/2 records.
- Native CLI command contracts for GNU ddrescue, TSK and PhotoRec, independent GNU map parser and a disposable qualification script. No shell expansion, user-supplied command options, repair commands or raw target devices. Actual binaries and production worker binding are still unqualified, so the HTTP application cannot invoke these commands on real media.

## Requirement results

| ID | Software evidence | Remaining qualification |
| --- | --- | --- |
| F14 | Exact whole fixture bytes, MBR, trailing space, geometry, per-job map and resume | Actual GNU ddrescue worker, read-only raw adapter and physical source |
| F15 | Injected EIO, first pass before split retries, bounded retry, disconnect and deliberate stop | Actual ddrescue bad-sector behavior, signals, disconnect and physical recovery |
| F16 | Independent saved digest vs coverage, explicit source compare, tampered image and map detected | Actual SMB/ZFS durability, immutable dataset/snapshot or hold, production verification |
| F17 | Index, search, tags, status, linked tasks, unauthorized file and symlink rejection | Large real library, general partitions and background indexing |
| F18 | Selected subtree and empty directory extraction from detached fixture; saved digest unchanged | Actual TSK execution, real partition/filesystem support, general metadata/path handling |
| F19 | Image-first chain; source release before recovery | Direct healthy media scan requires explicit warning, read-only hardware proof and production worker |
| F20 | Deleted entry recovered from fixture with surviving name fragment and timestamp | Actual TSK deleted-file inspection/extraction, fragmented or damaged metadata |
| F21 | Selected signature types and free-space scope, known PNG recovered with generated name | Actual PhotoRec package and invocation, recovery correctness on real diverse images |
| F40 | Complete acquisition chains to linked recovery; partial coverage and injected space shortage pause | Real engines, partial-image review policy and integrated scheduler |

No F-item is declared hardware passed. Native tool-dependent functions remain blocked despite passing fixture or CLI-contract tests. See [the full register](REQUIREMENTS.md#run-3).

## Test evidence

Run from the root with the locked development dependencies.

```sh
python -m unittest discover -s tests -v
python -m compileall -q xel_importer deployment tests
node --check xel_importer/static/app.js
PYTHONPATH=. python tests/browser_smoke.py --https-only
PYTHONPATH=. python tests/browser_smoke.py
PYTHONPATH=. python deployment/standalone/qualify.py
sh -n deployment/standalone/build_bundle.sh
```

| Check | Result |
| --- | --- |
| Unit, API and regression suite | **52 passed**. Includes 35 Run 2 regression tests; whole-image acquisition, bad-sector simulation, retry and stop, disconnect and restart, mismatched maps/image mutations, source revocation, capacity and output/source conflicts, detached extraction and recovery, existing image registry, chain storage pause, authenticated API and external command-contract tests. |
| Python compile and JavaScript syntax | **Passed**. |
| Local trusted HTTPS and Secure session cookie | **Passed**. |
| Desktop/mobile browser smoke | **Blocked**: Chromium launcher cannot find the browser executable. New UI flow is included in the test. |
| Native tool qualification | **Blocked**: none of ddrescue, mmls, fls, icat, testdisk or photorec executables present. Probe ran and exited 2 with explicit results. Command tests use mocked binary lookup, not mock claims of successful tool execution. |
| Standalone build script syntax | **Passed**; actual OCI build/export blocked: Docker and Podman not available. |
| TrueNAS, USB, SMB and real filesystem recovery | **Not tested**: no qualified target or device. |

Native command references: [GNU ddrescue manual](https://www.gnu.org/software/ddrescue/manual/ddrescue_manual.html), [TSK mmls](https://sleuthkit.org/sleuthkit/man/mmls.html), [TSK fls](https://sleuthkit.org/sleuthkit/man/fls.html), [CGSecurity scripted PhotoRec](https://www.cgsecurity.org/wiki/Scripted_run). Reference documentation and command construction are not tool qualification.

## Standalone delivery requirement

The owner requires a self-contained offline application, not instructions to install a series of independent tools. [Standalone build recipe](../deployment/standalone/README.md) adds an OCI build and a fail-closed export script, including Python, application/UI, all six native executables and their shared libraries. A build may fetch dependencies in the developer environment only. The final package must start and work offline, and for C include its guest runtime; for D+ use supported TrueNAS packaging. Run 5 must pin and build the actual artifact, record versions/licenses, run the bundled binaries without network and test installation and migration. No actual image archive or native executables were generated in Run 3.

## Limitations and next work

The current operations are not a production forensic system. Acquisition and recovery execute only against deterministic fixtures; arbitrary registered raw files can be hashed and have their primary MBR inspected but cannot be extracted. The small known-image reader loads the fixture in memory; registration hashing is synchronous and not qualified for multi-TB images. The worker is serial and lacks final job controls/resources and recovery restart behavior, which Run 4 owns. Partial images cannot be recovered in this checkpoint; they must first be reviewed/resumed, and a crash between map update and SQLite commit can fail closed and require review. Local file permissions are not ZFS immutability. No actual hardware, genuine bad sectors, large file systems, SMB semantics or concurrent jobs have been qualified. Native production workers and raw protection remain open requirements. Do not use any actual originals yet.

Run 4 can continue the queue, concurrency, resource and report interfaces against the fixtures. Before claiming a complete product, integrate and qualify the bundled native tools with the qualified hardware adapter and authorized saved-image isolation, and retest every blocked requirement. The user does not need to install or test anything before the final candidate.
