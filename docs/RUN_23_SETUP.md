# Run 23 | Installation and recovery on disposable systems

For the new managed Option C package, use [Install Xel on TrueNAS](TRUENAS.md). The manual steps below apply to earlier packages only.

Use the exact source revision and matching development archive, inventory, checksum, manifest and configuration companions listed in the [qualification record](evidence/run23/release.md). Never mix revisions. Keep the prior archive, matching configuration and a verified pre-upgrade backup. Do not use original devices.

## Two drives on separate ports

Use the [Run 23 receipt](evidence/run23/receipt-cd90b59.json) only with its matching companions. The [software decision](evidence/run23/release.md) records which parts of setup were tested. These instructions assume an isolated lab with disposable data.

* **C, virtual machine.** Use two ports belonging to the USB controller assigned to this guest. Include both ports in the guest policy. Keep automount off. The guest service issues an independent read permission for each drive. It owns `profile.json` and `profile-2.json`. Never duplicate these files by hand.
* **D+, container.** Install the matching disabled host helper and port policy. Enable it from the administrator's settings when ready. Each drive gets its own slot. Keep device access out of the web container.
* **Both methods.** Exclude the operating system, application and storage disks. Confirm the two approved port labels, a different output folder per drive, free space and permission to save there. Use a single method at a time. No dock is needed. If a drive disappears, return the original one and check its job in History. An unresolved release requires independent clearance. Never use a fresh permission to bypass a hold.

## Plan space for large transfers

Allow private writable space for the index, queue, reports and backup as well as enough space on the share for the selected data and temporary files. The browser only displays a page at a time. An incomplete listing, expired review or interrupted transfer needs attention before you rely on the results. Do not clear the state directory to make room. Preserve the prior installation and the independent archive backup.

For a first disposable trial, compare a known file on each drive with the copy. Then check the selected folder and exclusions in the job report. If the source returns after an interruption, wait for the identity and output checks. A stop request or permission withdrawal must keep the original job stopped.

## Offline service

1. Prepare an isolated Linux amd64 system, Docker Engine with Compose v2, Python, a certificate trusted by the lab client, a private persistent state directory and a scoped writable test CIFS share. Keep the host, kernel, USB policy and CIFS setup separate from the offline app image. A C guest requires an isolated controller for actual USB. D+ requires the separately packaged disabled helper and approved ports. The service smoke test uses neither.
2. Check the trusted manifest digest independently, verify the archive with `deployment/standalone/bundle_metadata.py verify`, then use the [guest installation commands](INSTALL_0_10.md#2-transfer-and-verify) with `--mode C` or `--mode D+`. Use a new output file. The installer loads locally, verifies the image ID and creates an unprivileged web service with no device mapping. Keep D+ off while checking setup. The original guide describes the older C package.
3. Initialize the local account only for new state, grant the exact test share, start with pulls disabled, sign in over HTTPS and open **Setup guide**. Check accounts, destination, CPU and memory read-back, tool fingerprints, available state space and the sample result. Unverified physical protection must remain blocked. A clean service login does not authorize hardware access. See the [isolated browser trials](evidence/run23/README.md) for the separate acquisition profiles.

### Clean setup for the private test LAN

Use the [installation trials](evidence/run23/installation-cd90b59.json) for the scope of the tests. Keep the web process at UID 10001, with the read-only container filesystem, all capabilities dropped and no device mapping. Give the profile only the reviewed socket paths. The default generated file is device-free. The tested host and guest adapters require separate configuration and fail closed when no review is available.

On an empty installation, run the following in the directory containing the generated Compose file. Substitute the actual approved SMB export. Enter passwords at the prompts. Keep the operator and administrator accounts separate.

```sh
docker compose -f install.json run --rm --no-deps web create-user --username operator
docker compose -f install.json run --rm --no-deps web create-user --username administrator
docker compose -f install.json run --rm --no-deps web set-admin --username administrator
docker compose -f install.json run --rm --no-deps web grant-share --id archive --label "Test archive" --mount /archive --source //test-server/archive
docker compose -f install.json up -d --no-build --pull never
```

These are the default service paths. A mounted import profile must have the same absolute destination path, share source, operator and root ID on each side. The clean test uses a generated mount path and root ID `root` throughout. Do not combine a profile with the default path unless those values agree.

Open the HTTPS origin without a certificate warning. Before approval, check that the destination is blocked. Request the exact folder and use the administrator account to approve only that root. Repeat the setup guide. Check all six steps, including the resource limits and the tool identities. D+ starts disabled. Confirm that only the administrator can change this setting. A missing read-only observation, changed port or unavailable inventory must not become a usable source. An unknown SMART result cannot establish drive health.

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
