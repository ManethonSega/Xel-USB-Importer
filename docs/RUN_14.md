# Run 14: Independently reviewed native import (0.14.0)

[Home](../README.md) · [Run 13](RUN_13.md) · [Incoming plan](NEXT_ACTION.md#run-14-authorized-native-file-import-f03-f04-f08-f09-f10)

**Development-only; production and physical HTTP jobs remain blocked.** Based on GitHub Run 13 main `887ccca2929041f28e779fe7791f032980696d3a`.

## Engineering design

- The private GrantBroker takes separately reviewed source and writer records. Each exact attachment epoch, job ID, operator, root, folder/name, peer UID and deadline must match; it issues matching source and destination receipts only for a reviewed request. It does not derive trusted grants from the app's writable database or accept a path over the wire. Separate live source and writer callbacks, one-use issuance, expiry, revocation and restart checks remain independent. Actual deployment needs independently administered persistent review storage, ACL identity and authentication; this lab constructor is not a production grant service.
- The C authority's ticket history now rejects a replay of the same job with a changed expiry. The D+ helper may use the same receipt contract without importing C root privileges. Default service/Compose configuration still cannot use the private grant broker or physical HTTP jobs.
- A bounded, peer-checked QualificationReader is adapted to the native TSK parser over the existing inherited private socket. Raw file descriptors and physical paths never reach the parser; it uses the existing seccomp boundary. No mounting, source repair or deleted-file recovery through this live-like path. Fatal permission/transport loss is not converted into a normal unreadable filesystem.
- The private ReviewedImportAdapter pins the precise approved output parent identity, connection and two separately reviewed one-use operations (preflight and import). It requires a separate app-level source and root grant. The existing ImportEngine/JobManager reserve capacity, enumerate a native inventory, re-inventory under the import grant, copy to exclusive staging, verify and reconcile the tree, report unsupported metadata, and stop on loss. No remembered approval or resume of this source without a new independent review; actual physical imaging remains Run 15.
- Independent writer checks pin exact mount, same parent identity, no nested mount or symlink, and writable access. The exact job receipt is an admission boundary, not a per-file OS-level write restriction against a compromised writer. A scoped service-account ACL on the approved dataset is still necessary. The Linux writer is still responsible for actual SMB authorization, write/flush errors and local grant checks. No independent proof of target SMB ACLs, exact quotas, snapshot holds or fully protected multi-TB operation.

Sources: [Python 3.12 socket documentation](https://docs.python.org/3.12/library/socket.html), [Linux unix(7) peer credentials](https://man7.org/linux/man-pages/man7/unix.7.html). The implementation preserves the existing AF_UNIX credential checks rather than inventing a network login.

## Test plan and boundaries

| Step | Evidence required |
| --- | --- |
| 14.0/14.1 | Prior C/D+ tests; exact reviewed independent receipts, replay, mismatch, wrong peer, expiry/revocation/restart |
| 14.2 | Existing actual disposable Samba ACL checks plus new C reviewed loop-to-CIFS queued copy with distinct unprivileged peer, server-side bytes and unchanged source. Folder replacement and local fallback denied. Real TrueNAS ACLs/quotas untested. |
| 14.3 | Bundled native parser through simulated bounded transports for C/D+; real GPT FAT32/ext4/NTFS/exFAT multi-volume copy, deep tree and Unicode. Actual C disposable loop path; D+ actual static OCI raw mapping remains separate. |
| 14.4 | Queue, capacity checks, exact output, selected import, interrupted grant/disconnect/restart, two independent simulated sessions. No physical concurrent qualification. |
| 14.5 | Full regression, actual browser screenshots, exact native tool package build and clean offline reload, all-44 audit and revised Run 15. |

[Verified exact candidate evidence](evidence/run14/README.md), [all 44 requirements](RUN_14_AUDIT.md), [106 actual browser captures](screenshots/run14/README.md). F03/F04/F08/F09/F10 remain partial until their full criteria are met. Preserve all originals and H01–H12 gates. [Revised Run 15](NEXT_ACTION.md#run-15-physical-source-imaging-retry-concurrency-and-release-f14-f15-f22-f24-f25-f26-f29).
