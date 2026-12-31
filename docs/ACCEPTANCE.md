## Run 23H-R | 31 December 2026

[Repair register and results](RUN_23H_R.md) · [Acceptance criteria](RUN_23H_R_PLAN.md) · [Operator guide](TRUENAS.md)

Keep the 23 repair IDs separate from the [44 product requirements and earlier tasks](RUN_23H_RESULTS.md). Continue to test C and D+ separately. Preserve option 6, saved state, private destinations, direct access, read-only media and the controls for both methods. Track unresolved evidence in the repair register. Hybrid ownership is deferred. Hardware testing is outside the operator workflow.

## Run 23G | Managed Option C after installation

[Run 23H delivery audit, tasks 01 to 16, F01 to F44 and open points](../docs/RUN_23H_RESULTS.md). This register supersedes earlier completion statements for the two managed TrueNAS methods. No Run 24 work was started.

[Installer and updater](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733873/artifacts/18310112864) · [Setup](TRUENAS.md) · [Test record](RUN_23G_MANAGED.md)

All 845 hosted regression tests passed. The managed guest passed four boot scenarios, including two virtual USB drives with retained state and with a fresh installation. Next, verify exclusive ownership, read-only hotplug, a two-drive import and a real destination on the Lenovo with expendable media. No hardware sign-off for C or D+. Earlier attachments and test claims below are historical.

## Run 23G | Unified TrueNAS installation

[One installer](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/artifacts/18288775667) · [Setup](TRUENAS.md) · [Verification and retries](RUN_23G_DHCP.md) · [Two setup cases](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52865443603/job/163657376442)

