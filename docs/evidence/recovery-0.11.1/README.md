# Recovery workspace verification, version 0.11.1

[Source 6831db9e](https://github.com/ManethonSega/Xel-USB-Importer/commit/6831db9ed73e89c6384ccebd6466f0f15b5ab4ba) · [GitHub Actions 50457787871](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50457787871) · [Recovery guide](../../RECOVERY.md)

- [Python and browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50457787871/job/155690157655) passed.
- [Build and test bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50457787871/job/155690157939) passed.
- [Independent archive load and offline retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50457787871/job/155691156574) passed.

[131 automated tests](regression.txt) ran against this revision. [Browser test output](browser.txt) and [102 Chromium screenshots](../../screenshots/recovery-0.11.1/README.md) cover desktop and mobile layouts. The browser test reads a deleted text entry, advances the image hex viewer, filters reconstructed results, previews PNG bytes, switches the recovery theme and submits a selected recovery. The [screenshot manifest](../../screenshots/recovery-0.11.1/MANIFEST.md) records dimensions and SHA-256 digests.

The first packaging check treated the Python unittest verbosity flag as Docker volume syntax. The corrected test uses the long option and asserts that both the build and offline reload run the new integration suite. No device or volume access was added.

## Additional developer checks

Run these from the repository root with the test dependencies installed. All used disposable files and passed locally against the source revision above. They are separate from the 131-test CI count.

- [Large-image API check](check_large_api.py) registers a 132 MiB raw file with a PNG crossing the 16 MiB checkpoint, retrieves a preview and queues recovery. It verifies source digest stability, exact recovered bytes and denial of requests missing a valid session or CSRF header.
- [Pause and access check](check_pause.py) submits a pause request at a controlled checkpoint, resumes a split PNG search and exercises grant revocation immediately before result publication.
- [Early selection](check_early_selection.py) confirms that a recovery request submitted while the signature worker is active remains queued until that worker releases the image and then recovers matching bytes.

```sh
PYTHONPATH=.:tests python docs/evidence/recovery-0.11.1/check_large_api.py
PYTHONPATH=.:tests python docs/evidence/recovery-0.11.1/check_pause.py
PYTHONPATH=.:tests python docs/evidence/recovery-0.11.1/check_early_selection.py
```

## Package checks

[Build](build-checks.txt), [clean offline reload](reload-checks.txt) and [guest installation](guest-install.txt) include the offline runtime and native engines. Both package test passes execute the five [recovery integration tests](../../../tests/test_recovery_scan.py). The tests construct a raw file outside the known built-in image digests, recover one selected PNG, compare its bytes to the known source, check interrupted search continuity and reject unrecognized IDs, source changes and permission loss.

The independently hashed Linux amd64 saved image contains 242,011,136 bytes. Its SHA-256 is `79bbd74ca3d40377e214ae9a89b00a62cde7c3b93279b68dbd64aa7adcb820fa`. The [bundle manifest](bundle-manifest.json) records the source revision, image ID, base digest and independently checked inventory and configuration hashes. [Component inventory](sbom.cdx.json).

| Downloadable CI artifact | Independently checked ZIP digest |
| --- | --- |
| [regression-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50457787871/artifacts/17297990517) | `sha256:b3cb2a89f0bb14c2d57318a0a8b306ac13609839b9e2114f71d1296a4a40f21a` |
| [unqualified-development-bundle](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50457787871/artifacts/17297930052) | `sha256:791cbc33e1dc4540711c4b396fedcc2e4214d7c3cebaafaa7c8d4ad23e995035` |
| [reload-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50457787871/artifacts/17297203488) | `sha256:b319a5ed673a05fc7e2a3ba411fa0f634fc5d3b120489d5dd43293e86d9967d7` |
| [build-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50457787871/artifacts/17296933607) | `sha256:664aedc295aa5984c98236091dcfbb4517f556f86a13c7eb5dfb032ec2d3d396` |

Downloads expire after 7 days for the development bundle and 14 days for evidence. The repository retains these logs and hashes. Rebuild and recheck when necessary.

## Development limits

[Native filesystem](native-filesystems.txt), [mixed queue](mixed-native.txt), [block device](block-lab.txt), [exFAT](exfat-lab.txt) and [CIFS](cifs-lab.txt) results come from disposable lab environments. No physical target acceptance or original media. See the [support matrix](../../RECOVERY.md#limits-of-this-build) before interpreting results.
