# Run 23G correction | Follow the TrueNAS address

[Install Xel](TRUENAS.md) · [Earlier fixed-address candidate](RUN_23G.md) · [Implementation](../deployment/truenas)

## One installation process

[Current download](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/artifacts/18288775667) · [Source d14489a](https://github.com/ManethonSega/Xel-USB-Importer/commit/d14489ace4d3579979834a502d17c12e41545a2e) · [Build job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/job/163655501989) · [Packaged boot](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/job/163656993003) · [Clean and interrupted setups](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52865443603/job/163657376442)

The ZIP contains a single installable file, **Xel-USB-Importer.pyz**. **Start-Xel.txt** supplies the matching verified command. Both setup cases use **INSTALL**. There is no separate repair package or alternative command. The GitHub artifact requires sign-in and expires on 30 March 2027 at 23:17 UTC.

| File | SHA-256 |
| --- | --- |
| ZIP | `7514a9faa4463e027760dc88a4587863012a6566d3b1ef0e3075e1f881d41854` |
| Xel-USB-Importer.pyz | `7c6b1ffdc7cbc1a99f8d1289a5cd9c5c939ac3dc91bc5cb6e25356de3c8cf5dc` |

The isolated replay launched the original 4b5d424 installer with a simulated TrueNAS API. It extracted the actual guest files and stopped before the VM was created. With only the installer replaced, the standard d14489a command used the same receipt, password and certificate and completed setup without another dataset. The same command also passed a clean installation trial. The trial rejected stale and altered installer files and a symbolic link. A duplicate download did not prevent successful verification.

The additional management scenarios covered ten preflight conflicts, including occupied port, existing app, unavailable memory or pool, insufficient space, competing controller assignment, unsaved network edits and a conflicting share. Other checks included interrupted unpacking, a changed lease, guest timeout, unconfirmed card ownership and altered portal configuration. These trials used test directories, simulated management and PCI responses, and simulated guest health. A separate clean runner verified both installer checksums, booted the actual guest over an empty Linux bridge, reached the service from the host, tested a signed-in session across an address change and signed in again after reboot. Neither trial used the target Lenovo or real original drives.

All nine main jobs passed on [d14489a](https://github.com/ManethonSega/Xel-USB-Importer/commit/d14489ace4d3579979834a502d17c12e41545a2e) after two job retries. The [842-test regression and browser job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/job/163640655550), [15 management scenarios](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/job/163655501989), [packaged guest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/job/163656993003) and [independent offline C and D+ retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/job/163655501984) passed. The [first virtual USB run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546493/job/163640655869) timed out waiting for an acquisition reply during the crash test. The [same test on a fresh runner](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546493/job/163644227660) verified release and unchanged sources. The delay remains unexplained. No protection or timeout was changed. The [first format job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546495/job/163640655606) reached its time limit while fetching packages. [Its retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546495/job/163656157178) passed unchanged. The additional installer replay used this exact artifact.

## Private bridge correction

The first DHCP installation on the target server reached storage preparation and stopped before the guest was created. Its message did not identify which check failed. The earlier simulator omitted the bridge's operational state, and the previous boot test used local port forwarding. These tests missed a real startup dependency. The old manager reproduced the reported error with an administratively enabled Linux bridge reporting no carrier. TrueNAS [brings up the empty bridge](https://github.com/truenas/middleware/blob/TS-25.10.9/src/middlewared/middlewared/plugins/interface/bridge.py) and [reports operational state separately](https://github.com/truenas/middleware/blob/TS-25.10.9/src/middlewared/middlewared/plugins/interface/netif_linux/interface.py).

G06, G08, G10 and G11 now check an enabled private bridge with the expected name, type, owner description, no configured members and live gateway address before guest attachment. The management LAN still needs a working link. Setup verifies its identity, type, address, prefix, automatic settings, routes, DNS and remaining TrueNAS rollback time. It checks a previously saved bridge again, rejects a simulated missing or disabled bridge, and identifies the failed check on timeout. Review also covered the previous fixed-port recovery behavior, the receipt, the TrueNAS VM and device API contracts, and the automatic handling of interrupted setup.

[Hosted test with the previously issued DHCP archive](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52858855637/job/163634936200). The lab reported an empty bridge with UP, NO-CARRIER and LINK_STATE_DOWN. After the manager accepted it, an isolated guest attached via TAP. Verified guest access, portal sign-in, a live IP change, session reuse and a second UEFI boot succeeded. The TrueNAS API responses were simulated with real interface state. The original host's failed condition cannot be identified conclusively from the generic warning.

The 15 management tests include automatic continuation after a failed network check, stale bridge, lost LAN, expired check-in, missing DNS and default route, interrupted VM, disk and app creation, lost startup and autostart replies, portal failure and same-identity recovery. Existing original drive, destination and ownership checks stay in place. The code review and source-driven, debugging and test-driven methods in the development record were reapplied to the failing case. This remains a test build. A live target installation and the physical controller are unverified.

## Earlier DHCP installer and test record

[Historical build](https://github.com/ManethonSega/Xel-USB-Importer/commit/4b5d4240fb334959949523e257edd26f9bf927a2) · [Build job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304999/job/163568656499) · [Independent package boot and session test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304999/job/163569901686)

Evidence for the earlier version only. The current download is in the [README](../README.md).

| File | SHA-256 |
| --- | --- |
| ZIP | `38d0f6cee2b3aa18ce7918d3906bffa40e7ca73eea28b159b368a8130ab611c2` |
| Xel-USB-Importer.pyz | `e8e112c7257dbabeaf933df4fb13f2f59b9b4d300583463ac32a32506634ddbe` |

A clean runner matched both installer checksums and verified the embedded revision. It booted the packaged guest and authenticated through the packaged portal. During that session the virtual host moved from `192.168.10.5` to `192.168.11.9`. Two one-second attempts saw a closed port before the listener returned. The existing session still opened the authenticated setup page. The portal container identity, start time, restart count and running VM were checked. Sign-in worked at the new address before and after the second boot.

[All nine jobs triggered on 4b5d424 passed](https://github.com/ManethonSega/Xel-USB-Importer/commit/4b5d4240fb334959949523e257edd26f9bf927a2), including 842 regression tests, 11 setup scenarios, an address change during an authenticated session and a second boot. Live TrueNAS networking, local name resolution and physical USB protection still need verification on the target server.

| Workflow | Passed jobs |
| --- | ---: |
| [Standalone package and regression qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304999) | 5 |
| [Automated virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304891) | 3 |
| [Run 21 integration qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304903) | 1 |

[Python and browser checks](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304999/job/163551645038) · [Independent offline C and D+ retest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304999/job/163568656481) · [Virtual USB backing files unchanged](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304891/job/163551643700)

## Scope and evidence

The installation shown by the operator stopped before provisioning because Xel required a saved static alias. The working address was in the live interface state. The original code also published a Docker port at a fixed IP, compared the IP at every repair and gave the guest only that IP as its trusted origin. Changing the first check alone would leave the portal unreachable after a lease change.

This correction starts from [main at 4b0e9eb](https://github.com/ManethonSega/Xel-USB-Importer/commit/4b0e9eb17897654de367f426ec647e57f2f9b42b). It covers setup, address changes, login and maintenance for managed Option C. It does not change copying, destination routing, recovery, source permissions or the manual deployments.

## What changes

- Setup identifies an active private IPv4 address from DHCP or configured aliases. A unique default route can distinguish interfaces. It ignores unrelated link-local addresses. Pending edits, competing implicit DHCP connections with routed addresses or ambiguous candidates require resolution before a network commit. Xel does not guess which connection to disable.
- On a fresh host, TrueNAS can run DHCP on every adapter until the first interface configuration is saved. Xel records the active adapter's existing DHCP setting before adding its isolated bridge. It does not set a static address or write global router or DNS values. It verifies the original address, prefix, adapter identity, automatic settings, default routes, DNS entries and private link before confirming the rollback-protected change. This checks reported state, not external connectivity. See [TrueNAS 25.10.9 interface handling](https://github.com/truenas/middleware/blob/TS-25.10.9/src/middlewared/middlewared/plugins/network.py).
- The small unprivileged portal shares the host network namespace. That gives it visibility of host network interfaces and access to local network services. It receives no device grants, Docker socket or TrueNAS credentials. It drops all Linux capabilities. It checks the recorded adapter name and MAC every two seconds and listens on that adapter's single private IPv4 only. It closes the old listener on address loss, overlap with the internal subnet or ambiguity. A new port conflict triggers a retry. The private guest endpoint stays fixed. The proxy checks the incoming host and origin before translating them for the guest. Only the Xel session cookie is relayed.
- New installs include the advertised local name in the generated certificate when mDNS is enabled. Use that name when possible. Raw IP URLs do not redirect, and a new numeric address is outside the original certificate's names. Browser discovery and cache delays depend on the network. The certificate fingerprint and sign-in stay the same. A changed adapter, renamed host, public-only connection, IPv6-only network or overlap with the internal subnet is outside this correction.
- Setup tests available memory directly and checks the port on the actual address. The launcher can find duplicate and numbered downloads and checks the exact build digest in memory. An administrator can redisplay the initial login after a shell disconnect. Update from the older fixed-port build while the original address is active. Its old certificate is retained. The old binary always retains its restricted Docker mapping on rollback.
- The unmodified storage and hardware checks protect the existing system. Keep the dedicated card empty and use disposable media only. There is no new minimum drive count or destination requirement.

## Verification method

The old manager failed the new DHCP tests, including the operator's reported stop. Run `python3 deployment/truenas/test_setup.py` to exercise the management lifecycle against simulated API responses. The tests cover DHCP without a saved alias, static addresses, adapters, route loss with rollback, repair, upgrade and rollback, interrupted setup, controller isolation, destination and removal. A separate local launcher check used disposable files with changed bytes, a symlink, nested copies and a numbered download.

The packaged test starts the portal and an isolated UEFI guest on a hosted runner. A dummy interface changes subnets while the guest is running. The test supplies the new address for the same TLS name explicitly. It checks browser session reuse, new logins with the name and current IP as HTTP authorities, rejection of stale hosts and foreign origins, listener retirement, container identity and guest process continuity. The guest then boots again. This test does not run a real DHCP server or exercise multicast discovery.

The [first pilot](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52832940681) and [second pilot](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52833574120) failed guest readiness with a local QEMU forward. On the shared network the local forward can receive the simulated guest's own address as its peer. The [revised pilot](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52833798799) used separate source and destination addresses to model the real private bridge. Go vet, 11 simulator scenarios, session reuse across a live subnet change and sign-in on both guest boots passed. The pilot reused the verified guest from the earlier candidate. The final package is checked independently.

## Review and limitations

Review identified loss of secondary implicit DHCP links, unintended cookie forwarding and a legacy rollback that could expose a wildcard listener. Added checks for these paths, tightened the network confirmation and checked for silent restarts during the test. The watcher is confined to the portal and polls one adapter. It does not restart jobs, remount storage or rewrite guest data when the IP changes.

The management API remains simulated. Validate network commit and rollback, actual local-name discovery, PCI assignment, controller reset, USB read-only behavior and file transfers on disposable hardware before using original drives. No production deployment or automatic next run.

### Development record

| Method | Application |
| --- | --- |
| using-agent-skills, context-engineering, planning-and-task-breakdown, spec-driven-development, constraint-driven-development | Matched the operator's failed setup to the current branch and scoped the change to DHCP, continuing portal access and setup friction. |
| source-driven-development, api-and-interface-design, security-and-hardening | Checked the 25.10.9 interface persistence and route schemas. Preserved controller checks, restricted the listener and separated internal identity from the browser address. |
| test-driven-development, incremental-implementation, debugging-and-error-recovery | Reproduced the static-only failure, added management scenarios and exercised a live address transition with an isolated guest. |
| code-review-and-quality, doubt-driven-development, code-simplification | Reviewed recovery, exposed ports, cookie scope, link selection and duplicate checks. Kept the watcher in the existing relay. |
| git-workflow-and-versioning, ci-cd-and-automation, documentation-and-adrs, verification-before-completion | Used a main-based pilot, separated test-only workflow changes, checked the installer and recorded evidence and remaining limits. |
