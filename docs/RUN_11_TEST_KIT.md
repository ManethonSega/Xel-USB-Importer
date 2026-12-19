# Run 11 development test kit and release gate (0.11.0)

**NO-GO for original devices. Not a complete TrueNAS installer.** This kit is for developer review and, only after the remaining software safety gates are met, disposable target qualification. No USB media, RAIDZ2 members, boot SSD or apps SSD have been accessed by the development runner.

## Standalone package and setup

Follow the prepared Linux guest workflow in [the version-specific Run 10 installation guide](INSTALL_0_10.md), using the exact **0.11.0** archive and companion hashes for this run, not the historical 0.10.0 artifact. The app runtime plus GNU ddrescue, TSK, PhotoRec and all its dependencies are inside the offline OCI archive. Linux, compatible Docker/Compose and the guest OS remain prerequisites. C is metadata-only; D+ remains unavailable. Do not assign a physical controller to this candidate or enable broad device mounts. The browser Diagnostics page displays the 12 target checks with an explicit NO-GO and a redacted export.

## Independent known-byte corpus

The bundled `xel_importer.acceptance_corpus` module generates two deterministic **ordinary folders**, from 1 to 64 MiB payload per folder, with distinct bytes, hidden files, multilingual names, nested folders, zero-length files and empty directories. It never writes to a device node. Use only a private development directory that is not an existing archive or source.

```sh
python -m xel_importer.acceptance_corpus create --output /private/new-disposable-corpus --payload-mib 8
python -m xel_importer.acceptance_corpus verify --folder /private/new-disposable-corpus/USB-A --source USB-A --payload-mib 8
```

Inside the standalone image, execute the module with `python -m xel_importer.acceptance_corpus` as the entry point rather than the application's normal CLI, mounting only a fresh private maintenance folder if preservation outside the container is needed. The command refuses an existing output root and verifies both generated trees. Preserve the manifest privately. Independent verification regenerates expected bytes from the known fixture, compares every expected file digest and all directories, and rejects missing, additional, replaced or symlinked entries. The original source is not required for verification.

After developer qualification (not now), an administrator can copy USB-A and USB-B onto two expendable drives and run H04, H06 and H11 using their known expected inventories. Compare each resulting volume's internal folder to the correct corpus source with the same payload parameter. No automatic formatting, writes to a USB device, or intentional fault on originals. A passed corpus check is byte/tree verification only; it is not raw-sector evidence or a ZFS scrub.

## Archive portability and backup

While the app is stopped, with archive writers also quiescent, run:
```sh
python -m xel_importer --state /private/state archive-manifest --root archive --include-completed-trees --to /private/maintenance/archive-0.11.json
python -m xel_importer --state /private/state verify-archive-copy --manifest /private/maintenance/archive-0.11.json --copy-root /private/copied-archive
```

Use the correct state, root ID, and independently reviewed private paths. Version 2 manifests retain version 1 image/map verification and add exact completed import/recovery trees, including empty and implicit recovery parent directories, file sizes and trusted SHA-256. Non-completed import/recovery records are explicitly excluded; uninitialized images and source omissions are separately recorded. Synthetic setup sample outputs, staging directories, manually added unlisted files, and timestamps/ACLs beyond the recorded file inventory are not certified. Back up these independently. This CLI performs no copying, deleting, automatic rebinding or permission changes. Existing version 1 manifests remain readable. Preserve the exact dataset references when restoring; use a separate private metadata backup, keep its digest and manifest trusted, and re-review the registered root before use. Do not treat a completed tree or image as a complete external backup. For concurrent external writers, use an administrator-controlled stable snapshot or quiesce all writes; the manifest is not a storage snapshot.

## H01 to H12

The canonical [hardware checklist](ACCEPTANCE.md) remains authoritative. Each check must record the exact artifact and method, sanitized hardware/OS version, expected and actual results, local evidence checksum, measured values and operator/administrator sign-off. No hardware evidence is available in this run. All 12 checks are not performed and remain blocked for physical testing. No user-side original-media test is requested. See [terminal release audit](RUN_11_AUDIT.md) and [next action](NEXT_ACTION.md).
