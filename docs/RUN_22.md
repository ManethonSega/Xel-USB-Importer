# Run 22: D+ independent hotplug and parity

**Status on 24 December 2026: exact `0935c21` passed both hosted package builds including six ordinary packaged D+ HTTPS browser cases, independent CIFS/source oracles, and stopped C/D+ handoff. All seven virtual-lab and Run 21 hosted jobs and both shared regression jobs passed. Both independent package reloads passed, completing all 13 hosted jobs. Run 22.3 and 22.4 close for the documented restricted software/disposable-lab scope, not general USB or production. Fresh installation is default-off.**

Run 22 started from consolidated `main` commit [`14681b3`](https://github.com/ManethonSega/Xel-USB-Importer/commit/14681b3b6daac9bf044eb24cc6c91673dc6c1b64).

## Decision history

The official-interface review did not find a native TrueNAS 25.10 API that satisfied the live, narrow raw-block contract. Sega then explicitly authorized the Docker dynamic-device workaround and the host rule. That authorization supersedes the earlier 22.1 stop decision, but it does not turn an undocumented workaround into an official TrueNAS interface.

The accepted design keeps the web process unprivileged and isolates the wider device rule inside a dedicated helper container.

## Installed but disabled by default

The standard offline configuration bundle includes the host helper, udev rule, systemd unit, default policy and D+ Compose configuration. The fresh installation step creates the required directories and writes `{"enabled": false, "version": 1}`.

Disabled is a real security state:

- the host event helper checks the state before device observation or mutation;
- no D+ block node is present in the helper;
- the non-root authority is not running;
- the web process has no device mapping, Docker socket, host `/dev` bind or device capability.

The administrator uses one **Enable D+** button in the Xel web interface. The same button disables it. Disabling first revokes the live authority, persists the disabled state and only removes the exact helper node after confirmed teardown. An incomplete release stays blocked. The subsequent user decision supersedes explicit restart re-enablement: restore the persisted enabled preference automatically, revalidate the current generation, and preserve explicit Disable across restarts.

## 22.2 architecture

| Component | Authority |
| --- | --- |
| Web container | Non-root, capability-free, read-only root filesystem. It can only request enable or disable over a root-owned, peer-checked Unix socket. |
| Manager in helper | Container root with only `MKNOD`, `SETUID` and `SETGID`. It validates the root-owned request, creates one fixed `/dev/sdz` block node and launches the authority as UID 10002. |
| D+ authority | UID 10002, no effective or permitted capabilities, no network, one exact read-only generation and one bounded protocol socket. |
| Host helper | Root-owned udev/systemd path. It admits only USB mass storage that is read-only, removable, idle, outside boot and pool devices, on an allowed controller and port, with an allowed block major. |
| Device cgroup | Read and `mknod` only for configured majors. No block write permission. |
| Runtime sockets | Separate setgid manager and authority directories. The web mount is read-only. |

The node is created with the authority group at creation time. No `CAP_CHOWN` is granted. Removal verifies block type, device number, owner, group and mode before unlinking.

## Disposable qualification

The dynamic OCI laboratory starts the helper before allocating a fresh read-only loop device. It then:

1. confirms the helper is disabled;
2. supplies one exact root-owned request and policy;
3. enables D+ through the same manager socket used by the web control;
4. creates the node after container startup;
5. reads the exact expected bytes as UID 10002;
6. rejects a writable open;
7. confirms a separate web container cannot see the node;
8. disables D+, removes the node and confirms the backing hash is unchanged.

The independent static D+ loop control and all earlier Run 21 application, virtual USB, ZFS, SMB, recovery and package regressions remain in the milestone workflow.

## 24 December 2026: review corrections and partial Run 22.3 candidate

Independent and second-model source-protection reviews found that the original host request was incompatible with the strict mapper parser and that admission and teardown could be incorrectly ordered. Candidate changes:

- Verify the live manager, exact effective OCI mounts, previous generation and independent source geometry before attempting read-only protection. Keep the host slot reserved before publishing the actionable request. Serialize host events and retain an unacknowledged or interrupted reservation.
- Emit the exact request schema and canonical partition order, bind the generation to the independently observed kernel boot ID, recreate the private host event-lock directory through systemd on boot, and refuse stale remove events while the same disk generation remains present.
- Revoke active reads through the manager's private pipe even if durable state is stale or a write stalls. Confirm child-worker release before treating authority exit as successful; preserve an uncertain startup reservation. A failed release keeps the mapping blocked. Do not infer the release of a previous generation from a persisted remove command after restart.
- Store the boolean state in a root-owned group-readable directory/file so the capability-free helper can recheck it. Retain the single enable/disable control and display incomplete release rather than reporting false success.
- Expand the standalone dynamic OCI test (both original build and independent archive reload) with a genuine generated FAT16 whole-disk fixture. A separate device-free non-root client uses the existing reviewed TSK import engine and verified writer. The independent fixture supervisor issues distinct root-owned preflight/import source and destination tickets. The test checks whole and selected manifests, exact file bytes, exclusive release and unchanged backing digest.

The ordinary-import addition is a laboratory qualification test, not a deployed browser integration. The following dated update records its hosted result. The local executor cannot run Docker or bind the required Unix sockets; the focused and application tests do not replace the real OCI evidence. No qualification status is promoted by these changes.

### Updated candidate after the hosted import test

Exact predecessor `8ee41e3a8142843f2432bd525e0e5dbb54709db8` was tested in the [PR merge candidate build and regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51510809436). Build job [159191510993](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51510809436/job/159191510993) passed actual full and selected D+ TSK import, independent byte/manifest oracle and exclusive release; it also recovered the 712-byte NIST Botein candidate on the 1 GiB combined TSK/Unearth image with exact reference bytes. All three [virtual laboratories](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51510809397) passed. Browser regression job [159191511281](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51510809436/job/159191511281) failed because the old assertion expected “D+ is disabled” rather than the correct unavailable and unconfirmed-release message. Independent package reload was skipped. The new candidate corrects that assertion.

- Fresh installations remain disabled, upgrades preserve the preference, normal shutdown leaves it intact. Automatic restart revalidates the exact current boot/device geometry with a fresh authority epoch; old operator grants are invalidated. An interrupted Disable intent overrides a stale enabled flag.
- GNU ddrescue now executes against the actual source descriptor in the isolated D+ helper, not a zero-filled or artificial source copy. Bounded sparse scratch windows pass only newly rescued bytes to an independently pinned regular output descriptor; a separate anonymous map descriptor carries the exact GNU map. The independently owned capture receipt binds output inode, domain, retries and prior map digest; active authorization and cancellation are rechecked, and release uncertainty is quarantined. No block FD enters the web process.
- The private reviewed D+ registry composes the existing import and imaging browser contracts with the peer-checked dynamic authority. Standard deployed D+ is still control-only; this is not general live-media authorization.
- Expanded actual OCI test covers native selected and full acquisition, independent byte/map verification, saved-image extraction after disabling the source mapping, enabled restart restoration and disabled restart persistence. The exact hosted result is pending.
- Focused restart, map, descriptor, registry and HTTP composition tests exercise the new code; the native-pass unit test uses a mock CLI and is not actual GNU qualification. Independent normal and critical-protection reviews identified output substitution, idle revocation and interrupted-disable issues; the candidate implements the corresponding pin, watcher and intent fixes. Exact full milestone qualification is still required.


## What remains

The previous candidate now has real whole/selected TSK import laboratory evidence, but the new native imaging and browser candidate still requires exact hosted qualification. Standard `DplusAdapter` exposes control and health; the private reviewed browser composition is not yet an ordinary deployment. No full parity or merge claim is justified.

Run 22.3 must connect the bounded D+ authority to the existing reviewed acquisition path and prove:

- whole and selected ordinary import;
- full and selected ddrescue imaging;
- saved-image browse and recovery;
- pause, resume, cancel, disconnect and stale-generation refusal;
- destination authorization and source release;
- parity regression against Option C.

22.4 must close packaging and documentation after 22.3. Physical H01 to H12 for both methods remain Run 24 work. Do not use original media or claim production readiness.


## Historical TrueNAS import source assessment

TrueNAS SCALE 22.12 documented importing externally formatted disks into a dataset ([original documentation](https://www.truenas.com/docs/scale/22.12/scaletutorials/storage/datasets/importingdata/)). The last 22.12 maintenance source examined is tag [TS-22.12.4.2](https://github.com/truenas/middleware/tree/TS-22.12.4.2). The actual [pool import implementation](https://github.com/truenas/middleware/blob/TS-22.12.4.2/src/middlewared/middlewared/plugins/pool_/import_disk.py) (blob `4bba9e68099a4b50d8a29a2725f057f30615fe7c`) detects the filesystem, serializes imports, invokes rsync for a recursive copy with progress and abort handling, then removes the temporary mount. The [Linux mount implementation](https://github.com/truenas/middleware/blob/TS-22.12.4.2/src/middlewared/middlewared/plugins/pool_/import_disk_linux.py) (blob `48f3b1dcc0119af79e834b9667e4c3be0dd4e9e9`) applies read-only mounting and guarantees attempted unmount in its context cleanup. This is design evidence for the familiar workflow, not a supported TrueNAS 25.10 host interface. Xel already compared rsync independently in Run 18.4; its TSK verified writer, ddrescue map and TSK/Unearth recovery support unmounted media and preserve more recovery provenance. No historical middleware implementation or proprietary UI was copied, no new dependency adopted.

## Exact predecessor and continued 22.3/22.4 work

The exact [05bee983](https://github.com/ManethonSega/Xel-USB-Importer/commit/05bee9832700329065162efc830d751bf39dfcee) push [standalone package](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51514182730) and [virtual labs](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51514182723), PR [standalone package](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51514194203), [virtual labs](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51514192395) and [Run 21 regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51514192382) passed all 13 jobs. That closes the previous candidate's actual native full/selected imaging, detached saved-image recovery, automatic enabled restart, explicit Disable persistence, and independent reload evidence, not the entire parent run.

The normal D+ CLI/API now consumes a fixed, root-owned disposable review profile mounted read-only into the web process. The profile binds the authority epoch, exact source observation, operator, registered CIFS root and independent parent identity, reviewed job/receipt, and bounded image scope. No HTTP request creates a profile or receives a block device. The isolated authority independently binds each receipt to import or capture, root policy, profile lifetime and exact native pin domain/retries/map. A missing or changed review revokes admission, and consumed claims cannot replay. Legacy separate tickets remain only for the existing disposable direct-engine lab without a review directory. An independent pin is still necessary when the destination image/map is allocated; the CI supervisor does that automatically and atomically. This is not a general original-media feature.

A new gate launches the actual packaged CLI web service, its read-only profile and isolated OCI authority against a generated loop and separate loopback CIFS export. It uses Chromium via HTTPS, normal operator/admin roles and buttons, independent source and destination bytes, wrong-operation and wrong-destination rejection, whole/selected import and imaging, pause/resume, cancel, saved-image recovery after Disable, desktop/mobile screenshots, and confirmed exclusive release. The same test is required on independent archive reload. No browser-only mock is accepted as native evidence.

Independent review found cross-protocol receipt reuse, broader capture pins, consumed claims on busy rejection and incomplete registry cleanup. These issues were corrected; retained-file renewal uses the same authority epoch and an independently renewed receipt. Profile expiry or loss before renewal deliberately invalidates the prior reviewed adapter; automatic cross-epoch or arbitrary physical-media resume is not claimed. Physical handoff remains Run 24 work; stopped software handoff/resource and final F/E/OSS acceptance must still be verified. Local complete regression before the final focused corrections: 440 tests, 434 passed and 6 environment-dependent skips; latest focused D+ tests: 56, 55 passed and one skip. Exact hosted tests are mandatory before merge. Relevant skills used: source-driven development, test-driven development, security/hardening, git workflow, CI/CD, independent review and verification. No scheduled timer was created.

The continued browser review additionally requires a measured independently reviewed GNU ddrescue read-rate cap during the pause/cancel cases so fast media cannot win a UI polling race. A concurrent authorized import preflight is attempted while the capture lease is held, and again after release; the image tests verify real coverage and SHA/map state and allocated/deleted recovery with release-linked provenance. The stopped transition exercises normal C startup without the D+ sockets and returns to normal D+ only after C stops. These additional candidate checks require hosted execution; they are not claimed as passed.

Hosted candidate `e62f3de` [build job 159410418350](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51577308171/job/159410418350) discovered a packaging failure before OCI/browser qualification: the two developer-only FastAPI TestClient tests were invoked inside the offline runtime, which correctly omits the locked developer HTTP client dependency. The package was not promoted. The in-image gate now runs the profile/receipt, FD transport, epoch, native-map and rescued-range cases without the developer client. Both HTTP route tests remain in the full locked host regression; actual normal packaged HTTPS remains required in the build and independent reload labs. No test claim is converted into a skip and no new runtime dependency is introduced.


### Normal browser laboratory correction

Exact candidate `7be3ef928ecf3b012ab4764ce41a6cea8f34ad20` passed the offline runtime build/test step and the actual dynamic OCI full/selected TSK import and full/selected ddrescue imaging checks in both [push build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51578802119/job/159415405700) and [PR build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51578810951/job/159415436589). Both builds then failed before browser acquisition because their isolated Samba daemon exited. The corrected fixture detaches standard input as in the previously qualified CIFS lab, isolates the Samba RPC/winbind paths, retains diagnostic logs on failure, and still requires the actual scoped CIFS mount. This is a startup correction hypothesis, not a passed browser or package verification. An earlier [mobile browser test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51577308171/job/159410418810) exposed a real view-refresh race: an already open mobile menu could close between Enable and the next navigation. The UI now leaves same-view refreshes from closing it, but actual navigation and forced fallback still close it. The browser regression holds a genuine diagnostics response to exercise that exact race. A focused Node check of the actual function passed; the delayed real browser test must run in CI.

The [PR regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51578810951/job/159415436315) also timed out in the existing Run 18.4 comparison after 30 of 33 files were verified, with the disposable source hash independently unchanged. The push regression advanced beyond that same comparison. The C import, parser, authorization and benchmark path are unchanged from the qualified predecessor except the import broker's explicit rejection of capture-only claims. Do not waive the existing 120-second threshold, reduce the corpus, or report a full pass. Re-run the exact candidate and retain the independent reload gate.


### Actual normal D+ HTTPS browser evidence, 24 December 2026

Exact implementation [`0935c21`](https://github.com/ManethonSega/Xel-USB-Importer/commit/0935c21da28e17cd3d51b9412560f5b47a31950a) passed both complete hosted package builds: [push 159423224674](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581145681/job/159423224674) and [PR 159423248979](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152506/job/159423248979). The corrected isolated Samba startup and real client-write/server-byte preflight passed. The logs in both jobs contain the explicit `PASS: normal packaged D+ HTTPS browser` markers for all six scenarios: `import-full`, `import-selected`, `image-selected`, `image-pause-resume`, `image-cancel`, and `image-full`. The last case also requires actual saved-image allocated and selected deleted recovery after Disable, independent output bytes, and acquisition-release lineage. The normal packaged service uses a device-free non-root web container, peer-checked D+ helper and scope-specific independent review. The suite also proves source and CIFS destination byte/manifest checks, independent image/map verification, wrong-operation/name/domain/role refusal, same-source contention and release before the next operation, actual stopped D+ to C to D+ migration with backup/revalidation, live switch refusal, and automatic fresh enabled-helper restart; the final unchanged source hash and write denial checks passed. This is actual disposable loop/CIFS/browser software proof, not a physical USB/TrueNAS or arbitrary-media claim.

Both build logs also confirm the pinned Unearth `eaf4ab743142a1eaf8ec89fc6771d4b51aae9210` together with TSK returned exactly 712 bytes of independent NIST `Botein.txt` on an image of 1,073,742,336 bytes, unchanged source SHA256 `855e7dfdc3a807beae3dadd519243f1c047d9a7bd2c08a4e70e7a8eda8f75901`; output SHA256 `ff736588517912e854040ac0616ffe966f6cb915fc1fce5247579ac3e6f7d2db`. Correlated recovered bytes remain distinguished from verified deletion history. Earlier independent TSK/Unearth tests and full native/package gates remain unchanged.

Local full regression on this implementation: 440 executed, 434 passed, 6 environment-specific skips, zero failures (89.559 seconds); focused D+ 55 passed/one skip, JS and shell syntax checked. All seven virtual-lab/Run 21 jobs passed: [push virtual](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581145691), [PR virtual](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152521), [PR Run 21](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152518). Both [push shared regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581145681/job/159423225175) and [PR shared regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152506/job/159423248614) passed: 440 unit-test cases each, 438 pass and two environment-specific skips, full unchanged four-cycle Run 18.4 comparison and source hash, actual native import/imaging/recovery, C and D+ desktop/mobile checks and kernel read-only ABI. The shared regression logs explicitly prove C/CIFS full and selected import, mid-copy source revocation and ACL denial, detached allocated/deleted image recovery, private C HTTPS full/selected/pause-resume/cancel acquisition, overlapping actual native ddrescue jobs with verified CIFS output and independent failure isolation, and unchanged source/exclusive FD release. These are separate qualified disposable C paths, not a simultaneous physical device attachment through both deployment methods. The two [push independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581145681/job/159434487850) and [PR independent reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152506/job/159434467545) both passed. All thirteen hosted jobs passed, with no failures. The PR merge-test commit `c28748713c5b73d1b20408ae640ba9e621925edd` has zero changed files relative to exact implementation `0935c21` (identical source tree). [PR qualification checkpoint](https://github.com/ManethonSega/Xel-USB-Importer/pull/2#issuecomment-8032463865).

**Shared acceptance reassessment (no new strict closures):** F03/F04/F36 receive the exact browser administrator/operator CIFS grant and independent authorization proof; F05/F06/F07/F33/F34 receive dynamic loop identity, read-only acquisition, stale epoch and release/capability evidence; F08/F09/F10 receive full/selected native TSK copy with verified bytes, with live SMART still unknown; F14/F15/F16/F22/F24/F25/F26/F29 receive selected/full native ddrescue, bounded re-reviewed resume, cancel, queue contention and release; F17/F18/F19/F20/F21/F40 benefit from detached image verification and allocated/deleted recovery with retained acquisition provenance. F32 remains the independently tested virtual C adapter; F35/F43 diagnostics and workflow assertions remain scoped to disposable software. F02/F31/F42/F44 gain the exact package builds and actual stopped mode migration, and both independent reloads, but full later installation/target qualification still applies. Existing F/H count is unchanged (4 S / 40 P / 0 M; H 0/12 per method). E01 gains restricted D+ disposable acquisition/recovery, E02 through E10 retain the Run 21 dispositions; no extended capability is silently promoted. OSS01 GNU ddrescue, TSK and the pinned Unearth retain actual independent-corpus/native qualifications; PhotoRec/TestDisk remain confined; OSS05 rsync remains comparator only; OSS06 UDisks2 guest-only; OSS07 SMART remains unknown/unqualified in D+. Other OSS decisions remain unchanged. No general original-media authorization, target USB, arbitrary multi-device D+ acquisition, or cross-epoch resume inferred.

### 22.3 and 22.4 documented software exit

The independent archive reloads ([push](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581145681/job/159434487850), [PR](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152506/job/159434467545)) verify archive manifest/checksums, offline runtime, isolated guest-shaped installation, alternate resource envelope, installed native engine and corpus tests, saved-image recovery, interruption/durable map restart, static and dynamic OCI read-only acquisition, all six normal packaged D+ HTTPS/CIFS browser scenarios, automatic enabled restart, unchanged backing source and stopped C/D+ handoff. Both completed and uploaded reload evidence. The larger managed GNU ddrescue selected and full acquisitions (>4 GiB) and combined NIST Botein exact-byte recovery also passed on reload. Run 22.3 and 22.4 are accepted within the predeclared disposable software boundary, 13/13 hosted jobs, zero failures. No physical target or strict F/H acceptance is inferred. No timer or scheduled automation was created.

Exact GitHub Actions bundle artifacts (outer artifact ZIP SHA-256, not the inner image digest):
- [Push artifact 17767076118](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581145681/artifacts/17767076118): `6840a70ebd135305d20513cb22998513ed1db48fcb44bb8d5055e6d175d19bf1`.
- [PR artifact 17765798546](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152506/artifacts/17765798546): `3c6fa45f505be1f6fb015dbb6b4b0750d543e11df9b00da3c082248527e7fe00`.
- [Push reload evidence 17768471031](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581145681/artifacts/17768471031) and [PR reload evidence 17769120211](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51581152506/artifacts/17769120211).

The CI artifact name and the archived D+ deployment README retain their pre-result status; the archived byte content is not changed after verification. This source-repository evidence record supersedes that status. Actions artifacts have limited retention (bundle expires 31 December 2026, evidence 7 January 2027); they are development artifacts, not a production release. The evidence-only documentation update does not modify any packaged source, configuration, CI, or deployment template. Run 23 may proceed on separate authorization; it owns the final release, clean setup and strict audit. Real physical target hardware qualification remains Run 24, H01-H12 (0/12 per method). The D+ profile supervisor and independently pinned image/map remain required for the qualified disposable pathway; arbitrary original-media or cross-epoch resume is not qualified.
