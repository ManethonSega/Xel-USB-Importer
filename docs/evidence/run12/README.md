# Run 12 verification, version 0.12.0

[Exact source `78805b5e`](https://github.com/ManethonSega/Xel-USB-Importer/commit/78805b5ee86f9f15fae21e0341d9d31c0e7f5047) · [GitHub Actions 50499435481](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499435481) · [All 44 requirements](../../RUN_12_AUDIT.md)

- [Python and browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499435481/job/155819258651) passed.
- [Build and test bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499435481/job/155819258852) passed.
- [Independent archive load and offline retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499435481/job/155820485574) passed.

## Regression and actual kernel/broker checks

[144 regression tests](regression.txt) ran successfully with no skips. [The disposable loop test](block-lab.txt) obtained an exclusive read-only descriptor, enforced and read back BLKROSET, rejected writes and stale identity, and confirmed the backing image hash did not change. The inherited descriptor worker ran under a distinct unprivileged UID/GID. An actual peer-credential Unix broker delivered known bytes, revoked an idle lease, reaped the worker and allowed a fresh exclusive open. Duplicate exclusive opens were denied. The controller inventory, independent local ticket and destination grant are generated lab inputs. No physical USB or TrueNAS device is touched.

[Native filesystem](native-filesystems.txt), [exFAT](exfat-lab.txt), [mixed native queue](mixed-native.txt), [isolated CIFS](cifs-lab.txt) and [browser](browser.txt) checks preserve the previous software regressions. [102 actual Chromium captures](../../screenshots/run12/README.md) include 51 desktop and 51 mobile views. The [capture manifest](../../screenshots/run12/MANIFEST.md) records exact sizes and hashes; authority-health screenshots use generated status, not real controller data.

Earlier CI attempts revealed test-environment defects. [First](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50498488130), the dropped-privilege worker could not complete its handshake in the runner checkout. The next revision staged the minimal lab modules in a traversable temporary directory. [Second](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50498896102), all actual kernel/broker checks passed but root-owned Python bytecode prevented cleanup. The corrected test prevents bytecode writes. [Third](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499221284), the following exFAT test hit a read-only reused loop device. The final workflow places the one-way protection check last rather than clearing the read-only flag. Protection and negative assertions were retained.

## Standalone package

The [build](build-checks.txt), [independent clean archive reload](reload-checks.txt) and [offline guest installation](guest-install.txt) passed. Build and independent reload executed the authority test suite (12 tests), the recovery suite and the existing packaged native checks. Both the runtime and C configuration archive include the authority package. The optional privileged service remains disabled by default; the guest OS, isolated USB controller and reviewed CIFS mount remain installation prerequisites.

The independently downloaded archive contains 242,899,968 bytes and has SHA-256 `eda2d237721c85a8c0580f29d4172976f73f7d13ae016d33801043f8d5e94226`. The [bundle manifest](bundle-manifest.json), [component inventory](sbom.cdx.json), archive checksum sidecar and all configuration sidecar hashes were verified. ZIP artifact hashes were checked against GitHub metadata.

| Downloadable CI artifact | Verified ZIP SHA-256 |
| --- | --- |
| [reload-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499435481/artifacts/17314770953) | `sha256:d063f305b4f2be61c1d14e2b7112e604f119bf395f34a9708a7e7e553eb6aa62` |
| [unqualified-development-bundle](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499435481/artifacts/17314621166) | `sha256:e979559b59f265495df9302cac504da030cba300acdc7ebe5035a2c0ba27baf1` |
| [build-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499435481/artifacts/17313983690) | `sha256:c6f35daffb7e7048a26bd0334221dae916430aae7e57600b919d63d0d76d119a` |
| [regression-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50499435481/artifacts/17313494801) | `sha256:7ec0c26383c7c5e29ae1a1e092d955792cd0ee84e43bf4ab81144b89ac662493` |

Artifact downloads expire after 7 days for the development bundle and 14 days for evidence. The repository retains sanitized results, screenshots and fingerprints; rebuild the exact source to reproduce the package.

## Acceptance and residual risk

F06 and F32 advance M to P because a central development implementation is present and the disposable loop data path was exercised. The other four Run 12 requirements remain partial; no requirement becomes green. The real Lenovo controller isolation, USB hotplug, complete pre-mount RO timing, target internal-drive exclusions, native application integration, actual TrueNAS ACL and all H01–H12 hardware checks are unperformed. Production and original-media use remain NO-GO. See the [Run 13 handoff](../../NEXT_ACTION.md).
