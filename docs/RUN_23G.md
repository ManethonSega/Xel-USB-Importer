# Run 23G | Managed TrueNAS installation for Option C

**For automatic addresses use the [updated installer](TRUENAS.md) and [DHCP evidence](RUN_23G_DHCP.md).**

**Historical first development candidate.** Based on [main at ed8504c](https://github.com/ManethonSega/Xel-USB-Importer/commit/ed8504c92d6a79c2765a027e3ab8c564012792be). [How to install](TRUENAS.md) · [Test builds](https://github.com/ManethonSega/Xel-USB-Importer/actions/workflows/standalone.yml) · [Source](../deployment/truenas)

The operator installs Xel on TrueNAS. The installer uses the local TrueNAS API to create the guest and the TrueNAS App. The guest runs the existing Option C runtime. The App runs an unprivileged HTTPS relay with neither TrueNAS credentials nor a Docker socket. No separate desktop client or Linux administration is involved. The first launch requires no data destination. Provisioning a test destination is a separate choice.

## Exact candidate

[Archived fixed-address build, superseded](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557173/artifacts/18269343284) · [Tested code](https://github.com/ManethonSega/Xel-USB-Importer/commit/9e302c00c5a093fb4714e3bfbcde530fa6ba352e) · [Build and test log](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557173) · [Independent guest and portal verification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557173/job/163512118340)

The GitHub artifact is scheduled to expire on 30 March 2027. Sign in to GitHub for access. Use only a trusted package. A hash comparison checks the downloaded bytes against the build record. It is not a publisher signature.

| File | SHA-256 |
| --- | --- |
| Downloaded ZIP | `0f4a8b785879872de68f566711bacf3bc9b01dd8a52b150110f4d6d094400528` |
| Xel-USB-Importer.pyz | `8228899796d9f1e2cddaac5c167e1cb977728e574dc5a36bcfd155365c8521e6` |

The clean runner confirmed both hashes for the installer (build output and packaged checksum), checked the embedded revision, booted the unpacked guest, signed in over TLS through the proxy, interrupted it, restarted it and signed in again. The test guest had no import destination and no physical USB card. The seven simulated management tests covered installation, relaunch, failures, recovery, storage changes and removal.

**All 19 jobs in all seven workflows passed on [9e302c0](https://github.com/ManethonSega/Xel-USB-Importer/commit/9e302c00c5a093fb4714e3bfbcde530fa6ba352e).** The main regression suite reported 842 tests, no failures or skips. The seven simulated management tests are separate. The [virtual USB lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557196/job/163491338700) verified unchanged backing files, and the [independent offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557173/job/163510510291) exercised the packaged C and D+ workflows. This evidence applies to the tested code and installer. The follow-up documentation only records these results and the exact download.

| Workflow | Passed jobs |
| --- | ---: |
| [Run W and L isolated operating-system protection trials](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557222) | 2 |
| [Run UI browser journeys](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557159) | 1 |
| [Run W and L desktop development qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557262) | 4 |
| [Run 21 integration qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557135) | 1 |
| [Run W and L actual filesystem and large inventory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557286) | 3 |
| [Automated virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557196) | 3 |
| [Standalone package and regression qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52816557173) | 5 |

All 12 work areas have implementation or evidence. The software regression gate passed. Full acceptance remains open for the live TrueNAS and physical checks in the table below. Nothing was deployed to the Lenovo.

## Tasks and evidence

Counts cover the scope of each check. A simulation proves program behavior against controlled responses only. It does not prove that a TrueNAS system or physical device accepted a change.

| Task | Delivered behavior | Evidence and remaining boundary |
| --- | --- | --- |
| G01 | Local API client and 25.10 version check | Lifecycle tests use simulated responses. Live API calls unverified. |
| G02 | Find one Renesas 1912:0014, check reset scope, isolation, USB children and competing VM assignments | Shared or critical devices refused in tests. Real discovery still needs host verification. |
| G03 | Debian guest, UEFI loader, Docker runtime and existing offline Xel payload | Linux boot and reboot exercised on isolated QEMU. |
| G04 | Create one named VM with 4 CPU threads, 8 GiB RAM and private disks | Simulated install, interruption, resume and duplicate prevention. |
| G05 | Connect only the dedicated PCI controller and check VFIO assignment after start | API model only. Require physical evidence for detach, reset, guest firmware, four ports and host reattachment. |
| G06 | Private bridge, TLS relay, optional isolated test destination | Portal sign-in tested. TrueNAS bridge, share permissions and encrypted SMB access still need live testing. |
| G07 | Guest read-only rule, disabled automount, authority journal, scoped socket and existing source checks | No physical write protection claim. A guest software rule cannot protect media while the host controls the card. |
| G08 | VM autostart after verified health, supervised guest, limited service recovery, explicit repair | Restart and sign-in exercised. No automatic clearing of journals or forced power-off. A stopped VM can require Repair. |
| G09 | Staged updates, previous disk set, recovery after interrupted version switch, removal retaining user files | Lifecycle simulator verifies failed update recovery and share/account shutdown. A live lifecycle trial is outstanding. |
| G10 | Single offline installer, read-only preflight, one confirmation, status page and generated login | One administrator shell command is required. No catalog entry or host daemon. |
| G11 | Feature tests, browser checks, packaged boot, second boot and regression workflows | See the exact candidate record. This does not replace live TrueNAS testing. |
| G12 | Installer, SHA-256, quick start, README and portal screenshots | Photos and screenshots from the actual Lenovo remain out of scope until an authorized trial. |

## Review and reproducibility

Compared provisioning to [TrueNAS 25.10.9 middleware](https://github.com/truenas/middleware/tree/TS-25.10.9/src/middlewared/middlewared) and the [official local client](https://github.com/truenas/api_client). Checked VM lifecycle, raw disk handling, PCI enumeration, app configuration, interface changes, permissions and preservation of existing files. The implementation uses the TrueNAS API for configuration and writes its private application data separately. Firmware and physical controller reset behavior cannot be determined from the API contract.

- Run `python3 deployment/truenas/test_setup.py` for the lifecycle simulator. Run `python3 deployment/truenas/capture.py` with Playwright Chromium installed for the portal views. These checks do not contact a NAS.
- The [pilot boot](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52815552692) used the earlier main runtime. The pilot fixed a root-owned build folder, excessive CPU allocation for a two-thread test VM and a hosted runner permission reset between boots. Each boot reached Xel through the packaged relay and authenticated with the same generated credentials. A later destination test caught the installer reading the new empty seed path. It now reads the current seed before staging a new one.
- The standalone workflow builds from the same commit, checks the runtime manifest, creates the installer, then downloads and checks its SHA-256 on a fresh runner. The boot test unpacks that archive and writes changes only to temporary test overlays. Neither the simulated host nor the isolated boot assigns a physical controller.
- Scope stays at disposable test media. Existing Run 23 and Run UI results remain historical. No promise of a live install, server qualification or production release follows from a green build. See [the physical checklist](RUN_24.md). Do not start it automatically.

## Limits requiring a server trial

Do not move a controller or change PCI topology with VM autostart enabled. Keep the card empty when the host owns it. Verify the Lenovo boot, storage and onboard USB devices remain with TrueNAS. Check a backup, private address, bridge routing and ACLs before a live trial. A failed operation may retain private datasets or accounts for inspection. Keep them private. Validate reboot, disconnect, mirrored test-file checksums, simultaneous imports, no overwrite, interruption recovery and safe release using expendable media. Never test on the only copy of a file.
