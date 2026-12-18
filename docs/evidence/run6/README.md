# Run 6 verification evidence

[Run 6](../../RUN_6.md) | [Authority and threat model](../../RUN_6_ARCHITECTURE.md)

Initial implementation revision [ddbe765](https://github.com/ManethonSega/Xel-USB-Importer/commit/ddbe7655e556a37254e5381fb2f70b2f257cb262) passed [CI 50360224603](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50360224603): all three jobs (regression/browser, offline build, independent archive reload). The initial [bundle manifest](initial-bundle-manifest.json) was extracted from artifact 17255286799, and its raw tar SHA-256 verified independently, not inferred from the ZIP hash.

The browser screenshot review motivated a mobile status-label wrapping correction and additional actual C generated-sysfs browser interaction tests in [a18b26f](https://github.com/ManethonSega/Xel-USB-Importer/commit/a18b26f2eac0b906130f86e574c789d538c9caf3). The polished intermediate candidate was checked by [CI 50360936191](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50360936191). Its browser harness failed on the ambiguous Block/Unblock locator after unit and loop tests passed; the build job passed and independent reload was skipped. No claim of physical USB qualification for either revision.

## Final verified revision

[545d746](https://github.com/ManethonSega/Xel-USB-Importer/commit/545d74620b4bcd651c187e2bb70c7406eb5c097d), [CI 50372677781](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50372677781). All three jobs completed successfully, at this exact source revision.

| Job / check | Result and evidence |
| --- | --- |
| Python and browser regression | PASS: [85 tests](regression.txt), [disposable actual loop test](block-lab.txt), [Chromium desktop/mobile](browser.txt). Artifact 17259698169, ZIP SHA-256 `c10c98df8842009776b932da52b1add6eba169175fc4ad3118c4ab4d3f97c18b`. |
| Build and test bundled runtime | PASS: C/D+ configuration validation (not actual VM/container deployment), real bundled tools and no-network runtime checks. Build evidence artifact 17259373642. |
| Independent archive load and offline retest | PASS: checksum, clean runner load, native and app checks offline. |
| Exact development archive | [Manifest](bundle-manifest.json) extracted from final artifact 17260372163, ZIP SHA-256 `ef602bbcbf32621d9b591f8f52cf63851c0dc192abc0d35f8b4702150152facf`. Independently computed raw OCI archive SHA-256 `b375ab20709707e620a72cc17532dd498f4a3c81aa0565740502e8ef5160d954` matches manifest. |
| UI gallery | [35 actual browser captures](../../screenshots/run6/README.md), [SHA-256 manifest](../../screenshots/run6/MANIFEST.md). 25 desktop and 10 mobile, including blocked and generated-sysfs C states. |

The loop test verifies real Linux read-only block kernel ioctls, read bytes, write denial, stale generation and unchanged backing-file hash. It cannot prove genuine USB hotplug, controller passthrough, original source protection or live import. The C browser fixture validates metadata and approval intent only. Both physical access methods remain unqualified. The archive is a development package, not the final standalone production installer.

Documentation and screenshot publication follows this tested code revision and does not change application/runtime files.
