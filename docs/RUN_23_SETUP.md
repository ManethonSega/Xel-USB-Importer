# Run 23 | Installation and recovery on disposable systems

Use the exact source revision and matching development archive, inventory, checksum, manifest and configuration companions listed in the [qualification record](evidence/run23/README.md). Never mix revisions. Keep the prior archive, matching configuration and a verified pre-upgrade backup. Do not use original devices.

## Offline service

1. Prepare an isolated Linux amd64 system, Docker Engine with Compose v2, Python, a certificate trusted by the lab client, a private persistent state directory and a scoped writable test CIFS share. Keep the host, kernel, USB policy and CIFS setup separate from the offline app image. A C guest requires an isolated controller for actual USB. D+ requires the separately packaged disabled helper and approved ports. The service smoke test uses neither.
2. Check the trusted manifest digest independently, verify the archive with `deployment/standalone/bundle_metadata.py verify`, then use the [guest installation commands](INSTALL_0_10.md#2-transfer-and-verify) with `--mode C` or `--mode D+`. Use a new output file. The installer loads locally, verifies the image ID and creates an unprivileged web service with no device mapping. Keep D+ off while checking setup. The original guide describes the older C package.
3. Initialize the local account only for new state, grant the exact test share, start with pulls disabled, sign in over HTTPS and open **Setup guide**. Check accounts, destination, CPU and memory read-back, tool fingerprints, available state space and the sample result. Unverified physical protection must remain blocked. A clean service login does not authorize hardware access. See the [isolated browser trials](evidence/run23/README.md) for the separate acquisition profiles.

## Change modes or upgrade

Stop intake and the service, disable device access and verify all workers have exited. Keep the old host helper or guest detached until the handover is complete. Use the private state owner account. The commands below run in the corresponding service environment with a separate private, writable backup mount. The ordinary web UI has no mode switch.

```sh
python -m xel_importer --state /state backup --to /backup/before-upgrade
python -m xel_importer --state /state archive-manifest --root archive --to /backup/archive.json --include-completed-trees
```

Record hashes and keep an independent copy of the archive data, maps, unfinished files and service journals. A database backup contains sensitive account data and metadata only. Verify it by restoring into a fresh private directory and compare the inventory before changing the service. Start the new version against the stopped state only after this check. Schema 16 adds paged matches. Earlier scans remain readable. A failed migration rolls back its schema changes. Preserve all retry backups, including files with a digest suffix.

For a separate stopped mode change use a new backup destination. Swap both mode arguments when returning to C.

```sh
python -m xel_importer --state /state switch-mode --from-mode C --to-mode D+ --backup-to /backup/before-dplus
```

An unresolved preflight, mounted worker, quarantine, running job or live service blocks the switch. Resolve the cause on the previous service. Never edit receipts or remove a hold to force progress. Prepare the other service for the same state and authorized paths. Revalidate each configured root with `review-root --id archive`, check the port configuration and sign in again. A changed root must fail review. Confirm the old source owner is inactive before the new owner starts.

## Restore or roll back

Stop both services. Keep the failed state for diagnosis. Restore the verified pre-upgrade backup into an empty private state directory using the maintenance command. For a normal forward restore omit `--rollback-exact`.

```sh
python -m xel_importer --state /clean-state restore --from-backup /backup/before-upgrade --rollback-exact
```

Use the earlier matching application and configuration for an exact rollback. Inspect jobs, reports, image IDs, maps and retained files before resuming. Verify archive copies against the independent manifest. Review roots and grants again. Do not rebind a changed location by name. Keep the only copy of archived media out of all trials.
