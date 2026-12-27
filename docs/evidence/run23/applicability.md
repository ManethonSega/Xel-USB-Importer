# Dependency decisions for the private offline workflow

This record covers the packaged Linux amd64 programs, private HTTPS service and generated read-only USB and saved raw-image paths. It excludes a public deployment, arbitrary host administration tools and the physical TrueNAS installation. Keep a stopped verified backup and the prior matching archive. Do not treat files found on USB media as application backups.

The [current archive review](installation.md#exact-archive-and-advisories) repeats the fix checks on addf317. The [current result set](advisories-addf317.json) includes the complete list of remaining identifiers, scores and package relationships. No approval to use the physical server is implied.

## Evidence and risk decisions

The [package recipe](../../../deployment/standalone/run23-media.sh) builds FFmpeg 9.1 with local inputs and pinned LibRaw containing [the correction](https://github.com/LibRaw/LibRaw/commit/42f89c165763272a5482a254c446337f8048e0df). The [recovery recipe](../../../deployment/standalone/run23-ntfs.sh) builds TestDisk and PhotoRec 7.2 against NTFS 2026.12.17. Runtime downloads are disabled. Keep their source archives, checksums, license files and build recipes together with the inventory. Older packages, including the distribution NTFS library, must not be copied over the new binaries.

[The intake check](../../../.github/workflows/run23-intake.yml) binds the source revision, image ID, manifest, [archived sources](../../../tests/check_run23_media_sources.py) and [OSV queries](../../../tests/audit_run23_dependencies.py). It checks public identifiers on the connected build runner. It does not send filenames, private inventories or device records. It compares Debian source and binary versions with the [Debian tracker](https://security-tracker.debian.org/tracker/), simulates signed updates and records loaders. The [comparison](../../../tests/run23_assessment.py) rejects mismatched images, missing records, changed multiplicity or a missing rating key. A null means no score was retrieved. No commit result alone can establish a parser is safe.

### Embedded NTFS fixes

The old programs loaded libntfs-3g.so.89. The new programs contain the updated library and no longer require a separate mount program. The build verifies linkage. The [source checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52128556234/job/161189750478) verified all four archive hashes, the Git revision from each archive and the following six changes in the history of the [embedded revision](https://github.com/tuxera/ntfs-3g/commit/54f904ce9ac2abcbc357bc67cebc9eb521f34279). Repeat these checks on replacement images.

| Former distributor finding | Area | Verified upstream changes |
| --- | --- | --- |
| [CVE-2026-138546](https://security-tracker.debian.org/tracker/CVE-2026-138546) | Extended attribute parsing | [215f905](https://github.com/tuxera/ntfs-3g/commit/215f90547bc7cabb1e5af93c11a3c643c73d5fcc) |
| [CVE-2026-156899](https://security-tracker.debian.org/tracker/CVE-2026-156899) | Logging | [a767086](https://github.com/tuxera/ntfs-3g/commit/a767086692687708a2fde4cbbc4a3b6ed12b4228) |
| [CVE-2026-156904](https://security-tracker.debian.org/tracker/CVE-2026-156904) | Extended attribute writes | [da0d6a2](https://github.com/tuxera/ntfs-3g/commit/da0d6a292daa12c279c3f6c3f3894fbb0d067cbb) |
| [CVE-2026-156906](https://security-tracker.debian.org/tracker/CVE-2026-156906) | Bitmap updates | [e555f63](https://github.com/tuxera/ntfs-3g/commit/e555f63a03fb00572e3acf7f3f0f38d4b374ad1b) and [3fcf209](https://github.com/tuxera/ntfs-3g/commit/3fcf2093343eaffeb3d84417fc73ecaab3722965) |
| [CVE-2026-156908](https://security-tracker.debian.org/tracker/CVE-2026-156908) | Mapping pairs | [2c3ad60](https://github.com/tuxera/ntfs-3g/commit/2c3ad604dcdbcf9f419d5df5d3e1122a5f729ac7) |

### Remaining source packages

The baseline had 869 rows. The [af6979f check](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52128556234) returned 283 matches in 40 Debian sources, 279 open and four undetermined. The source group decisions below retain the original identifiers and statuses. Records removed by a changed inventory are not a count of bugs fixed in Xel.

| Source group | Application exposure in the supported private configuration |
| --- | --- |
| curl, krb5, cyrus-sasl2, openldap, libtasn1-6 | Some libraries are loaded through TSK. Xel does not give them remote URLs, authentication exchanges or third-party certificates. The [reader](../../../xel_importer/native/reader.c) uses a caller-supplied read callback and a syscall allowlist. Xel runs no curl command, KDC, Kerberos database dump, LDAP client or server, SASL server, remote multipart request or GSS RPC service. CIFS is a pre-mounted scoped directory. Reopen this group before adding remote sources, directory authentication or certificate parsing to workers. |
| perl, libdate-manip-perl, pam, attr, coreutils, ncurses | No Xel import, preview or recovery path executes a Perl module, PAM login, getfattr, setfattr, chown, chgrp or infocmp using imported data. Installation ownership changes target controlled state paths. Keep package maintenance separate from media. |
| acl | The [rsync command](../../../xel_importer/rsync_import.py) omits ACL copying, denies links, special files, device files and owner or permission copying, and writes as the unprivileged user into staging. Reassess before adding privileged ACL or owner restoration. |
| sleuthkit | [CVE-2026-40024](https://security-tracker.debian.org/tracker/CVE-2026-40024) concerns tsk_recover. Xel does not invoke that tool. The reader and fixed [tool list](../../../xel_importer/tool_engines.py) use other interfaces. Retain the remaining parser findings. Auto-detection may inspect filesystems outside the user-facing scope. |
| sqlite3 | No CLI shell, ZIP extension or session changeset APIs. The [catalog](../../../xel_importer/db.py) uses a private application-generated FTS5 index with ordinary detail and standard page configuration. [Search](../../../xel_importer/recovery_catalog.py) supplies parameters, never arbitrary SQL or caller-provided MATCH expressions. Drive files are never attached as databases. An untrusted backup invalidates this decision. |
| openssl | [HTTPS](../../../xel_importer/__main__.py) loads the administrator's certificate and key. Xel uses no CMS recipient workflow, DANE client, caller-managed certificate stack or callback that accepts failed chain validation. [Installation](../../../deployment/standalone/guest_install.py) checks CA, host, key and permissions first. External client software is separate. |
| glibc | Packaged 2.36 precedes the cited strfmon 2.38 introduction. Users do not set process locales, message catalogs or scanf formats. No application DNS record printer, legacy CP1255 locale, arbitrary wide-character encoding selection or explicit large allocating character conversion. Worker environments use controlled locales. |
| gcc-12, zlib | The code uses no GNU binary-heap erase_if operation or caller-defined aligned allocation interface. The cited MiniZip ZIP creation interface is absent from job paths. Compression and decompression still require normal size and resource checks. |

### Missing CVE List ratings

For the 283 earlier records, 142 entries lacked a current CVE List score. [Prior evidence](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52123113201/artifacts/17980928287) supplied 114 additional scores on matching identifiers, sources, versions, binary sets, statuses and fixed versions. No overlapping ratings disagreed. There were 87 scores at least 7 including 15 at least 9, 168 lower scores and 28 without scores from either lookup. Treat unscored records as uncertain. For example, NVD gives [CVE-2019-14531](https://nvd.nist.gov/vuln/detail/CVE-2019-14531) and [CVE-2019-14532](https://nvd.nist.gov/vuln/detail/CVE-2019-14532) critical ratings.

| Group | Additional review of the 28 records |
| --- | --- |
| sleuthkit (6) | The [ISO9660](https://security-tracker.debian.org/tracker/CVE-2019-14531) and [hfind](https://security-tracker.debian.org/tracker/CVE-2019-14532) reports identify 4.6.6. The four reports on [NTFS indexes](https://security-tracker.debian.org/tracker/CVE-2018-11737), [NTFS runs](https://security-tracker.debian.org/tracker/CVE-2018-11738), [raw reads](https://security-tracker.debian.org/tracker/CVE-2018-11739) and [Unicode](https://security-tracker.debian.org/tracker/CVE-2018-11740) describe versions through 4.6.1. Packaged 4.11.1 is outside those reported versions. Xel never invokes hfind. Debian still lists these as open with negligible impact. Keep them under review since a version comparison cannot prove individual backports. |
| glibc (6) | No operator-provided shell glob or POSIX regex enters the service. The regex reports describe releases through 2.29. The separate thread and address layout concerns require additional assumptions about memory corruption or process access. |
| openldap (4), krb5 (1), libgcrypt20 (1), gnutls28 (1) | No slapd service, directory TLS settings, Kerberos database dump, direct ElGamal message encryption or legacy browser TLS route. |
| apt (1), ncurses (1), perl (1), shadow (1), systemd (2), tar (1) | No runtime key import, terminal description compilation, Perl temporary file module, login history administration or sealed journal verification. The application does not unpack user-supplied tar files using the tar command. |
| sqlite3 (1), libtirpc (1) | No media-supplied SQLite database or arbitrary SQL. No RPC endpoint for removable media. The missing tracker description on the RPC row leaves its status uncertain. |

A loader list cannot establish all possible calls. A successful test does not clear unrelated distributor advisories. Recheck the exact application and host when changing any component. Stop on any newly reachable high or critical defect. Keep the prior verified archive and matching state for [rollback](../../RUN_23_SETUP.md).
