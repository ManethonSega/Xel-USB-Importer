# Run 15 verification, version 0.15.0

[Exact tested source `cdf26101`](https://github.com/ManethonSega/Xel-USB-Importer/commit/cdf26101a2686038f1a7aadbfb97c230c63a605a) · [GitHub Actions 50509185167](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50509185167) · [All 44 requirements](../../RUN_15_AUDIT.md)

The first candidate `e4522128` was superseded by this revision, adding real GNU ddrescue's test-mode error lab and same-device serialization, and quarantining an unconfirmed release at admission. Only the revised candidate results are counted below. Local regression ran 181 tests, 179 passed and two Unix-socket tests skipped due to the executor restriction. The extracted GNU ddrescue 1.27 executable from the checksum-verified Run 14 bundle matched its recorded tool hash, and the final revised generated-source qualifier passed locally with it; this is supplementary evidence, not proof of the new package.

- [Python and browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50509185167/job/155849442569): passed (181 tests, no skips).
- [Build and test bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50509185167/job/155849442274): passed.
- [Independent archive load and offline retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50509185167/job/155851128218): passed.

## Reviewed imaging

[Reviewed imaging qualifier](reviewed-imaging.txt): actual GNU ddrescue over two independently reviewed sealed generated sources, one job manager, matching full bytes and map; shared native overlap observed; different connection IDs with the same device identity serialize. Controlled stop after one committed domain, retained map and bytes, app DB restart and freshly reviewed same-attachment resume; changed retained bytes and no new review refused. GNU ddrescue's own test mode simulates a known 512-byte bad sector, bounded retry yields partial coverage and saved map, recovery remains blocked. Source revoke, capacity failure and unconfirmed release do not report completion. These generated tests are not physical drive fault qualification.

[Real isolated CIFS lab](cifs-lab.txt): actual two root-supervisor-allocated, exclusively held kernel read-only disposable loops, separate unprivileged private child and independently peer-checked control receipts. Real GNU ddrescue in one managed queue, server-side bytes independently compared. Both 4,218,880-byte backing hashes unchanged; exclusive reopen confirms no holder after completion. Two actual native children overlapped; sampled runner cgroup memory 2,420,805,632 bytes is not isolated worker memory. The root supervisor preallocates descriptors before queueing. This is not a dynamic physical USB FD acquisition path, nor an adversarial security boundary against a compromised trusted child.

[Existing C kernel/broker checks](block-lab.txt) and [reviewed native import](reviewed-native.txt) retain preceding source/native parser tests and actual C CIFS import. [D+ build static read-only mapping](dplus-build-lab.txt), [D+ reload mapping](dplus-reload-lab.txt) remain separate static disposable loop labs, not a D+ native imaging integration.

## Resource evidence and regression

[Build check results](build-checks.txt): two active reviewed queue jobs and two observed active native children, sampled cgroup memory 76,222,464 bytes in generated imaging lab. Existing mixed native workload observed two CPU / 4 GiB actual cgroup ceiling and sampled native counters, while alternate one CPU / 2 GiB envelope remains separately tested. This is sampled memory, not a target maximum or measured USB rate. Native aggregate transfer-rate enforcement and target resource settings remain open.

[181 regression tests](regression.txt), [native filesystems](native-filesystems.txt), [exFAT](exfat-lab.txt), [mixed native](mixed-native.txt), [browser](browser.txt). [106 actual Chromium captures](../../screenshots/run15/README.md), 53 desktop and 53 mobile; [per-capture dimensions and SHA-256](../../screenshots/run15/MANIFEST.md). Browser uses fixture states, not actual installed TrueNAS. Both C and D+ physical job gates remain closed. The private reviewed imaging diagnostics say live USB imaging is blocked.

## Standalone package

The [build](build-checks.txt), [independent reload](reload-checks.txt) and [offline prepared guest installation](guest-install.txt) evidence covers bundled imaging and recovery tools, new reviewed capture qualifier and safety tests, prior C/D+ and saved-image regression, resource ceilings and offline guest setup. Runtime includes the reviewed components but no default service or HTTP entrypoint enables them. D+ static companion is disabled with invalid example grants. Actual guest OS/controller assignment, trusted destination mounts and practical TrueNAS integration remain external. The exact runtime was built before this evidence-only documentation commit; the archive contains the previous deployment guide, while current Run 15 documentation and screenshots are published in GitHub.

Downloaded archive 242,201,088 bytes. SHA-256 `d532340a9d419a06f7679386b06cb6aa58d22bc7e5311b090dad99cc25f4ee5c`. Verified [bundle manifest](bundle-manifest.json), [component SBOM](sbom.cdx.json), archive checksum sidecar, configuration hashes and each downloaded artifact ZIP digest. Retained sanitized extracts are not raw CI logs; links above provide original evidence.

| Downloadable CI artifact | Verified ZIP SHA-256 |
| --- | --- |
| [unqualified-development-bundle](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50509185167/artifacts/17318765092) | `sha256:9b5c5b7d5b203c172f184518fda35ddbd7f7c6bbfe33848a4b3c11f4af4bbabc` |
| [build-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50509185167/artifacts/17317914967) | `sha256:04f5c1ebab7dabf676910b9ce912cbb7daf523fff3c762afa6972229198701cb` |
| [regression-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50509185167/artifacts/17318159342) | `sha256:978fceca969f1d60281b71755a5c06c5f305d82b3893d92f4c3bd6ac75dadea4` |
| [reload-evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50509185167/artifacts/17318392931) | `sha256:01b0e6b0fb692dbbbca348126bcb0708ab9194b6e2de28a1ad13d3969e07ef82` |

Artifact downloads are time-limited (development bundle 7 days, evidence 14 days); rebuild the exact tested source.

## Acceptance and residual risk

**NO-GO.** 16 S / 28 P / 0 M, 28 open. F14/F15/F22/F24/F25/F26/F29 advance in implementation depth but not to full acceptance. The private path is limited to 128 MiB known disposable sources and preallocated FD transfer, not physical USB acquisition. Native map range attempt values are checkpoint indicators, not a count of the actual underlying hardware reads or retries. No arbitrary reconnect, D+ native imaging, production independently trusted durable grant service, target ACL/quotas, physical USB, controller or Lenovo/TrueNAS tests. All H01–H12 remain unperformed. No originals used. [Revised Run 16](../../NEXT_ACTION.md#run-16-saved-image-recovery-and-image-first-chaining-f18-f19-f20-f21-f40).
