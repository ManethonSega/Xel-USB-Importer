# Xel USB Importer 0.10.0 development guest installation

**Not a hardware-qualified TrueNAS appliance. Do not connect any original storage.** This package installs the device-free C-mode service in an existing compatible amd64 Linux guest with Docker Engine and Compose v2 already installed. No bootable Linux VM image, TrueNAS host installer, kernel/hypervisor installation or D+ helper is included. The app runtime and engines are contained in the OCI archive; no runtime package downloads. Keep original devices disconnected and use disposable fixtures only. D+ remains validation-only.

## 1. Prepare the guest and storage

Using [TrueNAS 25.10 VM devices](https://www.truenas.com/docs/scale/25.10/scaletutorials/virtualmachines/addmanagevmdevicesscale/), create a Linux VM on the dedicated apps SSD dataset (not the TrueNAS boot SSD). Follow the [VM reference](https://cdn.truenas.com/docs/scale/25.10/scaleuireference/virtualmachinesscreens/). Prepare Debian-compatible Linux, Docker Compose, Python 3 and OpenSSL before disconnecting internet. Do not install anything on the TrueNAS host. VM-controller passthrough requires independent IOMMU/ownership and read-only qualification; **leave it disconnected** for this development release. C's guest inventory is metadata only. D+ is not an installable physical acquisition alternative.

Create a separate dataset/share on the RAIDZ2 pool with a dedicated scoped SMB account, limited by TrueNAS ACL to the intended archive. Mount it inside the guest using OS-managed credentials (root-private file, no passwords on commands or in the app). Configure an appropriately mapped UID/GID 10001, restrictive mount modes, and exact writable CIFS mountpoint. Confirm the share is actually mounted, not a local fallback. The installer will reject a normal directory. Never share the boot pool or unrestricted pool root. State/archives require independent backups; RAIDZ2 redundancy is not backup.

Create a fresh private directory for state (UID/GID 10001, mode 0700) outside the archive. Keep a separate TLS directory traversable by UID 10001, containing a trusted LAN certificate `server.pem`, matching private key `server.key` (owned by UID 10001, mode 0600), and trust anchor `ca.pem`. Install the CA on operator computers/phones and verify the certificate's SAN and expiry. Do not click through trust errors. The certificate check only proves the specified local trust chain/name, not browser trust or revocation status.

## 2. Transfer and verify

Download **all** companion files from the same matching CI artifact. Verify the manifest hash against a trusted independent record before extracting any companion; a checksum from the same untrusted download is not authenticity. The archive's exact SHA-256, image ID, base digest, OS/Python inventory and config hashes are in the manifest. The inventory includes a CycloneDX component list and installed licensing evidence is inside the runtime. No independent signature or vulnerability clearance is claimed.

Extract the C config companion into a fresh path. Run these commands **inside the guest only** (paths/IP are examples; use your actual private interface and certificate SAN):

```sh
python3 deployment/standalone/bundle_metadata.py verify /transfer/xel-dev-linux-amd64.tar
sudo python3 deployment/standalone/guest_install.py \
  --bundle /transfer/xel-dev-linux-amd64.tar \
  --state /srv/xel-state --tls /srv/xel-tls --archive /mnt/xel-archive \
  --origin https://192.168.10.20:8765 --cpu 2 --ram 4 \
  --output /srv/xel-install/install.json
```

If the origin uses a local DNS hostname, supply `--bind-ip` with the actual private IPv4 address of the guest. The installer does not perform DNS lookups, and does not permit wildcard or public interface publication.

The configuration uses no privileged container, device passthrough, broad `/dev`, Docker socket or network pull. It binds only the selected share/state/TLS directories; image ID verified before a digest-derived local tag is created. Keep the local Docker administrator trusted; check the tag's ID against the manifest before every start/update. Use the same Compose project directory and configuration for all commands. Stop the service and wait until the worker has released resources before every maintenance operation.

```sh
cd /srv/xel-install
sudo docker compose -f install.json run --rm --no-deps web init --username xel
# Use exact CIFS source from guest mountinfo, not the example:
sudo docker compose -f install.json run --rm --no-deps web grant-share \
  --id archive --label 'Xel archive' --mount /archive --source //nas/xel-archive --user xel
sudo docker compose -f install.json up -d --no-build --pull never
```

Open the indicated HTTPS origin, sign in, and select Setup guide. Review each step including account, actual share, capacity, diagnostic tool fingerprints and CPU/RAM. A completed sample is not a physical read-only proof. The app's CPU/RAM requests do not set kernel ceilings; use stopped-service `resource-envelope` and independently review the Compose override, restart and verify kernel read-back. The setup walkthrough is not an automatic TrueNAS administrator.

For a disposable isolated lab only, use `--loopback-lab --origin https://127.0.0.1:8765` without `--archive`; the container has network mode none and no published port. Use `docker compose exec` for lab HTTPS checks. Demo mode is a separate disposable fixture environment, not this C installation.

## 3. Maintenance and retention

```sh
sudo docker compose -f install.json stop
# No --volumes, no prune, no removal of bind mounts/state/archive.
sudo docker compose -f install.json down
```

State and archive are retained. Before upgrade or migration, use a separate **private** maintenance bind directory (UID 10001, mode 0700), explicitly mounted into a stopped one-shot container, for `backup --to /maintenance/backup-0.10`. Never place a backup under application state. Use an independently verified matching older runtime for rollback, `restore --from-backup /maintenance/backup-0.10 --rollback-exact` into an empty state bind. For upgrade restores omit rollback-exact. No SMB mount credentials or browser session are carried over; re-provision host mount credentials separately, review roots and source approvals. DB contains sensitive account hashes and paths, not archive payloads.

For each authorized root, while stopped, use `archive-manifest --root archive --to /maintenance/archive.json` in the same one-shot service context. This reads registered image/map files, verifies stored digest/chunk/map evidence, records full SHA-256 even where no prior digest existed, and records uninitialized images separately. Keep the manifest private and independently authenticated with the backup. Copy archive data separately (with your normal verified backup tooling); use `verify-archive-copy --manifest /maintenance/archive.json --copy-root /copied-archive` in a one-shot service with a separate read-only copy mount. This checks only manifest-listed image and map bytes, not imported trees, reports exported outside the database, unlisted data, completeness of readable sectors, cache-bypassing or ZFS on-disk integrity. Do not trust a copied name/inode: copied bytes do not rebind image records. Retain the original mounted dataset as the intended reference; root review and each job's identity checks still apply. New copies may need explicit saved-image registration. Missing/mismatched bytes fail without deleting or modifying files.

For a real ZFS archive additionally use independent backup, periodic scrub and deliberate snapshot/hold policy. Metadata backup does not provide any of those. Do not move between C and D+ on physical media: the old stopped, local mode-transition rehearsal is not a proven controller/helper handoff.

## 4. Qualification limits

The automated test exercises the actual OCI package, checks TLS via a local CA, login on a clean isolated guest, restart and uninstall retention, and checks configuration with no external network. TrueNAS VM creation, USB protection, real hardware C/D+ and target ACL/ZFS behavior remain blocked and require developer work and then Run 11 disposable qualification. Not ready for Xel's irreplaceable archive.
