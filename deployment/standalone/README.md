# Standalone offline package and continuous qualification

## Run 23 development package

Use only the exact manifest and matching configuration files. Keep the prior archive, stopped state backup and matching helper configuration together. Treat the older version limits below as historical. The current reader accepts offsets above 4 TiB and scans large saved Xel images in sections. Resource, verification, format and output limits remain.

Check the hashes of both source sets in /opt/xel-importer/media-source against SHA256SUMS and NTFS-SHA256SUMS. The image includes source, licenses and build scripts for the two preview tools and the recovery tools. TestDisk and PhotoRec include the NTFS library. The runtime has no need for the separate ntfs-3g mount command. Keep the web service unprivileged with no devices. A dedicated C guest must provide a complete mount and swap inventory. Unknown swap paths block discovery. A separate verified authority remains mandatory.

A mounted file import can automatically continue across multiple volumes after a qualifying interruption. Never restart a different disk on an old grant. Review changed or revoked access and retain all unconfirmed work. Switch methods only with stopped workers, confirmed release, a verified backup and a fresh destination and port check.

## Earlier package records

The final operator package includes the application, Python runtime and locked
Python dependencies, bundled web assets, GNU ddrescue, The Sleuth Kit (mmls,
fls, icat), TestDisk, PhotoRec and their OS libraries. TrueNAS supplies the
container/VM runtime and the authorized storage mount, not the recovery commands.
No separate tool installation, Internet connection or runtime package download
is part of the application workflow.

## Automated checks on every change

The [GitHub Actions workflow](../../.github/workflows/standalone.yml) runs for
pushes, pull requests and manually dispatched runs. It is a required development
gate, not an automatic release or live installation.

1. Install locked developer dependencies and the matching Playwright Chromium.
   Exercise all regression/API tests and the real desktop/mobile browser flow.
2. Resolve the Linux amd64 base image to an immutable digest for that build.
   Fetch only pinned Python wheels at build time, record their SHA-256 digests,
   and install those wheels without a network during the image build. Install
   the six real executables and their OS dependencies at build time. Test the
   actual OCI image without runtime pulls, external network connectivity,
   host filesystems, controller passthrough or elevated capabilities.
3. Execute GNU ddrescue on a disposable disk fixture using a bounded first
   acquisition and the same map for continuation. Compare all bytes and
   coverage. Execute mmls, fls and icat to locate a real FAT16 partition and
   extract allocated and deleted fixture bytes. Execute PhotoRec to recover
   and compare a known unallocated PNG. Execute TestDisk's version-only command
   (repair is not an allowed app feature). Recompare the original image bytes.
   All missing tools, incorrect bytes and failed invocations fail this gate.
4. Measure the actual aggregate cgroup v2 2-CPU and 4-GiB ceilings under a three-process CPU/memory load. Check the charged memory increase rather than intentionally causing OOM. Start the installed application over trusted loopback HTTPS as the non-root
   runtime user; exercise registration, login/session security, file import,
   whole fixture acquisition, detached tree extraction, metadata recovery,
   signature recovery, checksum comparison, two scheduled images, report export, resource settings and sign-out. This remains a
   synthetic app workflow; actual native tools run in the separate tool test and the known-digest fixture
   recovery worker. They are not exposed as a real-media worker until qualified.
   The lifecycle test also checks stopped-service backup, restore, activation gates, and mode switching.
5. Export the image and handoff configuration only when the image checks pass.
   A separate fresh runner verifies hashes, loads that exact image ID and
   repeats both native and application checks with networking disabled. Both
   regression and build jobs must pass before this reload job is eligible.

The workflow upload is named **unqualified-development-bundle** because even
passing software and packaging checks do not qualify physical hardware. All
fixtures, credentials, certificates, and logs in CI are disposable and generated
for the test; no user files or production credentials are used.

## Developer commands

From the repository root on a Linux builder with Docker and BuildKit:

```sh
sh deployment/standalone/build_bundle.sh dist/xel-dev-linux-amd64.tar
```

This creates matching files:
- `xel-dev-linux-amd64.tar`: self-contained OCI image archive.
- `xel-dev-linux-amd64.tar.sha256`: checksum of the image archive.
- `xel-dev-linux-amd64.tar.inventory.txt`: exact installed OS/Python package
  versions, wheel hashes and native executable hashes.
- `xel-dev-linux-amd64.tar.config.tar.gz`: non-secret C guest/D+ deployment
  templates and guidance, never active host configuration.
- `xel-dev-linux-amd64.tar.c-config.tar.gz`: separate C development scaffold.
- `xel-dev-linux-amd64.tar.dplus-disabled.tar.gz`: disabled D+ prototype and evidence probes.
- `xel-dev-linux-amd64.tar.manifest.json`: image ID, source revision, pinned
  base digest, target architecture and checksums of the archive and companions.

The script refuses to overwrite a prior artifact and does not export if testing
fails. A second clean development runner can perform the same reload test:

```sh
sh deployment/standalone/verify_bundle.sh dist/xel-dev-linux-amd64.tar
```

