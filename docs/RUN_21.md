# Run 21: recovery explorer, previews and advanced-format decisions

## Scope and result

Run 21 starts from consolidated `main` at `585aa4b13530f178189e3e9e99721df3482e23f9`. It changes only saved-image catalog, preview, history and operator workflow. It does not activate a physical source, mount an original disk, widen a destination grant or qualify the Lenovo server.

The software candidate implements 21.1, the adopted part of 21.3, and the ordinary browser paths in 21.4. Every named 21.2 and 21.5 component has an explicit tested decision below. A reference application is not automatically a runtime dependency. Autopsy, FileBrowser Quantum, Rescuezilla and Guymager inform distinct Xel interaction and safety patterns. Embedding their GUIs would duplicate authority and publication paths and was rejected.

## Implemented contracts

- Authorization-scoped SQLite FTS5 catalog with Unicode tokenization, parameterized filters, paging, type/date/size/path criteria and no cross-user rows.
- Persistent per-image saved searches, 5,000-entry measured catalog, 250-entry history measurement, durable job notifications and server-side history search.
- Pre-migration private SQLite backup, integrity/version verification, and offline locked restore.
- Bounded FFprobe metadata and FFmpeg PNG frame derivative for complete saved media files up to 512 KiB, matching the saved-file preview contract. Input is an inherited sequential descriptor with only the `pipe` protocol, fixed arguments, Landlock filesystem confinement, a seccomp network/host-control denylist, 30 second deadline, 1 GiB address-space ceiling and 8 MiB output ceiling. Preview is unavailable unless Landlock ABI 3 and libseccomp are present. Seek-dependent containers fail explicitly rather than gaining broader filesystem access.
- Bounded half-size LibRaw decode, followed by the same FFmpeg PNG derivative. No decode or derivative touches the source image.
- Saved-search controls, four existing explorer views, categories, size/date/path filters, bounded hex/text/image/RAW/media preview, selection, safe destination, retained reports, history search and durable notifications.
- Offline runtime packages and fingerprints FFmpeg, FFprobe, `raw-identify` and `dcraw_emu`.

## Candidate-engine decision matrix

| Component | Test or source check | Decision |
| --- | --- | --- |
| SQLite FTS5 | Unicode, wildcard, paging, 5,000 rows, 250 history rows, revoked grant and backup/restore | Adopted |
| FFmpeg/ffprobe | Actual generated MP4 frame and WAV metadata, malformed input, allowlist, output/memory/deadline and protocol checks | Adopted for bounded preview only |
| LibRaw | Synthetic CFA DNG identification and half-size preview decode in hosted integration, malformed and fixed-argument unit checks | Adopted for bounded preview only if the installed gate passes |
| QEMU `qemu-img` | Actual synthetic VHDX metadata plus post-probe backing/data-file/encryption/format/size rejection | Synthetic-lab candidate only, not a Xel reader. Untrusted probing is forbidden because QEMU opens the image before Xel can inspect reported backing fields |
| libguestfs/guestfish | Isolated appliance reads a synthetic raw ext4 image read-only, with no host mount | Runtime adoption rejected. Appliance footprint and a successful allocated read do not establish Xel image identity or deleted recovery |
| libewf | Installed `ewfinfo`, fixed read-only descriptor command and malformed-input refusal | Interface evaluated, format not qualified. No known-good EWF or ArchiveEngine reader |
| libfsapfs | Installed `fsapfsinfo`, fixed read-only descriptor command and malformed-input refusal | Interface evaluated, format not qualified. No known-good APFS or deleted-file claim |
| libfsntfs | Installed `fsntfsinfo`, fixed read-only descriptor command and malformed-input refusal | Interface evaluated, format not qualified. TSK remains the adopted NTFS reader |
| libbde | Installed `bdeinfo`, fixed read-only descriptor command and malformed-input refusal | Interface evaluated, format not qualified. No key handling or decrypted image identity |
| Autopsy | Workflow comparison against categories, evidence wording, filters and reports | Inspiration only, no second GUI or server |
| FileBrowser Quantum | Scoped-root and folder-navigation comparison | Inspiration only, Xel grants remain authoritative |
| Rescuezilla | Guided image-first and recovery-state comparison | Inspiration only, Xel retains its ddrescue engine |
| Guymager | Source/destination separation, verification and report comparison | Inspiration only, Xel retains its verified writer |

The key correction is conceptual: reading allocated bytes from a VHDX or APFS container is not the same as recovering deleted data. Installing a parser does not prove backing-chain safety, correct encryption handling, allocation semantics or Xel's whole-image binding.

