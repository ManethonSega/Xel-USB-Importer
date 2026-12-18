# Run 8: final development candidate evidence (0.8.0)

[Run 8](../../RUN_8.md) | [Architecture](../../RUN_8_ARCHITECTURE.md) | [Screenshots](../../screenshots/run8/README.md) | [Run 9](../../RUN_9.md)

**Tested source:** `e9c666aa8483f14f539411f6b944a5f6e0adac3a`, tree `7c77216c8dbdaf61bfe660c03320395b9ac08203`. [GitHub Actions final run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50386846196) completed successfully in all three jobs. Local full suite also passed 105 tests.

| Gate | Actual result | Evidence |
| --- | --- | --- |
| Python | 105 tests passed, including 11 additional Run 8 tests | [Regression output](regression.txt) |
| UI | Desktop/mobile Chromium, actual native saved-image allocated/deleted views and recovery, queued verify, large 4Kn preview; 53 actual captures, no external requests | [Browser output](browser.txt), [gallery](../../screenshots/run8/README.md) |
| Read-only source worker | Disposable kernel RO loop, denied operations and supervised child reaped, unchanged backing SHA | [Block lab](block-lab.txt) |
| Native imaging | Actual managed GNU ddrescue healthy disposable demo, stopped/checkpointed/resumed acquisition, exact bytes and coverage | [Corpus](native-filesystems.txt) |
| Native saved images | Actual detached multi-volume GPT extraction, non-digest-known FAT16 deleted metadata and bytes, sealed image unchanged, FAT16/FAT32/ext4/NTFS/populated exFAT | [Corpus](native-filesystems.txt), [exFAT lab](exfat-lab.txt) |
| Isolated CIFS | Actual registered image extraction with verified bytes, server-side content, read-only share denial and queued verification revoke | [CIFS lab](cifs-lab.txt) |
| Standalone runtime | Real dependency/native engines, 4Kn large-image index/geometry/checksum, blocked filesystem parser, backup/restore and fail-closed method migration, offline HTTPS | [Build checks](build-checks.txt) |
| Independent reload | Exact artifact loaded on clean runner, offline native/app gates repeated | [Reload checks](reload-checks.txt) |

## Exact package and artifacts

All four artifact ZIP SHA-256 values were independently checked against GitHub artifact metadata; binary archive size and raw archive hash were independently checked against the manifest. Compact build/reload extracts preserve meaningful results and omit terminal progress sequences. Original workflow artifacts contain full logs, retained by GitHub temporarily.

| Artifact / ID | ZIP SHA-256 |
| --- | --- |
| Regression / 17267010813 | `e4a84c117e26ede816bb2b661bb0aef87b53f82fde6096770df4e5b47de50bf1` |
| Build evidence / 17264559842 | `2b9e45b52167f50cf0cfeae8fa3143f0865600ded312f447d633335229d0d329` |
| Offline development bundle / 17264749448 | `ff9b9af74bd592500ba7e26616ceffbde220e11a91aff5d44447eb3677ee4a42` |
| Independent reload / 17266529855 | `0d1ee874b45ac7cbdf28e26521a156f4d76298d081945242008b85f98e0a2500` |

Raw `xel-dev-linux-amd64.tar`: 242627584 bytes, SHA-256 `e564ec7aa4203b2faa62800e33e179463b6c3a6e53cc1c7c786297214b806a03`. Image ID `sha256:728eb2d79d2ef6d97a8e74a67b0473957cff86fdc3c98a1f72b0f51ab600c912`. [Exact manifest](bundle-manifest.json). 137 OS and 14 Python dependency packages in license inventory, all OS copyright files available; not legal certification. Aggregate cgroup demonstration at 2 CPU / 4 GiB: three workers observed 2.03 CPU equivalents and 110579712 additional charged bytes on build, 1.98 CPU equivalents and 110350336 bytes on reload. These are isolated stress measurements, not mixed native jobs or server throughput.

## Correction history

[Initial CI 50384417171](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50384417171) exposed a shadowed recovery output folder variable in the offline package. [50384944405](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50384944405) passed native and package tests but exposed stale recovery mode. [50386213264](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50386213264) passed native and package checks but failed a Playwright assertion that misclassified an explicitly disabled option; the snapshot also exposed retained schedule and folder. Corrected both and reran all three jobs in the final CI above. Evidence in this folder only uses the final tested revision.

## Limits

No physical originals, actual Lenovo, TrueNAS, RAIDZ2, actual controller/hotplug or target quota/ACL were tested. Native CLI is restricted to fixed demo media. Actual arbitrary *bounded authorized saved images* use an immutable sealed snapshot; native recovery above 128 MiB remains disabled (large files can be indexed, hashed and show geometry). Actual generic PhotoRec and direct physical scans remain closed. Conservative FAT16 deleted recovery does not prove all historic names/metadata or undeleted bytes. No ZFS snapshot/hold, independent scrub or cache bypass claim. F14 moves missing to partial, F17 partial to software implemented; 16 S, 25 P, 3 M, 28 gaps open. No target C/D+ release.
