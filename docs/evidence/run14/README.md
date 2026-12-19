# Run 14 verification, version 0.14.0

[Exact tested source `ced35325`](https://github.com/ManethonSega/Xel-USB-Importer/commit/ced35325924077cc6076f5abb3a21475cf188f58) · [GitHub Actions 50506490047](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50506490047) · [All 44 requirements](../../RUN_14_AUDIT.md)

The earlier candidate `55a87c82` was superseded by this revision, which tightens the restart test and unprivileged CIFS lab setup and asserts the exact diagnostic text in the browser regression. Only this revised source's results are counted.

- [Python and browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50506490047/job/155841107238): passed.
- [Build and test bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50506490047/job/155841106860): passed.
- [Independent archive load and offline retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50506490047/job/155842559691): passed.

## Reviewed native import and source protection

[Real disposable C loop and CIFS lab](cifs-lab.txt): a runner-created loop device was held exclusively, kernel read-only, with separate independently reviewed source and destination receipts. The peer-checked C session, native parser, managed queue and real CIFS verified writer successfully copied the fixture. The server-side bytes matched, the backing hash was unchanged and exclusive FD released. No physical USB or TrueNAS was involved. [Existing C kernel/broker checks](block-lab.txt) also remain passing.

[Reviewed native sessions](reviewed-native.txt): real native parser, exact file bytes and empty folder via generated bounded C and D+ transports; selected path, four-volume generated GPT FAT32/ext4/NTFS/exFAT fixture, hidden, Unicode, deep and empty folders; two independent simulated sessions completed concurrently; queued/running revoke, disconnect, capacity and restart failure stopped without false completion or unsafe publication. This does not establish physical concurrency on a shared controller or production job manager.

[Build OCI lab](dplus-build-lab.txt) and [independent reload OCI lab](dplus-reload-lab.txt): actual static read-only loop mapping and unprivileged helper denied writable open, accepted distinct authorized Unix peer, delivered bytes, released after revoke and teardown, rejected stale ticket and retired after injected monitor loss. This lab is separate from the D+ generated-transport import, not an end-to-end physical D+ acquisition.

## Regression and browser

[169 regression tests](regression.txt) ran successfully with no skips on CI; the local executor's full run had two Unix-socket skips because that executor restricted sockets. CI exercises actual Unix IPC. [Native filesystem](native-filesystems.txt), [exFAT](exfat-lab.txt), [mixed native queue](mixed-native.txt), [browser](browser.txt) and the existing saved-image CIFS checks retained earlier coverage.

[106 actual Chromium captures](../../screenshots/run14/README.md), 53 desktop and 53 mobile. [Screenshot manifest](../../screenshots/run14/MANIFEST.md) records dimensions and SHA-256 for each capture. These use source-checkout test fixtures, not a fully installed TrueNAS server. Both simulated healthy and disconnected D+ states preserve the physical acquisition block; reviewed native import is explicitly lab-only.

## Standalone package

The [build](build-checks.txt), [independent archive reload](reload-checks.txt) and [offline prepared guest installation](guest-install.txt) evidence covers the reviewed native import fixture suite, prior C and D+ authority suites, native recovery tools, and packaged resource checks. The runtime includes the reviewed import code but default production and HTTP entrypoints do not enable it. The standalone development bundle includes native dependencies, disabled D+ companion configuration and invalid example grants. Guest OS, dedicated controller, trusted destination mounts and practical TrueNAS integration remain external prerequisites.

Downloaded archive 242,148,352 bytes, SHA-256 `b852cd55057ccec279bed5f84b03ffdcd8f4f0f35bce5653389563e21df2cfad`. Verified [bundle manifest](bundle-manifest.json), [component SBOM](sbom.cdx.json), archive checksum sidecar, configuration hashes and each downloaded artifact ZIP digest. Retained sanitized extracts are not raw CI logs; job links above provide original evidence.

| Downloadable CI artifact | Verified ZIP SHA-256 |
| --- | --- |
| [unqualified-development-bundle](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50506490047/artifacts/17317346106) | `sha256:f686a693b3a3af2dcbee2883c799f400d8685f86fb7548601f2c1bce7f26068d` |
| [regression-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50506490047/artifacts/17316524515) | `sha256:dc6c11702b1d736792d030ccb9a4a71840f79394ace234336c2d733d9bc80d54` |
| [build-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50506490047/artifacts/17317041851) | `sha256:5878bc5c2c6407a6f52f72345d0a8ee936c09727e50f56d4af056a6c8e773d40` |
| [reload-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50506490047/artifacts/17317910891) | `sha256:f35c22a5d53bf403dcf90d0aa4da5926b8aebc8f5b39497a36352dae250f44a5` |

Artifact downloads are time-limited (development bundle 7 days, evidence 14 days); rebuild exact tested source for the package.

## Acceptance and residual risk

**NO-GO.** 16 S / 28 P / 0 M, 28 open. F03/F04/F08/F09/F10 advance in implementation depth, but target acceptance has not changed. The in-memory receipt authority is not a durable TrueNAS-admin grant service, nor a per-file OS-level ACL against a compromised writer. Real target quota, actual pre-mount timing, arbitrary USB hotplug and physical concurrency require further evidence. C and D+ are not qualified as production physical USB paths. All H01–H12 checks remain unperformed on the intended Lenovo/TrueNAS/pool. No original data used. No production installer or release approved. [Revised Run 15](../../NEXT_ACTION.md#run-15-physical-source-imaging-retry-concurrency-and-release-f14-f15-f22-f24-f25-f26-f29).
