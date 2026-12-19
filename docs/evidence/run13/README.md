# Run 13 verification, version 0.13.0

[Exact tested source `e6980a60`](https://github.com/ManethonSega/Xel-USB-Importer/commit/e6980a60c083d946ee81cee4e486868b322f72bf) · [GitHub Actions 50504289236](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50504289236) · [All 44 requirements](../../RUN_13_AUDIT.md)

All three jobs passed on the exact candidate:

- [Python and browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50504289236/job/155834220499)
- [Build and test bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50504289236/job/155834220758)
- [Independent archive load and offline retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50504289236/job/155835633942)

## D+ isolated source authority

[Build OCI lab](dplus-build-lab.txt) and [independent reload OCI lab](dplus-reload-lab.txt) use a runner-created disposable loop device. A separate non-root, capability-free helper receives only the exact static read-only block mapping. A writable open failed. A distinct Unix peer obtained known bytes through the supervised exclusive read path; idle revoke released the device, forced helper container teardown released its FD, a stale ticket failed after restart and injected monitor loss retired the epoch. The backing-file hash was unchanged. USB ancestry, monitor input, connection tickets and destination receipts were lab-generated, not real TrueNAS hardware or ACL authority. This is a static-only test: no arbitrary USB hotplug, actual pre-mount protection or target exclusion is qualified.

## Software regression and browser

[157 regression tests](regression.txt) ran successfully with no skips on CI. The earlier local executor ran 157 tests with two Unix-socket tests skipped due to its socket restriction; the CI environment and both package tests exercised real Unix IPC successfully. [Existing C kernel/broker checks](block-lab.txt) used a real disposable loop, one-way kernel read-only protection, exclusive bounded reads, unprivileged worker and actual peer-credential broker. [Native filesystem](native-filesystems.txt), [exFAT](exfat-lab.txt), [mixed native queue](mixed-native.txt), [isolated CIFS](cifs-lab.txt) and [browser](browser.txt) preserve previous regression coverage. Native copy uses generated or detached saved images, not physical USB.

[106 actual Chromium captures](../../screenshots/run13/README.md), 53 desktop and 53 mobile. [Screenshot manifest](../../screenshots/run13/MANIFEST.md) records dimensions and SHA-256 for each capture. Both disconnected and simulated healthy D+ helper states retain the physical acquisition block. Browser screenshots use source-checkout test fixtures, not a fully installed TrueNAS server.

## Standalone package

The [build](build-checks.txt), [independent archive reload](reload-checks.txt) and [offline guest installation](guest-install.txt) passed. Both package phases include the 13-test D+ authority suite, C authority, recovery tests, native tool execution and actual resource-limit checks. The D+ helper is included in the runtime and a deliberately disabled development companion with invalid example grants. The default configuration has no devices or privileged host service. The guest OS, approved dedicated controller, trusted destination mounts and actual TrueNAS integration remain external prerequisites.

The downloaded archive is 242,931,200 bytes. SHA-256: `3a63773965878281b84b1378f6acf125d389c4c9833aa4eea95c930fff82b172`. Verified [bundle manifest](bundle-manifest.json), [component SBOM](sbom.cdx.json), archive checksum sidecar, all config hashes and each artifact ZIP digest. Retained sanitized extracts below are not raw CI logs; links above provide the original job evidence.

| Downloadable CI artifact | Verified ZIP SHA-256 |
| --- | --- |
| [unqualified-development-bundle](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50504289236/artifacts/17316576495) | `sha256:6aa2c79c55ed283c99dee64034923c20fc12a85dfa4bd336b69be26dfee1902b` |
| [regression-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50504289236/artifacts/17316556498) | `sha256:470b62e2dc6fb62007e312c712c8560c012222fd218de87036787c83724c2688` |
| [reload-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50504289236/artifacts/17316203805) | `sha256:24d97d202afd2c0fc21c3d031855a9883a8d2ce9fa0fd0dd565039f1aab7ede4` |
| [build-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50504289236/artifacts/17315444652) | `sha256:a422685b76a3353684b428edb47154be1e699c439fefae0cf3a4e3234d8b6231` |

Artifact downloads are time-limited (development bundle 7 days, evidence 14 days); rebuild the exact tested source to reproduce the package.

## Acceptance and residual risk

**NO-GO.** F33 advances M to P, 16 S / 28 P / 0 M, 28 open. C and D+ are not qualified as physical USB acquisition paths. The actual Lenovo, TrueNAS 25.10 host, USB controller, physically attached storage, target ACLs and all H01–H12 checks were unavailable and have not been performed. No original data was used. No production installer or release is approved. [Revised Run 14](../../NEXT_ACTION.md#run-14-authorized-native-file-import-f03-f04-f08-f09-f10) carries the remaining safety and integration gates forward.