This refuses the reload check if the expected image already exists locally.
Only load trusted build artifacts: a checksum validates transport integrity,
not publisher identity. The package inventory is evidence of resolved versions,
not by itself a complete signed SBOM, reproducible OS snapshot or license audit.

The C and D+ compose examples specify a 2-CPU and 4-GiB aggregate web-service ceiling. The packaged test uses the same ceilings. The app reads observed cgroup limits; it does not grant itself access to change the cgroup or the Docker socket. CPU/RAM preferences differing from the observed ceilings are pending administrator configuration. The optional rate limit applies only to managed file-copy payload, not native engines. tzdata is included for offline timezone conversion.

The C and D+ compose examples use `pull_policy: never`, the runtime's existing
entrypoint, non-root user and private state mount. Both are validated as
configuration only; neither opens physical devices. TrueNAS host changes are
not authorized. Option C still needs a qualified guest with the necessary
runtime and a supported dedicated USB controller. Option D+ still needs its
qualified isolated helper. Do not install on Xel's server during development.

## Remaining release gate

- This environment lacks Docker/Podman and the recovery executables. The
  continuous build/reload/qualification must produce actual reported passing
  results on a suitable runner; simulated shell orchestration is not tool
  evidence. The source-checkout smoke supports an explicit developer-only
  `--allow-missing-tools` flag. The packaged gate never uses it.
- Run 5 must retain a tested base digest, native OS package/version lock and
  repo snapshot, comprehensive SBOM and applicable distribution notices;
  package the qualified VM/installation components, verify the artifact and
  rehearse offline install, upgrade and rollback. OCI packaging alone does
  not create a complete VM image.
- Integrate the actual bundled native tools with the authorized read-only
  hardware or saved-image workers. Validate real controller access, source
  protection, process revocation and SMB/ZFS semantics separately. Never
  silently substitute a fixture engine in a real operation.
- No live candidate is delivered before the relevant qualification gates pass.

## Run 5 status

See [Run 5](../../docs/RUN_5.md) for backup/restore, rollback, demo setup and the manual activation setting. The image includes installed dependency/license evidence in `/opt/xel-importer/licenses`; extract it for review if needed. No claim is made of a signed SBOM, full OS reproducibility, or legal distribution review. Both physical methods remain blocked.

## Current audit

See [0.5.1 audit](../../docs/OPEN_ENDED_AUDIT.md). The browser regression uploads a real screenshot gallery from the disposable HTTPS demo using `XEL_SCREENSHOTS=evidence/screenshots`. Images are documentation, not evidence of physical USB support.


## Run 6 package gate (0.6.0)

The build/reload gate additionally executes `qualify_c.py` against generated sysfs metadata and a temporary private DB, confirms identity invalidation and refusal of physical reads, and ships the C read-only preflight and example policy. The independent CI lab may create a **disposable read-only loop device** to check actual block ioctls; it is not a physical USB test. See [Run 6 authority](../../docs/RUN_6_ARCHITECTURE.md). No host device mount, root web service, broad capabilities or production helper permissions are added.

## Run 7 development-only native filesystem reader (0.7.0)

The native build stage compiles `xel-fs-reader` against the distribution TSK and seccomp libraries. Runtime includes the compiled reader, linked runtime libraries and a compressed generated corpus; compiler and disk formatters remain in the build stage. The no-network build and clean-reload gate runs `qualify_native.py`. The app's **Load real filesystem sample** action uses only the built-in known disposable FAT image, never uploaded or live media. No host device grants are added. See [Run 7](../../docs/RUN_7.md).

For destination authorization, stopped-service CLI `grant-share --id ... --label ... --mount ... --source ... --user ...` registers the exact pre-mounted CIFS root and optionally grants a single named operator. Omitting `--user` registers without granting. Existing installations must explicitly designate a local review administrator using `set-admin --username ...`; new `init` creates an administrator. `create-user --username ...` creates an ungranted operator. The independent administrator reviews requests and grants entire pre-registered roots, not arbitrary supplied paths. No SMB passwords are entered into the app. A TrueNAS administrator must provision the restricted service account, dataset ACL and mount credentials separately; no host configuration is performed by this package.

## 0.9.0 resource envelope and verified saved image development

The app's resource settings save requested ceilings, slots and copy rate. To apply CPU/RAM limits in a **reviewed compatible Linux container deployment**, stop the service and keep the private state directory. From the matching bundled runtime, as its state owner, execute:

```sh
python -m xel_importer --state /var/lib/xel-importer resource-envelope --admin-cpu 2 --admin-ram-gib 4
```

This prints a JSON Compose override, without changing anything. Choose administrator maxima within the assigned VM/container and preserve memory for TrueNAS/ZFS. Save the output privately, merge it with the matching base Compose template, validate the merged config, and apply through the supported installation method only after the service is stopped. On restart compare requested CPU/RAM against observed kernel limits in Settings; do not infer applied limits from the file alone. The override changes only CPU/RAM and maximum request settings, never device permissions. D+ and C physical access remain disabled. Run 10 must qualify the exact installer and beginner workflow.

