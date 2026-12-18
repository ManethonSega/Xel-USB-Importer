# Pre-Run 10 interface verification

[Interface audit](../../INTERFACE_REVIEW.md) · [Screenshots](../../screenshots/pre-run10/README.md) · [Run 10 handoff](../../RUN_10.md)

The [tested source](https://github.com/ManethonSega/Xel-USB-Importer/commit/38bd6cc0d8179d0e40a6de1db57177ba6b70be18) is `38bd6cc0d8179d0e40a6de1db57177ba6b70be18` with tree `5ea67cb1f29c34a2ff3ff0bdecd296ba6d80b185`. [GitHub Actions 50403778876](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50403778876) passed all three jobs. The subsequent documentation commit adds this record and the unchanged browser captures.

| Check | Evidence |
| --- | --- |
| 112 tests passed locally and in CI | [CI regression](regression.txt) |
| HTTPS Chromium at 1280 × 900 and 390 × 844. Includes split panes, imaging step reversal, file selection under filters, reconnect, resource settings, approval, recovery, cancellation and blocked USB access | [Browser log](browser.txt) · [88 PNGs with dimensions and hashes](../../screenshots/pre-run10/MANIFEST.md) |
| Disposable kernel read-only test and filesystem corpus | [Loop lab](block-lab.txt) · [Native checks](native-filesystems.txt) · [exFAT](exfat-lab.txt) |
| Verified saved-image extraction and concurrent work | [Mixed native jobs](mixed-native.txt) · [CIFS lab](cifs-lab.txt) |
| Standalone runtime, bundled tools and isolated offline recheck on a clean runner | [Build](build-checks.txt) · [Reload](reload-checks.txt) · [Package manifest](bundle-manifest.json) |

## Independent artifact checks

The four downloaded ZIP files matched their GitHub SHA-256 digests. The TAR size and digest, dependency inventory and three configuration companions matched the package manifest. The build and reload files contain selected result lines from the full terminal logs. GitHub retains the original bundle for seven days and the other artifacts for fourteen days.

| Artifact | ZIP bytes | ZIP SHA-256 |
| --- | ---: | --- |
| [build-evidence / 17274365832](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50403778876/artifacts/17274365832) | 12745 | `370dd11dc2b968602defbf2fc206923018661e709d3ee471bc06ca953e666efc` |
| [reload-evidence / 17273512509](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50403778876/artifacts/17273512509) | 2078 | `fdfc59937c1bca2d3f5fc7c854572806a5c0c5a3e8718500402b1996eb432988` |
| [regression-evidence / 17272929426](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50403778876/artifacts/17272929426) | 7608696 | `cc4ce7a57493bdd881aaf07fbe66af5d474136f2697cc34e73b2f6efef49baf0` |
| [unqualified-development-bundle / 17272529480](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50403778876/artifacts/17272529480) | 75541652 | `bd205e30c51d0f47acf99fb559847d1cde10bab6fca1e7262b73a2b49df33313` |

## Limits

The browser used the HTTPS source checkout and temporary test data. The separate offline tests used the packaged runtime. Viewport tests cannot establish behavior on a physical phone, screen reader or target TrueNAS system. The development bundle remains unqualified for original drives. No deployment, production USB operation or user testing was performed.
