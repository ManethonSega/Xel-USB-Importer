# Developer deployment foundations

These examples prepare the structure for future C and D+ releases. They have not been installed on TrueNAS. The current 0.13.0 development bundle still does not support original drives. See [current audit](../docs/RUN_13_AUDIT.md) and [exact verification](../docs/evidence/run13/README.md).

## Local development

Use Linux with Python 3.12. The tested packages are pinned in `requirements.lock` and `requirements-test.lock`. Acquisition of the offline wheelhouse takes place while internet is available. The standalone OCI build bundles the Python/runtime and matching engine packages. The app itself fetches nothing.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.lock
.venv/bin/python -m xel_importer --state "$PWD/run-state" init --demo
.venv/bin/python -m xel_importer --state "$PWD/run-state" serve
```

Open http://127.0.0.1:8765 on the development machine. The initialization prompt sets the only local password. No default password is installed. The demo creates a private synthetic archive under the state directory. Physical-device testing must wait for an implemented, qualified adapter.

For an offline developer install with a previously downloaded compatible wheelhouse, replace the pip command with:

```bash
.venv/bin/python -m pip install --no-index --find-links wheelhouse -r requirements-test.lock
```

## Option C

The VM is the main target. On the final Lenovo, use TrueNAS 25.10's Virtual Machines device configuration to assign a dedicated PCI USB controller only after validating IOMMU isolation and reset behavior. See [VM device setup](https://www.truenas.com/docs/scale/25.10/scaletutorials/virtualmachines/addmanagevmdevicesscale/) and [network bridge setup](https://www.truenas.com/docs/scale/25.10/scaletutorials/network/interfaces/settingupbridge/). Record the physical sockets and controller group. Do not assign a controller that shares the boot or pool controller, keyboard or host management dependencies. Allocate 4 virtual CPUs and 8 GiB for initial tests, then measure.

Use a minimal Linux guest without a desktop automounter. Verify udisks and other automatic mounts are absent or disabled before adding the controller or connecting test media. The run-one `c/inventory.py --watch` only observes mass-storage interface candidates via sysfs polling; it never opens or mounts a disk. It is not authoritative, cannot detect all rapid swaps and does not approve any source. Run 2 adds `c/udev_inventory.py` for diagnostic startup enumeration and udev monitor events. It reports candidate disk/partition changes, USB identity hints and removal events without opening or mounting devices. The actual block identity, read-only protection and driver qualification are still required before connecting it to the worker.

Create a non-administrator TrueNAS SMB identity and grant it access to approved archive datasets. Configure an exact guest mountpoint such as `/mnt/xel-archive`. Keep the CIFS credential in a guest root-owned mode-0600 file outside application state, use supported SMB3 settings and confirm the share is mounted. Do not give the app shell or admin credentials. Using an unprivileged service account, initialize a non-demo user and then register the verified mount (example paths and account are placeholders).

```bash
python3 -m xel_importer --state /var/lib/xel-importer init
python3 -m xel_importer --state /var/lib/xel-importer grant-share \
  --id archive --label 'Personal archive' --mount /mnt/xel-archive --source //nas/archive