All nine jobs passed on [d14489a](https://github.com/ManethonSega/Xel-USB-Importer/commit/d14489ace4d3579979834a502d17c12e41545a2e) after two retries. The standard command handles first setup and existing partial installations. The guest booted through an initially empty Linux bridge. Live TrueNAS setup, physical USB protection and hardware qualification remain open.

## Run 23G | Private bridge startup correction

[One standard installer](TRUENAS.md) · [Verification](RUN_23G_DHCP.md) · [Hosted test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52858855637/job/163634936200)

The original DHCP installer stopped at private network setup. The corrected manager accepts an enabled empty bridge before the guest attaches. Lost replies and network rollback were tested. Live installation and physical verification remain open.

## Run 23G correction | Automatic network addresses

[Installation](TRUENAS.md) · [Verification](RUN_23G_DHCP.md)

Implemented automatic and configured private IPv4 support on the same adapter. [Tested ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304999/artifacts/18277338815). [All nine jobs triggered on 4b5d424 passed](https://github.com/ManethonSega/Xel-USB-Importer/commit/4b5d4240fb334959949523e257edd26f9bf927a2), including 842 regression tests, 11 setup scenarios, an address change during an authenticated session and a second boot. Live TrueNAS networking, local name resolution and physical USB protection still need verification on the target server.

## Run 23G | Earlier fixed-address build

[Installation](TRUENAS.md) · [Twelve tasks and evidence](RUN_23G.md) · [Portal](screenshots/run23g/ready-1140.png)

The development installer is built from main. First start and restart run without an import destination. [All 19 jobs passed](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557173) on [9e302c0](https://github.com/ManethonSega/Xel-USB-Importer/commit/9e302c00c5a093fb4714e3bfbcde530fa6ba352e), including 842 regression tests, seven management scenarios and two boots with HTTPS sign-in. See the run record for links to all seven workflows. A live TrueNAS installation, physical assignment, reset, read-only and transfer checks remain outstanding. Keep original media disconnected. No release, live deployment or automatic successor.

## Run UI | C, D+, W and L

[Run UI evidence](RUN_UI.md) · [Screenshots](screenshots/run-ui/README.md) · [Regression run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52356134739)

[Main now includes Run UI](https://github.com/ManethonSega/Xel-USB-Importer/commit/a26daf89aeae7e073748bb2eec89d8f9bcddaf99) for all four options and the portable Windows build. The merge passed all 17 jobs, including 842 regression tests with no skips. The [workflow maintenance notes](RUN_UI.md#github-actions-maintenance) cover the switch to Node.js 24. Physical qualification and release decisions remain separate.

## Run W/L desktop branch

[Plan](RUN_W.md) · [Evidence](evidence/run-w/STATUS.md)

The Windows and Linux desktop run is in progress. The opt-in protected-source helpers and integrated direct block workflows are implemented, and both hosted virtual-device journeys passed. Remaining gates include native USB connection and administrator-service installation qualification, target physical hardware, damaged-media imaging, NAS use, complete parity and release packaging. No C or D+ requirements have been closed or changed by this branch.

# Acceptance on the Lenovo

[Run 23 software decision](evidence/run23/release.md) · [package receipt](evidence/run23/receipt-cd90b59.json). The hardware checks remain separate. C and D+ each have 0 of 12 physical checks performed. Keep original media disconnected. The software gate supplies the test package. The procedures below still require physical evidence.

**27 December 2026.** [Automatic continuation](evidence/run22-5/automatic-continuation.md) covers single and multiple volume imports in C and D+ after one operator decision. The [original 16 tasks](evidence/run22-5/private-server.md) were accepted on 26 December. The updated implementation at [f7f6034](https://github.com/ManethonSega/Xel-USB-Importer/tree/f7f6034109c93a7ede3f17ac97b2b59a72db71e5) remains limited to software and disposable labs. No physical or production acceptance. Run 23 awaits instruction.


**22 December 2026** · [Run 20 integration decision and test evidence](RUN_20_ACCEPTANCE.md). This software update preserves the 44 requirement classifications and both physical test registers. Earlier dated checkpoints retain their original scope.

[Home](../README.md) · [Five runs](FIVE_RUNS.md) · [Requirements](REQUIREMENTS.md) · [Original release tests](Xel_USB_Importer_Functional_Specification.md#7-build-order-and-release-tests)

**Current status** · No tests have been run on the Lenovo/TrueNAS target server. [Run 19 disposable software/laboratory qualification](RUN_19.md#run-19-disposable-lab-exit-and-remaining-safety-constraints) passed all six hosted jobs; both physical methods remain NO-GO and H01–H12 unperformed (0/12 each). Actual managed raw USB replug/reboot during acquisition and live healthy SMART comparison remain unqualified. Do not begin operator testing of original media; manual activation requests are fail-closed. See [Run 15 audit](RUN_15_AUDIT.md) and [test kit](RUN_11_TEST_KIT.md).

## Before the first session

Record the result of each procedure in the [Run 24 matrix](RUN_24.md#physical-checks). The [private server protocol](RUN_EXECUTION_PROTOCOL.md#private-server-acceptance-after-run-225) permits one observation to support multiple checks on the same method. Record the observed result for each. Keep C and D+ separate.

The development team runs automated tests during every run. Xel begins only when a candidate, checksums, installation instructions, known limitations and rollback instructions are available. Choose one access method. Qualify the other separately if available.

Use two spare USB devices with synthetic files whose expected names and hashes are known. Provide an additional test source for queue tests, a test image with known deleted samples and a quota-limited test folder. Keep original media disconnected. Do not interrupt power, unplug pool members or create faults on real drives. Use fixtures to simulate physical failures. An administrator handles VM, network and storage changes. Xel can perform the normal workflows in the browser.

Record the build, selected method, TrueNAS patch version, controller, tool versions, test identifier, expected and actual outcome, pass or fail, and local evidence location. Keep identifying details on the server. Only sanitized summaries belong in this repository.

## What could go wrong?

| Risk | Required control | Stop immediately if |
| :-- | :-- | :-- |
| Wrong source or folder | Approved ports, fresh identity checks, independent destination permissions and exclusive outputs | A server disk appears as a source or an existing file changes |
| Source altered during detection | Disable automount, verify read-only protection before filesystem access, use a tested hardware write blocker when stronger protection is needed | Protection is unknown or an original would need repair |
| Damaged drive | Read accessible regions first, limit retries, retain maps and preserve partial coverage | Mechanical clicking, repeated dropouts or sudden deterioration occur |
| Malformed filesystem or hostile USB device | Separate parsing from host storage privileges, isolate approved ports, deny arbitrary device operations and never execute imported files | A worker gains unnecessary device or host access |
| Destination disconnects or fills | Verify share identity and rights, check quota and reservations, stop safely | Writes fall back to the application SSD or an unverified folder |
| Loss of completed data | Restrict writes to active jobs, protect finalized results, verify backups and rehearse restoration | The only surviving copy would be at risk |

## H01

**Administrator · Confirm the active method.** Use the [Run 1 controls](FIVE_RUNS.md#run-1). For C, confirm the guest owns a separate controller, unrelated host devices still work and the VM restarts reliably. For D+, confirm restricted access after startup and loss of access when the helper fails. Verify a new stick can appear while a different one is active. Reject unknown protection states. Do not change host controller ownership on an active production system.

## H02

**Operator · Detect and release a device.** Connect a spare drive. Confirm the application shows a source approval prompt, remains idle until commanded and verifies read-only status. Exercise allow once, remembered approval, block and revoke. Swap a card in the same reader and try two identical models. Confirm no ambiguous identity is silently trusted. Use safe removal and compare the test source with its original fixture.

## H03

**Administrator and operator · Check access.** Sign in with a trusted local certificate. Browse only approved folders, create a new destination and try a restricted folder. A request can be recorded but cannot grant itself access. Revoke a test grant before a queued job starts. Restore it only after confirming the job waits for review.

## H04

**Operator · Copy the complete tree.** Browse the supplied multi-volume fixture read-only. Open a nested folder and return to the volume list before starting the import. Import the full fixture. Compare hidden files, empty folders, multilingual names, deep nesting and supported dates with the inventory. Check the report for deliberate incompatibilities and duplicates. Repeat using a selected subtree. Existing data must survive. Run the provided mismatch test and confirm it names the affected file.

## H05

**Operator · Capture an image.** Create an image of a healthy disposable disk. Check the logical size, map, coverage and saved checksum. Run the supplied partial-read simulation. The result must remain incomplete even if the saved image has a valid hash. Verify unrelated progress maps are refused. No damaged original is required.

## H06

**Operator · Exercise simultaneous jobs.** Start one image on each of two spare drives and queue another task. Simulate a disconnect on one test source. The other job continues. Replace the first source with a different drive and confirm resume is blocked. Reconnect the original test source, confirm its identity and resume. Check pause, cancellation, queue order and browser reconnection.

For mounted file imports, also interrupt a multi-volume copy after files are published. Reconnect the matching spare in the same slot. Require automatic continuation without another login, selection or approval. Compare original output identities and hashes and verify the remaining files. Check that a changed card, revoked grant, explicit stop or uncertain release prevents unattended continuation. Never pull a live device unsafely. Record which disconnects were physical and which were simulated. The imaging checks above still apply.

## H07

**Administrator · Measure resource use.** Try one and two simultaneous jobs, then more only within confirmed power and hardware limits. Record per-device throughput, combined speed, peak memory, actual CPU allowance and errors. Select each available performance profile and custom limits. Verify shared enforcement and safe deferral of reductions. An unavailable profile must explain the restriction.

## H08

**Administrator · Simulate failure.** Use the isolated test share to simulate quota exhaustion, lost access and a worker restart. Never fill the production pool. Ensure partial files and maps survive, no fallback path receives bytes and the queue reports why it stopped. Test a scheduled start after changing the source. Check low-space, cancellation and interruption notices.

## H09

**Operator · Recover from a saved image.** Disconnect the original test drive after release. Reopen the whole-disk image created in H05 without reconnecting the test drive. Navigate volumes and nested folders, extract a known subtree to a separate NAS folder and compare its contents. Run metadata recovery and signature scanning into separate folders. Compare against the expected recoverable samples. Confirm the image checksum remains unchanged and incomplete results require review.

## H10

**Operator · Work without internet.** Retain local networking and disconnect internet access in the test environment. Restart the candidate, complete an import, close the browser and reconnect from a trusted device. Verify history, report export, warnings, diagnostic redaction and absence of external downloads. A missing optional engine should disable only affected work.

## H11

**Administrator · Restore the application.** Back up application state to protected storage. Restore onto a clean test installation and rehearse rollback. Confirm job history, map associations, reports, image references and partial output survive. Recheck permissions before any new reads. Restore a sample file from an independent backup and compare it with its expected contents.

## H12

**Administrator · Migrate between methods only when both are available.** On a separate test installation, stop intake, checkpoint work, release devices, back up state and shut down the old service. Activate the other method only after confirming exclusive ownership. Repeat port, permission and identity checks. Test both directions and rollback. Record blocked if either method is unavailable.

## What “verified” means

Display each result independently, including **not performed** where appropriate.

| Evidence | What it establishes | Limit |
| :-- | :-- | :-- |
| Directory comparison | Planned files and folders are accounted for | File bytes still need comparison |
| File hash and destination read-back | The destination read returned the bytes hashed during the copy | Flush and close first. Bypass client cache where possible. Server cache may still answer |
| ddrescue map | Identifies rescued, missing and unfinished ranges | A file of the expected length can still have holes or unreadable regions |
| Saved image checksum | Later comparisons can detect a change to the saved image | Missing sectors do not become recovered when a digest matches |
| Optional source comparison | A healthy drive matched the image on an independent read | Requires extra source activity. Skip on fragile devices |
| Administrator's ZFS scrub result | Stored blocks were checked against ZFS checksums | Does not prove source selection or copying was correct |
| Separate backup restore | The sampled backup can be restored and compared | A snapshot on the same pool shares its failure risks |

## Decision after testing

- [ ] All relevant safety checks pass for the chosen method. Every skipped or blocked test is documented.
- [ ] Known-good imports, interruption recovery and image extraction match expected results.
- [ ] Reports distinguish failed verification, partial acquisition and verified output.
- [ ] Destinations, retention, recovery of application state and backup restoration have been checked.
- [ ] Any unqualified feature or access method remains unavailable. Retest after a relevant controller, operating system, driver or deployment change.

Start with a small, replaceable batch. Review the report before increasing concurrency. Preserve originals. No acceptance result authorizes automatic deletion or formatting.

## Run 7 lab evidence (not H01–H12 target acceptance)

[Final logs and archive](evidence/run7/README.md) record H03/H04 related independent app grant denial, actual isolated Samba/CIFS ACL/write denial and server-side read, real multi-format fixture tree/hash comparison; H08 related disposable loop revocation and child reaping; H10/H11 related packaged offline HTTPS and restored fixture state. These are Linux runner lab tests, not actual TrueNAS/Lenovo C or D+ results. H01–H12 target qualification remains unperformed/blocked until the final candidate and disposable media. No hardware originals needed.


## Run 8 lab evidence (not H01–H12 target acceptance)

[Final evidence](evidence/run8/README.md), [Run 8 task audit](RUN_8.md): H05-related actual managed healthy demo ddrescue map stop/resume and whole-byte read-back; H09-related queued registration/verification, 4Kn geometry, detached bounded multi-volume extraction, actual unknown-digest FAT16 deleted metadata and known-fixture signature recovery; H03/H04-related isolated CIFS extraction and grant revocation; H10/H11-related exact standalone build/reload and desktop/mobile UI. Tests used generated files and disposable Linux loops, no TrueNAS host, actual USB or bad physical disk. No change to target H01–H12 acceptance. The independent physical source authority and large-image parser gates remain blocked.


## Run 9 lab evidence (not H01–H12 target acceptance)

[Final exact evidence](evidence/run9/README.md) records H06-related actual simultaneous disposable native imaging and verified large-image extraction, independent revoke and queued third; H07-related observed 2 CPU / 4 GiB and 1 CPU / 2 GiB container ceilings; H09-related 134,221,824-byte verified FAT image and altered chunk rejection; H10/H11-related standalone exact offline build/reload and desktop/mobile screenshots. H01/H02 actual controller, arbitrary USB and independently privileged authority remain blocked; no physical target USB, drive faults, hardware rates or RAIDZ2 tested. F33 D+ remains unavailable. No change to hardware acceptance.

## Run 18 lab evidence

[Exact scope and six hosted job results](RUN_18.md#run-18-disposable-lab-closure) cover the Option C virtual USB laboratory and separate browser-to-owned-loop/SMB read-only copy. Desktop whole import, mobile subtree import, source revoke and server ACL loss each passed their independent server manifest and source release checks. The standalone package passed independent offline reload. Actual Lenovo/TrueNAS H01–H12 results remain pending for both methods.

