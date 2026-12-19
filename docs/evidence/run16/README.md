# Run 16 evidence (0.16.0 development candidate)

Local run on 19 December 2026. No physical disks, host configuration, or real user files accessed.

* [Full local Python regression](regression-local.txt), 192 run, 190 passed, 2 environment skips (IPC tests); exit 0. No claim that skipped socket tests passed locally.
* [Red before wiring executable identity guard](tool-identity-red.txt): four expected regression failures. The same changed tests pass after wiring. All 11 Run 16 tests passed, including parser pre-launch refusal and FTS5 probe.
* [Independent DFTT recovery result](dftt-recovery.json): 11 exact, 3 incorrect (known fragmented FAT). Input images unchanged. Upstream [case #6](https://dftt.sourceforge.net/test6/index.html) and [case #7](https://dftt.sourceforge.net/test7/index.html), exact archives included with attribution, checksums and GPL notices in [tests/data/dftt](../../../tests/data/dftt/README.md). Local actual TSK 4.12.1 from Debian 4.12.1+dfsg-3, extracted unprivileged from SHA-256 verified official Debian packages, not system-installed. InRelease verified with GPG and system Debian archive keyring; package index SHA-256 matched signed index. Sleuthkit binary package SHA256 `47df7313141f5dd244ed8777cbf9985925c6b161e38293868deb60ca0f324423`; libtsk package SHA256 `b3a5446755ba62f6a54b67946c8653b0ddde070bc53608df8c0b974b26de3be9`. Local wrapper sets library path only for extracted verified packages; production bundled CI uses normal actual package binaries and required manifest. Local environment not same Debian base as package. Data hashes are independently authored expected file MD5/length and pinned raw image plus ZIP SHA-256. No claims of arbitrary recovery or complete FAT reconstruction.
* Source-only packaging orchestration tests pass (fake Docker contract, not actual Docker). New DFTT corpus test now invoked on CI regression and the exact offline runtime build/reload. Build output includes corpus hashes. Docker unavailable locally. Fresh remote CI results needed; see workflow on the code commit. Physical hardware qualification 0/12 per method. 0.15.0 gallery retained as historical, no new browser execution claimed locally.

Commands: `python -m unittest discover -s tests -v`; `PYTHONPATH=. python deployment/standalone/qualify_dftt.py tests/data/dftt` (requires native fls/icat); `python -m compileall -q xel_importer deployment tests`; `node --check xel_importer/static/app.js`; `sh -n deployment/standalone/*.sh` (each script); `python -m pip check`. Test environment and run counts do not constitute release qualification.


## Exact GitHub CI confirmation (subsequent verification)

Verified by fetching job metadata and actual job logs from [Run 50516882354](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50516882354) on exact source [76c0cde8cb94766a45dd9698fc33a3dcb2c2bd48](https://github.com/ManethonSega/Xel-USB-Importer/commit/76c0cde8cb94766a45dd9698fc33a3dcb2c2bd48). All three jobs completed successfully.

| Job | Verified result |
| --- | --- |
| [Python and browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50516882354/job/155873269435) | 192 tests ran, OK, no skips; independent DFTT and disposable filesystem/CIFS/loop labs; browser log lists 94 screenshots, 47 desktop and 47 mobile |
| [Build and test bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50516882354/job/155873269284) | Compose configuration, build, real native tools and DFTT, restricted loop mapping; 11 targeted Run 16 tests, 1 intentional source-only compose test skipped inside image |
| [Independent archive load and offline retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50516882354/job/155874816434) | Independent checksum/load, same DFTT baseline and target tests, guest-shaped offline installation/stop-retention and D+ static disposable lab; targeted tests same intentional source-only skip |

All three logs show 11 exact and 3 different DFTT file cases, both images unchanged. No physical target acceptance or actual arbitrary USB path proof.

Artifact metadata retrieved (not downloaded/locally rehashed or visually inspected):

| Artifact on exact run | Artifact ID | GitHub reported ZIP SHA-256 |
| --- | ---: | --- |
| Regression evidence with screenshots | 17321139392 | 99d1977e1f598651d82149239d02daa46db11776f883ed2f0990b6c0962624ca |
| Build evidence | 17321675866 | e13b3f0a0a3fe4f7505445f1dc345ae3e1c1521fa69545f387a0dd3d686f4ec3 |
| Reload evidence | 17321004719 | 30f12d9e1077834fb78535c1fa8a52cdc1ce828d7bb1a31398a74898854aab15 |
| Unqualified development bundle | 17321760339 | cb58430ddb6be5e08bf1148b5e688511d0804cd2c4ccf20d7da4fbfca6f6517b |

Browse/download from [workflow artifacts](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50516882354) before retention expiry. Logs count 94 screenshot entries, not a local validated gallery. Compare with historical 106-capture gallery in Run 17; avoid coverage claims until inspected. No new runtime change in this roadmap-only follow-up. Strict 4 S / 40 P / 0 M, H 0/12 each method. [Revised active roadmap](../../REMAINING_RUNS.md).
