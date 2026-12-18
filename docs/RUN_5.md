# Run 5 | Integration, offline packaging and handoff (0.5.0)

**Current status:** [Post-Run-5 open-ended audit (0.5.1)](OPEN_ENDED_AUDIT.md). Historical results below remain revision-specific.

**Release decision:** development bundle only. Neither C nor D+ has a qualified
live USB adapter. No physical source access, production installer or operator
release is approved. The five development runs do not establish that the 44
functions work on the real server. [Full audit](RELEASE_AUDIT.md).

## New operator controls

Settings → Live USB activation → Request live USB access → Save activation setting.
The preference is persistent, and can be turned off in the same screen. An
activation request is not actual activation. The screen lists adapter, ownership,
read-only protection and destination qualification separately. If a check cannot
be established, live USB stays disabled, even with the box checked. The setting
does not make the device read-only, approve a drive or change TrueNAS. Demo sources
remain disposable fixtures. Changing access method or restoring state resets the
request and requires fresh source and destination approval.

Settings → Diagnostics and support shows fixed remediation codes, dependency
presence, authorized/available destinations, pending reviews and job counts.
Download redacted diagnostics exports only allowlisted fields, not private paths,
credentials, device IDs, filenames, reports or raw logs. An expired session must
sign in again. Real tool versions and hashes are in the package inventory.

## Retention and portability

The app never automatically deletes original media, previous outputs, incomplete
work or maps. Completed fixture images and maps are protected by permissions and
recorded checksums, not a hardware write blocker or a ZFS immutable dataset.
An administrator or another sufficiently privileged program could still change
them. Protect archived datasets with independent backup and snapshots.

Local administrator CLI, with the service stopped and the private state directory
owned by the runtime user (0700):

```sh
python -m xel_importer --state /private/state backup --to /protected/new-backup
python -m xel_importer --state /private/restored restore --from-backup /protected/new-backup
python -m xel_importer --state /private/restored review-root --id approved-root
python -m xel_importer --state /private/restored switch-mode --from-mode C --to-mode D+ --backup-to /protected/before-switch
```

Backup is metadata only: settings, registry, reports, image/map references,
history and job state. It contains sensitive password hashes and metadata, not
TLS keys, SMB secrets or archive bytes. Store it privately, apart from the
application state. No browser sessions or once-only grants are retained.
The backup manifest checks the database size and SHA-256; it is not a signature.
Restore only trusted backups into an empty directory; never replace the existing
state. Restore verifies database consistency, upgrades a staged copy, holds
unfinished work, invalidates remembered allows and requires existing destination
identity review. It does not remap paths or inode identities on another host.
A new mount or replaced folder cannot silently inherit old references.
An archive backup must be performed separately, including images, maps and
partial outputs.

For rollback, retain the previous image and a stopped pre-upgrade backup. Restore
to a new empty directory using `restore --rollback-exact` with the current
maintenance tool, then use the matching older runtime and review permissions
before use. The automated test validates schema 5 rollback, not deployment of an
older VM or TrueNAS version. Keep the failed upgraded state and all archive
outputs. Do not copy a live SQLite database by hand.

## Packaging and deployment

The [standalone developer guide](../deployment/standalone/README.md) describes the
OCI bundle, image ID, checksums, bundled engines and dependency/license evidence.
C configuration and D+ disabled prototype have separate checksummed companion
archives. They are **not installers**. The demo template is loopback-only and
does not pass through devices. A guest operating system/container runtime is a
prerequisite, not a bundled VM appliance. No runtime network downloads or
individual recovery-command installations are needed in the OCI runtime.

For a disposable demo only, prepare a service-owned private state mount and a
trusted local HTTPS certificate/key for 127.0.0.1 in the mounted TLS directory.
Use the demo compose template, substitute those paths and use the exact loaded
image tag; initialize once with `docker compose run --rm web init --demo`,
then `docker compose up`. Do not attach real media. Stop with
`docker compose stop`; preserve state and all output. No automatic application
upgrade or source activation occurs.

C ↔ D+ is a stopped local state migration, never a live controller handover.
A local exclusive lock rejects two services sharing one state directory. It does
not prove cross-host exclusivity, port ownership or a controller reset. Both
methods remain blocked pending actual physical validation.

## Evidence and outstanding gates

- Regression suite: Python tests, actual browser test on GitHub Actions,
  standalone real-tool checks and separate clean reload. See the workflow for
  results on the exact commit; passing synthetic tests is not a physical result.
- Lifecycle smoke: trusted HTTPS, completed fixture image and map, stopped backup,
  clean restore, root revalidation, report continuity, refusal of concurrent
  migration, C to D+ to C state transitions, and failed manual activation gates.
- Native bundled engines: actual ddrescue map continuation on a disposable
  descriptor, real TSK and PhotoRec worker on digest-approved FAT fixture only.
  No arbitrary image or physical-drive native worker is enabled.
- The full offline C guest, D+ host helper, actual arbitrary filesystem support,
  hotplug/read-only ordering, physical error and removal handling, actual
  SMB/ZFS retention and quota tests, older runtime rollback, sustained load and
  the operator hardware tests remain open. No signed SBOM, complete license
  compliance audit or reproducible OS snapshot is claimed.

**Do not use the 12 TB originals.** The next engineering milestone is a fully
implemented and qualified C source adapter, not a manual override.
