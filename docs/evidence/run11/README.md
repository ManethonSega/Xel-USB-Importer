# Run 11 verification evidence (0.11.0)

**Development-only; all three software CI jobs passed. NO-GO for production and original media.** Tested runtime [e8d8ffae5c90e383fb6fe3e9b58483e2a28a6465](https://github.com/ManethonSega/Xel-USB-Importer/commit/e8d8ffae5c90e383fb6fe3e9b58483e2a28a6465), [workflow 50454592804](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50454592804). The subsequent evidence-only commit does not change the tested software.

| Job | Result | Exact evidence |
| --- | --- | --- |
| [Python and browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50454592804/job/155680224745) | Passed | [126 regression tests](regression.txt), [94 browser captures](../../screenshots/run11/README.md), [browser log](browser.txt), [block lab](block-lab.txt), [CIFS](cifs-lab.txt), [exFAT](exfat-lab.txt), [native filesystems](native-filesystems.txt), [mixed native](mixed-native.txt) |
| [Build and test bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50454592804/job/155680224945) | Passed | [build checks](build-checks.txt), [manifest](bundle-manifest.json), [SBOM](sbom.cdx.json) |
| [Independent archive load and offline retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50454592804/job/155681336632) | Passed | [independent reload](reload-checks.txt), [guest installation](guest-install.txt) |

## Independently verified artifact

The development bundle artifact [17296635377](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50454592804/artifacts/17296635377) (ZIP SHA-256 `013955fecf77acec5744b250eca3898d9183eda4b4a9ac1b5c7d134d587a95c3`) contains a Linux amd64 saved OCI image and six companions. Independent SHA-256 verification matched the ZIP digest, raw archive and all four inventory/config hashes in the [manifest](bundle-manifest.json). This is not a bootable appliance, supported TrueNAS app or hardware-qualified installer. GitHub artifacts expire (bundle 7 days, evidence 14 days); rebuild and retest the exact source if expired.

- Raw archive: **241,964,544 bytes**, SHA-256 `0dc9bf861d5a90ca53c273ee0370370f4b57a2428279f364bcb0ef460e02509c`.
- OCI image ID: `sha256:519f802ac96c1af4dce3b5815046565ee47a682a6de67ef8907c91e6ce025dfa`.
- [CycloneDX inventory](sbom.cdx.json): 152 component entries; this is not vulnerability clearance, a signature or license certification.
- Build evidence artifact [17296675158](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50454592804/artifacts/17296675158) (ZIP SHA-256 `0d7807b5b5a9ce423b6fac1df5f65cf3f120daca63940c572bcfe425a694dd94`); regression evidence artifact [17296397047](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50454592804/artifacts/17296397047) (ZIP SHA-256 `4579e3db4c934e3c23a059b79d618587d935db8632383a433e7074f391c096a6`); reload evidence artifact [17296243052](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50454592804/artifacts/17296243052) (ZIP SHA-256 `1cdc1b9b7ff2def2d265a29f9fcac917fe37a1b355316312bdc7738a99771801`). ZIP hashes independently verified. [Screenshot dimensions and SHA-256](../../screenshots/run11/MANIFEST.md).

## Scope

Real offline bundled native engines and a fresh OCI reload/guest-shaped Compose installation; disposable loop and loopback SMB labs, actual generated filesystem tests, known-byte corpus, verified tree import/recovery reconciliation and copied archive review. Browser screenshots are actual Chromium captures with synthetic data. No physical USB, TrueNAS host, actual NAS dataset or Lenovo controller was accessed; no test of physical automatic RO, real D+ authority or general saved-image carving. Independent copy-path verification is not a ZFS scrub or a backup. C remains metadata-only; D+ remains disabled. No original data was accessed.

[All 44 requirements and 12 target gates](../../RUN_11_AUDIT.md): **16 S / 25 P / 3 M**, 28 open; no hardware acceptance tests performed. [Next action](../../NEXT_ACTION.md).