```

The real root check compares the actual Linux mount ID, exact mountpoint, CIFS type, source and read-write mount flag. An administrator should test ACLs with disposable data and record evidence. Do not place a fallback directory under the boot disk. The service template has PrivateDevices enabled because it exposes only management and approved destination browsing at this stage. The Run 2 source reader prototype (`xel_importer/source_tree.py`) refuses an unqualified or non-read-only mount and uses descriptor-relative traversal. It is not connected to physical devices. Future source workers need a separate qualified read-only hardware interface. The synthetic file engine may write only to demo roots, not SMB roots.

## Local HTTPS

Choose an internal DNS name, for example importer.home.arpa, and configure local DNS. Generate a private CA on a trusted administration machine, keep its signing key offline, generate a leaf key and CSR for the VM, sign with a subject alternative name matching the hostname, and install only the leaf certificate and key in the guest. Restrict key access to the service account. Import the CA certificate into the authorized clients' trust stores (including mobile devices) and verify the hostname and expiry. Renew the leaf before expiry. The test script demonstrates generation and verified TLS using temporary test files only.

Serve the UI with the certificate and key, as in the `c/xel-importer.service.example` template. App mode C requires HTTPS. The sole HTTP exception is a loopback-only synthetic development server.

## Option D+

**Run 13 update:** [Restricted static sidecar candidate](dplus/README.md) implements a bounded read path through a single preprotected mapping, verified in a disposable OCI loop lab. Automatic USB assignment and pre-mount protection on TrueNAS remain unresolved. The default installation is still device-free. Historical probe details follow.

The custom app scaffold deliberately exposes no devices, broad capabilities, Docker socket or host device directories. It refers to the current offline development image. Do not install it yet. The experiment in `dplus/fd_probe.py` passes only a sealed synthetic memfd through a private socketpair. The receiver can seek and cannot write; the controlled child must be stopped before releasing its descriptor. The separate `ddrescue_probe.py` tests actual GNU ddrescue if installed.

A later qualified D+ deployment must establish restricted dynamic device access with verified host USB origin and drive identity. See [Docker dynamic device documentation](https://docs.docker.com/reference/cli/docker/container/run/#using-dynamically-created-devices---device-cgroup-rule). Avoid broad device allow rules. The descriptor probe does not establish that the real TrueNAS helper can grant safe raw-disk access. If D+ cannot meet these conditions, leave it unavailable and keep the open requirements in the register.

## Run 3 standalone package and image tools

See [standalone build and offline release gate](standalone/README.md) and [Run 3 evidence](../docs/RUN_3.md). The web service includes a synthetic image and recovery worker. The separate tool CLI contracts and disposable qualification script are not connected to physical media. Neither C nor D+ has passed production source protection. Real bundled tools are qualified only on disposable fixtures.

## Continuous standalone qualification

[Packaging checkpoint](../docs/PACKAGING_CHECKPOINT.md) and [standalone workflow](../.github/workflows/standalone.yml). Build/test/export/reload the same native-tool package for every development change. This is separate from the C and D+ hardware acceptance gates. No installation or hardware test is requested from Xel yet.


## Run 4 job queue and resource ceilings

The shared scheduler admits two jobs by default, at most one deep extraction scan, and one job per physical device. A queued job is held after an application restart; review it, reapprove the source and resume or restart into a new folder. One-time grants are consumed by a single source lease, so a second job may need another explicit approval; reliable remembered grants are suitable when the operator wants queued tasks on that source.

The C service and C/D+ compose examples define an illustrative 2 CPU / 4 GiB **aggregate** ceiling for the entire web process and descendants. Only the observed kernel limits are reported enforced. Change the administrator-managed cgroup/container configuration when requested CPU or RAM differs; never grant a web app host cgroup write access. Deep-scan slots, admission limits and managed file-copy rate are handled by the app. Queue priority is not OS nice/I/O scheduling. Host limits and helper overhead must be qualified on TrueNAS separately.


## Run 6 protected-source candidate (0.6.0)

Read [the Run 6 authority and threat model](../docs/RUN_6_ARCHITECTURE.md) before any lab configuration. Option C now integrates real Linux metadata inventory and kernel events under an administrator-selected root-owned guest policy. The guest web service stays unprivileged with PrivateDevices; it **does not acquire physical sectors**. A candidate's read-only sysfs hint is not protection proof or safe removal. The internal source-only descriptor/lease primitive is not reachable from HTTP and requires actual isolated-worker integration. No physical mounts, replay, repair, automatic permission widening or disk writes. Keep both production modes disabled until real hardware qualification. The new policy and preflight scripts are included in offline configuration packages.
