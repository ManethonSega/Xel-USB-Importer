# Run 9: final development candidate evidence (0.9.0)

[Run 9](../../RUN_9.md) | [Architecture](../../RUN_9_ARCHITECTURE.md) | [Screenshots](../../screenshots/run9/README.md) | [Run 10](../../RUN_10.md)

**Tested source:** `9e7622ad5fa54d8bdb2331911e78ad090b53e64e`, tree `5ce593da78ff48c872386b8e95cfdb02768d13c9`. [GitHub Actions final run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50394760163) passed all three jobs. Local full suite also passed 112 tests.

| Gate | Actual result | Evidence |
| --- | --- | --- |
| Python | 112 tests passed, including 7 added Run 9 tests | [Regression output](regression.txt) |
| UI | Desktop/mobile Chromium, actual native large-image tree and extraction, resource settings, existing views and blocked physical modes; 57 captures, 36 desktop and 21 mobile | [Browser output](browser.txt), [gallery](../../screenshots/run9/README.md) |
| Read-only worker | Actual disposable kernel RO loop and peer-checked child supervision; unchanged backing bytes, no actual USB | [Block lab](block-lab.txt) |
| Native imaging and parsing | Managed demo ddrescue map stop/resume and exact bytes; real multi-volume and multiformat native corpus plus existing deleted FAT and isolated exFAT | [Corpus](native-filesystems.txt), [exFAT lab](exfat-lab.txt) |
| Large image and mixed native queue | 134221824 byte FAT image verified via chunk-stream channel; deleted metadata and bytes, altered chunk denied, actual concurrent imaging and extraction, queued third, independent revoke and retained partial output | [Native lab](mixed-native.txt), [Build checks](build-checks.txt) |
| Isolated CIFS | Actual server-side verified copy/extraction, read-only share and grant denial, queued revoke | [CIFS lab](cifs-lab.txt) |
| Standalone runtime | Real dependency/native engines, container resource tests, offline HTTPS, backup/restore and blocked physical method configs | [Build checks](build-checks.txt) |
| Independent reload | Exact artifact loaded on clean runner, offline native/app gates repeated | [Reload checks](reload-checks.txt) |

## Exact package and artifacts

All four artifact ZIP SHA-256 values were independently verified against GitHub metadata. Raw OCI TAR, inventory and all three configuration companion hashes were independently compared with the manifest. [Exact manifest](bundle-manifest.json). Original workflow artifacts available for the time-limited GitHub retention period. Compact build/reload extracts preserve meaningful results and omit terminal progress sequences.

| Artifact / ID | ZIP SHA-256 |
| --- | --- |
| regression-evidence / 17269933938 | `3b9b0c49809ccb5b510e03d9fbe3aba727288356d629e887abfd5fc0d6af9ed4` |
| reload-evidence / 17269448468 | `dfbfa76e856092ebe7853a792ce9e1c9d6cfb490313b5439b476e2fbb0e7240b` |
| build-evidence / 17268908394 | `39edb18992034d3af986c0b9b3dc0af3ca3e0851d41f13db861d1fd32ed66023` |
| unqualified-development-bundle / 17268553936 | `91951820f2ee430d4d48857414f3e3884f1e44b10ea41b97dbfda5a75d6c0331` |

Raw archive: **242667520 bytes**, SHA-256 `b23eaad01c96e90f9f0a38f962d6868cdccb00da89d81901cc4058bb50e12158`. 137 OS and 14 Python dependency packages in license inventory; all OS copyright files available, not legal certification or a finished TrueNAS installer.

## Actual resource measurements

| Workload | Build | Clean reload |
| --- | --- | --- |
| Cgroup ceilings | 2 CPU / 4 GiB | 2 CPU / 4 GiB |
| Aggregate stress CPU equivalents (three workers) | 1.98 | 2.02 |
| Additional charged bytes in stress test | 110608384 | 110862336 |
| Mixed native queue (synchronized overlap/revoke), elapsed seconds | 3.026 | 2.980 |
| Mixed native queue aggregate CPU equivalents | 1.092 | 1.084 |
| Mixed native queue sampled memory bytes | 59813888 | 59973632 |
| Alternate standalone runtime | 1 CPU / 2 GiB observed | 1 CPU / 2 GiB observed |

Active native broker-child sampled in both mixed runs: one process, rchar 39756, wchar 16, read_bytes and write_bytes both 0, not physical USB read/write. Synchronization enables reproducible overlap, not a rate benchmark. Sampled memory is not peak. Uncapped source-checkout runner measurements separately retained in mixed-native.txt. No claims of native I/O pacing, device throughput, sustained load or target performance.

## Correction history

[Initial Run 9 CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50394274710) passed all three jobs. Review identified inaccurate sealed-image and saved-fixture labels on the verified large-image path. Corrected wording and added actual native and browser provenance assertions; final exact revision repeated all three jobs as above. Local regression had earlier caught queue-reason ordering; corrected before first CI. Screenshots and evidence in this folder exclusively correspond to final tested revision.

## Limits

No physical originals, actual Lenovo, TrueNAS, RAIDZ2, controller/hotplug or target quota/ACL were tested. C metadata-only and D+ unavailable; raw prototype is not a separately privileged host service or proof of all-holder release. Actual large saved-image reader checks a catalog pinned manifest, not an immutable ZFS snapshot. 4 TiB design maximum, actual 128 MiB + 4 KiB test; no multi-TB qualification. General signature carving and physical scans remain closed. 16 S, 25 P, 3 M, 28 gaps open. No target C/D+ release.
