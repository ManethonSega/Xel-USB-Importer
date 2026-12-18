# Run 1 checkpoint · Foundation and access prototypes
[Project home](../README.md) · [Plan](FIVE_RUNS.md#run-1) · [Requirement register](REQUIREMENTS.md#run-1)

**Date** · 18 December 2026  
**Version** · 0.1.0 development foundation  
**Disposition** · Software foundation available for Run 2. Live USB and both hardware qualification paths remain disabled. This is a developer checkpoint. The first operator test session remains after Run 5.

## Delivered components

| Component | Location | What runs |
| :-- | :-- | :-- |
| Local web application | `xel_importer/app.py`, `static/` | Login, setup checks, approved folder browser and creation, access requests, synthetic test, recent job states |
| Identity and state | `auth.py`, `db.py` | Salted scrypt password hashes, hashed expiring session tokens, SQLite migrations, one service per state, interrupted state recovery |
| Storage boundary | `storage.py` | Installer-granted roots, descriptor-relative traversal, no symlinks or nested mounts, recheck grant and exact CIFS mount identity |
| Synthetic USB adapter | `devices.py` | Fixed in-memory bytes, new connection IDs, approved ports, deny system disks, single-use read leases, revocation |
| C prototype | `deployment/c/` | Read-only USB interface inventory and polling observer; proposed guest configuration |
| D+ prototype | `deployment/dplus/` | Narrow fixture-only descriptor transfer and worker shutdown experiment; disabled app deployment scaffold |
| Dependency pins | `requirements*.lock` | Exact Python 3.12 versions matched against installed dependency metadata; offline wheels to bundle in Run 5 |
| Tests | `tests/` | Automated local access checks and HTTPS integration; browser and physical checks require available environment |

No original media was mounted, opened, read, written or formatted. No TrueNAS configuration was changed.

## Run 1 requirements and evidence

| ID | Current result | Remaining work |
| :-- | :-- | :-- |
| F01 | Local HTTP assets and real HTTPS request path passed. CSP restricts app resources to same origin. | Full desktop/mobile interaction and disconnected-network install, bundled wheels and engines. |
| F02 | Authenticated setup endpoint detects missing share and tool binaries, DB schema, visible CPU and RAM; synthetic sample creates a file and manifest. | Browser interaction, tool version checks, actual write permission probe and hardware-aware wizard. |
| F03 | Password, session expiry, logout, CSRF origin and host checks passed; secure session cookie tested over HTTPS. | Client certificate trust onboarding and real TrueNAS grant/revocation. |
| F04 | Nested folder creation, Unicode, hidden roots, symlink/parent escapes, missing mounts and simulated read-only/wrong SMB source passed. | Validate actual SMB ACLs, mount disconnect/reconnect, directory rename races and long-path/metadata behavior on final destination. |
| F07 | Synthetic boot/pool exclusion, unapproved ports, stale connection IDs and arbitrary device paths denied. Browser accepts no device path. | Physical device provenance and authoritative exclusion of every internal disk. |
| F32 | Candidate inventory and remove/reinsert observer passed against synthetic sysfs. Guest template present. | TrueNAS controller isolation, USB events and read-only worker access on final hardware. |
| F33 | Linux SCM_RIGHTS transfer of a sealed read-only memfd; seeking and revocation by stopping the controlled child passed. | Actual ddrescue descriptor and map tests, real hotplug, permission boundary and reliable physical revocation. |
| F36 | Separate root grants, source approvals and port policy demonstrated on fixtures. | Verify real TrueNAS rights independently of USB trust and at job start/resume. |
| F43 | Real C/D+ adapters explicitly disabled; synthetic test unavailable in those modes; missing target denied. | Saved-image operation while physical source service is unavailable (Run 3), full integration. |

All nine have implementation or feasibility evidence. None is claimed hardware-qualified. Requirement register remains open where acceptance requires additional work.

## Reproduce the development checks

From the checkout on Linux with Python 3.12 and all locked packages already installed:

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall -q xel_importer deployment tests
node --check xel_importer/static/app.js
python3 deployment/dplus/fd_probe.py
python3 deployment/c/inventory.py
PYTHONPATH=. python3 tests/browser_smoke.py --https-only
```

The optional browser test is `PYTHONPATH=. python3 tests/browser_smoke.py`. It requires Playwright and a working local Chromium (set `CHROMIUM` to its executable). The browser fixture uses a temporary development certificate; the separate HTTPS test verifies the certificate chain and Secure cookie with an explicitly trusted CA. Use the private CA installation in real deployments instead of bypassing certificate errors.

The optional real-tool probe is `python3 deployment/dplus/ddrescue_probe.py`. It uses a sealed synthetic file descriptor and temporary image/map. Exit 2 means the required program is unavailable. Actual USB access is never enabled by a probe result.

### Evidence from this environment

- Linux x86-64, Python 3.12.16; FastAPI 0.141.1, Starlette 1.6.0, Uvicorn 0.52.1. Runtime, test and browser pin sets matched installed package requirements.
- 16 automated tests completed successfully, including synthetic manifest comparison and startup interruption recovery. API-level assets test and real HTTPS trust/cookie check passed.
- Sealed descriptor experiment passed, including seeking in a child, denied write, and child termination after the parent closed its descriptor. No persistent privileged service or physical device permission was granted.
- Chromium launcher existed but its browser executable was missing. Desktop and mobile browser smoke test is blocked here. JavaScript syntax checked.
- GNU ddrescue, physical USB sysfs and container runtime unavailable. ddrescue probe exited 2. Network namespace isolation was unavailable. No offline clean-install, physical hotplug or SMB end-to-end conclusion can be drawn.

## Design assumptions and boundaries

Single local operator. The installer configures the service identity and roots. State directory is private (0700), the service runs unprivileged, and secrets are never included in the repository. Authentication's temporary in-process rate limit is local development protection; persistence, stronger abuse resistance and credential management need release review. Login uses CSRF-protected same-origin requests. No external web assets.

The root check pins the exact open directory and uses Linux mount IDs with the configured CIFS source. For local demo roots a device/inode check also prevents replacing the selected root. A read-only SMB mount or unmounted share fails closed. Listing is scoped, and folder creation is authoritative at syscall time. `writable_hint` is informational and cannot establish effective SMB write permission. Run 2 must revalidate during long transfers, use exclusive publication, and address races with external renames or ACL changes.

The synthetic setup test is intentionally a small synchronous sample, not the production copy engine. It writes one uniquely named fixture file, verifies its read-back digest, and records the result. Run 2 implements complete tree import and durable resumption. Run 4 implements real background execution and multi-job resource enforcement.

The D+ experiment proves descriptor transfer and process ownership only. A descriptor passed to a child remains valid after the parent closes it; revocation demands terminating or coordinating every holder. The experiment is not a hardware authorization mechanism. Never grant a privileged container, blanket raw disk permissions, or arbitrary path access.

One mode per process. Changing a setting cannot enable physical operations. No service is installed on TrueNAS by this checkpoint.

## Run 2 handoff

Use database migrations, `storage.directory`, the connection-based adapter contract and persistent manifest/event tables. Keep real source operations disabled until the selected method can demonstrate read-only access. Build udev-backed discovery, identity checks and filesystem handling against fixtures, then implement the streaming copy worker with independent destination verification. Keep C and D+ qualification results separate. Hardware tests may remain pending until Run 5 and must become explicit release limitations.
