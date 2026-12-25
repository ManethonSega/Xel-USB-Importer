# TrueNAS SCALE 22.12 disk-import source intake

This directory archives the exact upstream inputs selected by Run 22.5. The
files under `pristine/` are evidence and test inputs only. They are outside the
`xel_importer` package, are not copied into the current standalone runtime and
must not be imported by application code. Any Xel adaptation belongs in a
separate commit and must retain this archive unchanged.

## Pin and license

- Repository: `truenas/middleware`
- Revision: `15eae93aa50aa8e18944a791b41175121e150522`
- Release context: `TS-22.12.4.2`
- Package copyright record: `Files: *`, copyright 2016 William Grzybowski,
  `BSD-2-Clause`; `setup.py` declares BSD.
- `LICENSE` reproduces the applicable BSD-2-Clause conditions and disclaimer.
- Exact Git blob and SHA-256 identities are in `PROVENANCE.json` and enforced
  by `tests/test_run225_provenance.py`.

The two source files have no per-file header. The package-wide copyright file
is therefore retained beside them. Git history visible for these paths begins
with `dbe511ff0ad858a0229674a9a79af8fceaac3b5c` (22 February 2020,
`pool.import_disk for Linux`). No path-specific license override was found in
the pinned Debian copyright record. Release packaging still requires a full
license/source-obligation review for rsync and every other distributed tool.

## Upstream behavior captured by the controlled harness

| Upstream unit | Pinned behavior | Xel disposition for later adaptation |
| --- | --- | --- |
| `PoolService.import_disk` | Creates a device-derived temporary mount directory, enters kernel/mount contexts, invokes rsync, parses text progress, terminates then kills on abort, and removes the directory. | **Modified later.** Retain orchestration order; replace raw paths/global lock, permissive rsync arguments, text trust, fixed sleeps and direct destination copy with scoped plans, per-disk leases, fixed manifest, verified staging/publication and owned process-group cleanup. |
| `PoolService.import_disk_autodetect_fs_type` | Runs `blkid`, falls back to `file -s` for UFS, maps ext2/ext3 to ext2fs, NTFS and vfat, and returns `None` for unknown types. | **Classification adapted; runtime acquisition pending.** [`classify_probe`](../../xel_importer/volume_probe.py) retains explicit type normalization, but keeps ext2/ext3 distinct, requires FAT geometry evidence, and does not perform an unbounded path command or `file -s` fallback. It does not approve a driver or mount. |
| `is_mounted` | Compares one real path with `psutil.disk_partitions()` mountpoints. | **Replaced later.** Verify mount ID, namespace, backing mapping, flags and expected root before and after each operation. |
| `mount` | Translates msdosfs/vfat and ext2fs/ext2, appends FAT locale options and executes `mount`. | **Modified later.** Use a fixed driver/options allowlist, block-level read-only enforcement, generated private namespace and independent geometry/mapping checks. |
| `MountFsContextManager` | Mounts on entry and attempts `umount` on exit if the path appears mounted. | **Modified later.** Retain lifetime pattern; require exact identity cleanup, holder/process checks and quarantine when release is uncertain. |
| `import_disk_kernel_module_context_manager` | Linux no-op context. | **Omitted.** Xel will not load runtime filesystem modules from browser requests. |
| `import_disk_mount_fs_context_manager` | Wraps mount with `['ro']`. | **Modified later.** Add `nodev,nosuid,noexec`, non-propagation, fixed drivers and exact release proof. |
| `import_disk_msdosfs_locales` | Enumerates installed `nls_*.ko` modules plus UTF-8. | **Preparatory adaptation.** `xel_importer/source_names.py` retains the upstream UTF-8 option and separates explicit OEM code-page candidates from Unicode output; no runtime module-directory enumeration, automatic guessing or qualified driver profile. |

## Source history relevant to the port

`import_disk.py` history at the pin includes Linux introduction (2020), safe
abort/termination changes (2021), return-type documentation, and an NTFS
progress parsing fix (2023). `import_disk_linux.py` includes the Linux
introduction, an asyncio `Popen` encoding correction and return-type
documentation. The history records are evidence of origin and behavior, not a
claim that the upstream safety model satisfies Xel's source or publication
contract.