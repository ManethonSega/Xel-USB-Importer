# Run 22: D+ independent hotplug and parity

**Status on 23 December 2026: 22.1 BLOCKED pending supported-interface evidence and a disposable target.**

Run 22 started from exact consolidated `main` commit [`14681b3`](https://github.com/ManethonSega/Xel-USB-Importer/commit/14681b3b6daac9bf044eb24cc6c91673dc6c1b64). No application code, permissions, runtime configuration, dependency, production host, physical medium or target server was changed.

## Contract retained

The active [Run 22 roadmap](REMAINING_RUNS.md#run-22-d-independent-hotplug-and-parity) requires all of the following before 22.2 can begin:

- an official TrueNAS 25.10 supported interface;
- dynamic and narrow access to one approved attachment;
- a seekable read-only block source suitable for ordinary import and ddrescue;
- exact medium identity and ancestry across attachment, reconnect and revocation;
- reliable exclusion of boot, pool and every unapproved device;
- no privileged container, broad `/dev` bind, unrestricted host D-Bus or privileged web process;
- independent disposable-lab evidence, not a static loop-device substitute.

This gate protects F05, F06, F07, F22, F26, F32, F33, F34, F35, F36 and F43. H01 to H12 remain unperformed.

## 22.1 official-interface findings

| Candidate | Official evidence | Result against the Run 22 contract |
| --- | --- | --- |
| TrueNAS 25.10 Custom Apps | [Custom App screens](https://www.truenas.com/docs/scale/25.10/scaleuireference/apps/installcustomappscreens/) expose Compose and fixed host/container device mappings. Privileged mode exposes host devices and administrative access. | A fixed mapping is not live hotplug proof. The documented interface does not establish a dynamic, per-medium, read-only block grant with identity-safe revocation. Privileged mode is forbidden. |
| Docker device assignment | [Docker run reference](https://docs.docker.com/reference/cli/docker/container/run/) documents `--device` for container creation. Its dynamic-device example uses a wider cgroup device rule plus host udev and `docker exec mknod`. | Static `--device ...:r` is insufficient. The dynamic workaround widens the device class, requires host lifecycle mutation and does not by itself bind authority to an immutable medium identity across device-number reuse. |
| TrueNAS 25.10 Containers | [TrueNAS Containers](https://www.truenas.com/docs/scale/25.10/scaletutorials/containers/) require the container to be stopped before adding a device. The [v25.10 container device API](https://api.truenas.com/v25.10/api_events_container.device.query.html) documents filesystem, GPU, NIC and USB configuration, not a narrow dynamic raw-block grant. | Stop-to-add USB host-device configuration is not the required independent live D+ pathway. The published model does not establish read-only seekable block semantics, exact ancestry, live revocation or concurrent-job parity. |
| Incus USB passthrough | [Incus USB devices](https://linuxcontainers.org/incus/docs/stable-6.0/reference/devices_usb/) hotplug libusb devices under the USB bus for containers. | Libusb nodes do not establish the kernel block-device semantics required by ddrescue and the current source contract. |
| Incus `unix-hotplug` | [Incus unix-hotplug](https://linuxcontainers.org/incus/docs/main/reference/devices_unix_hotplug/) can dynamically pass matching nodes upstream. | The documented matching may expose every matching node, including the raw USB node. It does not by itself prove exact medium ancestry/exclusion. More importantly, the reviewed TrueNAS 25.10 API does not document this interface as supported. |
| Existing Xel D+ helper | [Static helper candidate](../deployment/dplus/README.md) restricts one preprotected, statically mapped generation. | Useful negative and static-policy evidence only. It deliberately ships no hotplug mapper, host broker, Docker API control or production enablement. |

## Threat and failure analysis

The tempting shortcuts are unsafe:

1. A privileged container or broad `/dev` mapping can reach internal pool or boot devices.
2. A broad device-cgroup rule plus later `mknod` authorizes a device-number class, not necessarily the originally approved physical medium.
3. USB vendor/product matching is not a unique medium identity and can collide.
4. Adding a device only after stopping a container breaks live hotplug and can disrupt unrelated parallel work.
5. Libusb access is not equivalent to a seekable read-only block descriptor.
6. A static loop or preassigned test device cannot qualify arrival, revocation, reconnect or wrong-disk rejection.

A separately authorized, non-web host broker might theoretically satisfy the contract, but the reviewed sources neither establish it as a supported TrueNAS 25.10 App/Container interface nor provide evidence on the target. Calling D+ permanently impossible would therefore overstate the result.

## Decision

**22.1 is BLOCKED, not failed and not passed.** No documented, supported TrueNAS 25.10 interface reviewed here establishes the complete dynamic raw-block contract. There is also no authorized disposable TrueNAS target on which an undocumented possibility could be safely qualified.

Accordingly:

- 22.2, 22.3 and 22.4 do not start;
- no privilege-expanding workaround is implemented;
- Option C remains the qualified production direction;
- the existing D+ static helper remains non-production evidence;
- Run 23 cannot claim a complete release while the D+ requirement is unresolved;
- physical H01 to H12 remain pending and original media remain prohibited.

## Proposed Run 22A decision

Sega must choose one architecture before implementation continues:

1. **Keep Option C as the supported production method and remove D+ from the release requirement.** This is the lowest-risk recommendation.
2. **Authorize design of a separately installed TrueNAS-host broker.** It would need a supported installation/lifecycle contract, least-privilege review, immutable medium identity, exact exclusions, FD handoff, revocation and disposable target testing. This expands host authority and maintenance scope.
3. **Wait for TrueNAS to expose and document a suitable dynamic block-device interface.** D+ remains blocked, with Option C usable independently.
4. **Redefine D+ as stop-to-attach container passthrough.** This loses live-hotplug and parallel parity and therefore does not meet the present Run 22 acceptance criteria without an explicit requirements change.

A dedicated-controller passthrough remains closer to Option C than D+ and should not be relabelled as container hotplug.

## Verification and review

- Exact input baseline and active roadmap were re-read before the decision.
- Only official TrueNAS, Docker and Incus documentation was used for the interface conclusion.
- An independent adversarial review distinguished unsupported evidence from universal impossibility and found no documented interface satisfying the full contract.
- No code changed, so no behavior test or TDD claim is made. The exact unchanged implementation retains the prior `main` qualification evidence.
- This report and its links must be checked on the branch after publication.

Methods applied for this feasibility slice: source-driven development, constraint-driven planning, doubt-driven review, security hardening, documentation/ADR discipline, git workflow discipline and verification before completion.
