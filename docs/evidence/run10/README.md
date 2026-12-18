# Run 10 qualification evidence (0.10.0)

**Development-only. All three CI jobs passed; no physical USB/TrueNAS qualification.** Tested source [23e56a403bf0f242b19cd4979779401cb223edf8](https://github.com/ManethonSega/Xel-USB-Importer/commit/23e56a403bf0f242b19cd4979779401cb223edf8), [workflow 50409630264](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50409630264). The later evidence publication commit changes documentation and captured evidence, not the tested runtime.

| Job | Result | Exact evidence |
| --- | --- | --- |
| [Python and browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50409630264/job/155532487658) | Pass, 120 tests, 92 actual browser captures (46 desktop, 46 mobile) | [regression](regression.txt), [browser](browser.txt), [gallery](../../screenshots/run10/README.md), [disposable block](block-lab.txt), [native filesystems](native-filesystems.txt), [CIFS](cifs-lab.txt), [exFAT](exfat-lab.txt), [mixed native](mixed-native.txt) |
| [Build and test bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50409630264/job/155532488172) | Pass, pinned base and local native engines, offline checks | [build check extract](build-checks.txt), [manifest](bundle-manifest.json), [CycloneDX SBOM](sbom.cdx.json) |
| [Independent archive load and offline retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50409630264/job/155534187424) | Pass, clean archive reload, actual Compose install, HTTPS/login, resource and binary digest read-back, restart, down with state retention | [reload check extract](reload-checks.txt), [guest install log](guest-install.txt) |

The initial implementation [CI 50409089783](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50409089783) passed unit and OCI build checks but failed actual browser navigation: duplicate JavaScript function name replaced the pre-existing setup renderer, preventing destinations from initializing. Corrected source above separates the two renderer functions; the same UI test plus two added setup captures now passes on desktop and mobile. The correction also rejects public/wildcard publication and missing trusted range digests. Both failed and successful results are retained on GitHub Actions. No screenshots from the failed run are presented as final.

## Exact artifact and independent byte checks

[Development bundle (ZIP artifact 17277525200)](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50409630264/artifacts/17277525200) contains the raw Linux amd64 OCI save archive and all manifest/checksum/inventory/config companions. GitHub artifacts are time-limited (bundle 7 days, evidence 14 days from run). Rebuild and requalify an exact source if expired; never substitute an unverified archive. The actual archive, whole ZIP, inventory and all three config companion SHA-256 values were independently checked against the GitHub artifact digest and build manifest before publishing evidence.

- Raw archive: **241,939,456 bytes**, SHA-256 `6e8d15f15b933bcf19f1004ec75564d4cf77f0ea66db2788c3c6825e3dbd2d61`.
- Image ID: `sha256:cb5bdb0f6a031f1c081d282aec519079c3403a2916c1551c313154aecaa1d71c`.
- 137 installed OS packages, 14 Python packages and the native reader in the CycloneDX component list (152 entries). OS copyright files available; no assurance of signed supply chain, vulnerability clearance or license compliance.
- [Full manifest](bundle-manifest.json) contains all companion hashes and base image digest; [screenshot manifest](../../screenshots/run10/MANIFEST.md) contains exact capture SHA-256 and dimensions.
- [Version-specific guide](../../INSTALL_0_10.md) includes a subsequent documentation-only clarification that SMB mount credentials are not included in the private control-plane DB backup, which does include local account hashes.

## What this proves and what it does not

The actual offline runtime and guest configuration were installed in a fresh container environment on the clean runner, with network mode none, no physical USB or mounted real NAS archive, verified local TLS, an initialized account, actual kernel ceilings and native fingerprints, two starts and retained state after removal. Separate CIFS and block labs exercised real loopback SMB and disposable Linux loop protection; they are not the Lenovo or TrueNAS VM/controller.

Archive portability tests perform read-only full registered image and canonical map digest checks including trusted chunk hashes, copy validation, missing/mutated files, symlinks, stopped restore and root review, and retention. They are not a complete archive backup, returned authorization, ZFS scrub, automatic path rebinding or migration of a working physical source. The tests do not establish physical source ownership, automount interception, live ddrescue admission, arbitrary carving, or D+ helper qualification.

See [Run 10 audit](../../RUN_10.md) for all 44 counts and [Run 11](../../RUN_11.md) for the developer remediation gate. **16 S / 25 P / 3 M**, 28 gaps open. No original-media testing.
