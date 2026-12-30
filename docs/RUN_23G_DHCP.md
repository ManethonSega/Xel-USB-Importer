# Run 23G correction | Follow the TrueNAS address

[Install Xel](TRUENAS.md) · [Earlier fixed-address candidate](RUN_23G.md) · [Implementation](../deployment/truenas)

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

The [first pilot](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52832940681) failed guest readiness with a local QEMU forward. On the shared network the local forward can receive the simulated guest's own address as its peer. The [revised pilot](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52833798799) used separate source and destination addresses to model the real private bridge. Go vet, 11 simulator scenarios, session reuse across a live subnet change and sign-in on both guest boots passed. The pilot reused the verified guest from the earlier candidate. The final package is checked independently.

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