A queued registration or matching checksum verification prepares a chunk manifest for eligible raw images above 128 MiB up to 4 TiB. The native parser reads only verified bytes through an inherited socket, no mutable descriptor. An image without a manifest or readable qualified filesystem remains geometry-only. The manifest is trusted private control-plane metadata; matching bytes do not imply original source coverage. No generic PhotoRec or physical acquisition qualification. See [Run 9 architecture](../../docs/RUN_9_ARCHITECTURE.md).


## 0.10.0 offline guest development installation

See [versioned setup, trust, storage and maintenance guide](../../docs/INSTALL_0_10.md). The runtime is standalone inside an existing prepared compatible Linux guest. Actual guest OS/Docker preparation, controller assignment and D+ deployment are not bundled or qualified.

## 0.12.0 guest authority

The C configuration archive includes a separate standard-library-only disposable guest authority and opt-in service template. See [Run 12 qualification scope](../../docs/RUN_12.md). The web image stays unprivileged, default installer does not start the authority and no TrueNAS device access has been qualified. Both the build and offline reload run the included authority unit suite.

## 0.13.0 D+ static helper candidate

The D+ companion retains the disabled filename (.dplus-disabled.tar.gz); the source and invalid examples are included for developer review. The device-free offline runtime checks the helper contract. Separate CI jobs additionally map an exact runner-created read-only loop into a nonroot OCI helper using the built and reloaded image. No arbitrary physical mapping or host modification is shipped. See [Run 13](../../docs/RUN_13.md) and [D+ scope](../dplus/README.md).

## 0.14.0 reviewed native import lab

The offline runtime includes the private independently reviewed broker and bounded parser adapter. The build and independent clean reload execute the Run 14 native multi-volume managed-copy qualifier and broker unit tests. The CIFS regression lab separately tests an actual disposable Linux block loop with C authority, distinct writer and verified copy. No new privileged/default configuration, physical job endpoint or real TrueNAS grant service ships. [Run 14](../../docs/RUN_14.md) · [Exact package evidence](../../docs/evidence/run14/README.md).

## 0.15.0 reviewed imaging lab

The standalone runtime bundles the private reviewed descriptor capture adapter and actual ddrescue qualification for generated sealed sources, same-device serialization, simulated media errors, retained map review and restart. The CIFS CI lab separately uses two actual disposable read-only Linux loops in one private queue with distinct supervisor/writer UIDs. Production web source access remains disabled, the 128 MiB lab bound is intentional and D+ arbitrary physical imaging is not qualified. The default configuration does not start a helper or map any device. [Run 15](../../docs/RUN_15.md) · [Exact package evidence](../../docs/evidence/run15/README.md).

## 0.16.0 upstream consolidation

See [Run 16](../../docs/RUN_16.md), [component and license register](../../docs/RUN_16_COMPONENTS.md), [test data](../../tests/data/dftt/README.md). Current Docker image default `xel-usb-importer:0.16.0-dev` in all three modes. Offline bundle test gate now executes sealed independent DFTT test images using actual installed upstream TSK, expects 11 byte-exact selected cases; records three FAT fragmentation diagnostic outcomes. Both original GPL archives remain intact in `tests/data/dftt` inside the build; the corpus ZIP digests are recorded in bundle inventory. No runtime network downloads and no original media. `XEL_REQUIRE_TOOL_MANIFEST=1` is set in packaged runtime: an executable missing/mismatched against manifest is refused before native execution. Keep root filesystem read-only. Physical access remains gated.

## 0.17.0 safety correction candidate

Default compose tag is now `xel-usb-importer:0.17.0-dev`. Build and independent
reload run `test_run17_publication` in the packaged runtime; API/authority
regressions run in the locked development CI. See [Run 17](../../docs/RUN_17.md)
and [required 17A](../../docs/RUN_17A.md). Do not use originals. Global settings
now require an admin; existing old installations without one should use
the existing local stopped-service `set-admin` command.


## Experimental repaired Unearth package (Run 20 adoption candidate)

The development build now acquires the exact `ManethonSega/Unearth` runtime at `eaf4ab743142a1eaf8ec89fc6771d4b51aae9210` using the digest-resolved Rust 1.89 Bookworm builder and locked Cargo dependencies. Offline compile, root-owned tool hash/revision manifest, Cargo.lock and available notices are included. No runtime download is allowed. The strict gate and independent reload run against the installed package with a checksum-pinned NIST archive and no network or elevated permissions.

The experimental feature remains disabled by default; only in an authorized disposable private guest set `XEL_EXPERIMENTAL_UNEARTH=1` and use the exact bounded recovery tmpfs from the generated guest or C/D+ template. Do not use shared PID namespaces, original USB media, or a production installation. Reference command-line arguments can be visible to guest-host administrators. The reference-backed positive result is distinct from the still-failing independent metadata-only benchmark. See [the full recovery procedure and remaining gates](../../docs/REPAIRED_UNEARTH_INTEGRATION.md#standalone-adoption-candidate-22-december-2026).
