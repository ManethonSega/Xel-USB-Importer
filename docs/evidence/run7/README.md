# Run 7: final development candidate evidence (0.7.0)

[Run 7](../../RUN_7.md) | [Architecture](../../RUN_7_ARCHITECTURE.md) | [Screenshots](../../screenshots/run7/README.md) | [Run 8 handoff](../../RUN_8.md)

**Tested source:** `7b6f733aee3d321fc125d1c8d1962f6b195f8a02`, tree `7515cf10ad2c766a0d10a11e3e5792d338b57a81`. [GitHub Actions final run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50378737895) completed successfully in all three jobs: Python and browser regression, build and test bundled runtime, independent archive load and offline retest. Earlier incremental CI [50377150768](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50377150768) and [50378245711](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50378245711) tested intermediate revisions; the evidence here is final-revision only.

| Gate | Actual result | Evidence |
| --- | --- | --- |
| Python | 94 tests passed, including nine more than Run 6 | [Regression output](regression.txt) |
| UI | Desktop/mobile Chromium, native FAT16 import and independent admin review; 41 actual captures | [Browser output](browser.txt), [gallery](../../screenshots/run7/README.md) |
| Source worker | Actual disposable read-only Linux loop, independent denials, destination revocation, child reaped, unchanged backing SHA | [Block lab](block-lab.txt) |
| Real filesystem corpus | Allocated bytes on FAT16, FAT32, ext4, NTFS and populated exFAT; multi-volume GPT; isolated parser denied opening other file and writing sealed source | [Corpus](native-filesystems.txt), [exFAT lab](exfat-lab.txt) |
| Isolated SMB | Real loopback Samba/CIFS copy verified by separate server-side byte read; read-only share denied writes; application grant revoked | [CIFS lab](cifs-lab.txt) |
| Bundled runtime | Actual dependency build, native fixture import, cgroup example, queue, offline HTTPS, backup/restore, fail-closed method migration, real ddrescue fixture, empty exFAT within portable container test | [Build checks](build-checks.txt) |
| Independent reload | Exact archive loaded and dependency checks and functional gates repeated without external runtime downloads | [Reload checks](reload-checks.txt) |

## Exact package and artifacts

All four artifact ZIP SHA-256 values were independently checked against the GitHub artifact metadata; binary archive size and raw archive hash were independently checked against the bundled manifest. The compact checked-in build/reload extracts preserve meaningful results and remove terminal progress/control sequences; original workflow artifacts contain complete logs. Artifacts expire according to GitHub retention; evidence/gallery remain in Git.

| Artifact / ID | ZIP SHA-256 |
| --- | --- |
| Regression / 17261853677 | `d82c836b9042106d1ebecf4417a115ea8f0dc8d41a6dc793117df6943bf02e4e` |
| Build evidence / 17263172156 | `5b8fbfbe04ff2a0e8dbc23e670dcee2beca702a3e649d8e1f07e161c7619f821` |
| Offline development bundle / 17262924608 | `427a1ec356e62bd1a38bb49c0400ba94387faa3a6940b41e0be21275997db1f9` |
| Independent reload / 17262837678 | `65013540d29f2cae15a6e04f5c9f17e69e2e22b252b697e5f32ab6006b622836` |

Raw `xel-dev-linux-amd64.tar`: 241750016 bytes, SHA-256 `72344d54d9bc33b443977fe278877df1e5b0979274dc5e938e8b8393a347d548`. Image ID `sha256:9030d7637d63644e963f56f64b17f192ed4069444d8c4341d7d9a1165272260b`. [Exact build manifest](bundle-manifest.json). 137 OS and 14 Python packages in license inventory; all OS copyright files available, not legal certification.

The tests cover disposable media files/loop devices on Linux and isolated Samba, not actual Lenovo/TrueNAS USB, RAIDZ2, quota, guest controller/IOMMU, D+ or arbitrary images. Cache read-back is not an independent disk check. No hardware qualification, no live acquisition or installer release. The app's native demo accepts only the built-in generated FAT image; other corpus tests directly exercise its reader and import engine. Prior imaging/recovery package smokes are fixtures, not a fully integrated recovery engine. All original 29 gaps remain open, one moves from missing to partial.