## Extended E01 to E10 disposition

**Historical evaluation.** The [27 December scope clarification](REQUIREMENTS.md#core-workflow) supersedes the earlier E06, E08 and E09 proposals below. The six excluded items are outside the roadmap and create no release dependency.

| ID | Run 21 disposition |
| --- | --- |
| E01 | Partial. Saved-image categories, four views, filters, selection and separate authorized recovery destination exist. Physical C/D+ remains Runs 22/24. |
| E02 | Partial. Text, PNG/JPEG, bounded hex, FFmpeg media and LibRaw-derived previews are implemented. Unsupported and incomplete files fail explicitly. |
| E03 | Partial. Durable scans and saved searches exist. Proprietary session import/export and recovery during a mutable scan are not claimed. |
| E04 | Partial inherited imaging and retry evidence. Physical SMART and target media remain open. |
| E05 | Partial. FAT/exFAT/NTFS/ext-family documented paths exist. APFS, HFS+, ReFS and universal formatted recovery are not supported. |
| E06 | Partial. Bounded RAW/media preview and basic parse validation only. Fragmented camera video reconstruction and repair are not supported. |
| E07 | Blocked for product use. VHDX read-only metadata and isolated guestfish allocated read passed only the synthetic candidate lab. BitLocker, DMG and deleted recovery are not integrated. |
| E08 | Proposed separate `Run 21E: extended source architecture`. RAID reconstruction, Storage Spaces and SSH require new multi-source/network authority and cannot be smuggled into a saved-file preview. |
| E09 | Proposed in Run 21E. Mobile archives and Time Machine need rights-cleared fixtures and archive-specific readers. Mac installation/protection utilities are outside the TrueNAS web application architecture. |
| E10 | Partial. Offline responsive browser and Xel JSON saved-search state are tested. Proprietary session compatibility is not claimed. |

Run 21E was proposed during this evaluation. The proposal is closed under the current scope decision.

## Verification

Focused local result: 12 Run 21 tests ran, 10 passed and the actual confined-media and QEMU cases were skipped because this executor lacks the required Landlock ABI and `qemu-img`. After replacing the unnecessary cache wrapper with a stricter sequential inherited descriptor and correcting the packaged-tool qualifier, the complete corrected candidate ran 397 tests: 391 passed and six environment-specific tests skipped in 111.662 seconds. The complete pre-change baseline ran 384 tests with four skipped.

Implementation `da15b02` passed the [actual QEMU, guestfish, libyal, LibRaw and FFmpeg qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51183333994), [virtual USB, ZFS/SMB and CIFS laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51183346788), and [full regression/browser, offline build and independent archive reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51183346793). Both independent reviewers approved the corrected security and release boundaries before closure. Final branch commit `4cfe32d` passed the same exact gates; its first standalone attempt preserved the source but exceeded the unchanged 120-second Run 18.4 measurement deadline, then one reviewer-approved unchanged failed-job rerun passed the full regression and clean-runner reload. The non-forced merge produced [`378e3bc`](https://github.com/ManethonSega/Xel-USB-Importer/commit/378e3bcb56d2ca24e511ced9d682026d715ee732), which passed the [post-merge application gate](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51196756493), [virtual laboratories](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51196756366), and [standalone regression, offline build and independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51196756512).

All required final gates passed for the documented software and disposable-lab scope:

1. Complete Python regression and JavaScript syntax.
2. Run the dedicated actual QEMU, guestfish, libyal, LibRaw and FFmpeg workflow.
3. Build the offline container and verify all added executable hashes and offline smoke.
4. Run existing desktop/mobile browser, standalone reload and virtual storage/source laboratories.
5. Review the exact diff, then merge to `main` only after all required checks pass.

## Retained limits

This remains a development build. No original media, target hardware, BitLocker key, private phone archive, Time Machine backup, RAID member or remote SSH source was used. No timer or scheduled automation was created. H01 to H12 remain unperformed for both physical methods.

Sources: [SQLite FTS5](https://www.sqlite.org/fts5.html), [libguestfs security](https://libguestfs.org/guestfs-security.1.html), [QEMU image tool](https://www.qemu.org/docs/master/tools/qemu-img.html), [FFmpeg protocols](https://ffmpeg.org/ffmpeg-protocols.html), [LibRaw samples and `dcraw_emu` options](https://www.libraw.org/docs/Samples-LibRaw.html).
